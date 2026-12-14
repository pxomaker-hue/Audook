package com.audook.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.FileProvider
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

/**
 * In-app update for Android: download (with progress, cancel and resume after a network
 * drop), verification against the backend's *signed* manifest (size + SHA-256), then the
 * system installer, which still asks the user to confirm and refuses any APK not signed
 * with the same key as the installed app.
 */
class AudookUpdater(private val ctx: Context) {
    class Cancelled : Exception("Téléchargement annulé")

    private val running = AtomicBoolean(false)
    @Volatile private var cancelRequested = false
    /** APK waiting for the "install unknown apps" permission (granted in system settings). */
    @Volatile var pendingInstall: File? = null
        private set

    private val dir get() = File(ctx.cacheDir, "updates").apply { mkdirs() }
    private fun apkFor(sha256: String) = File(dir, "Audook-${sha256.take(16).lowercase()}.apk")

    fun versionName(): String = try {
        ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: ""
    } catch (e: Exception) {
        ""
    }

    fun cancel() {
        cancelRequested = true
    }

    /** Blocking: call from a worker thread. Returns the verified APK. */
    fun download(url: String, sha256: String, size: Long, onProgress: (Long, Long) -> Unit): File {
        if (!running.compareAndSet(false, true)) throw IllegalStateException("Téléchargement déjà en cours")
        cancelRequested = false
        try {
            val apk = apkFor(sha256)
            // Already downloaded (e.g. the user declined the install earlier): reuse it.
            if (apk.length() == size && sha256Of(apk).equals(sha256, ignoreCase = true)) {
                onProgress(size, size)
                return apk
            }
            // Drop files of other versions.
            dir.listFiles()?.forEach { if (!it.name.startsWith(apk.name)) it.delete() }
            val part = File(dir, apk.name + ".part")
            var lastError: Exception? = null
            // Each attempt resumes where the previous one stopped; give up only after
            // MAX_STALLED attempts in a row that received nothing.
            var stalled = 0
            while (true) {
                if (cancelRequested) throw Cancelled()
                val before = if (part.exists()) part.length() else 0L
                try {
                    fetch(url, part, size, onProgress)
                    lastError = null
                    break
                } catch (e: Cancelled) {
                    throw e
                } catch (e: IllegalStateException) {
                    part.delete()
                    throw e
                } catch (e: Exception) {
                    Log.w("AudookUpdater", "download attempt failed", e)
                    lastError = e
                    stalled = if (part.length() > before) 0 else stalled + 1
                    if (stalled >= MAX_STALLED) break
                    Thread.sleep(2000L * maxOf(stalled, 1))
                }
            }
            lastError?.let { throw Exception("Téléchargement impossible : " + (it.message ?: "erreur réseau")) }
            if (part.length() != size || !sha256Of(part).equals(sha256, ignoreCase = true)) {
                part.delete()
                throw IllegalStateException("Intégrité du fichier non vérifiée (SHA-256)")
            }
            if (!part.renameTo(apk)) throw IllegalStateException("Impossible d'enregistrer la mise à jour")
            return apk
        } finally {
            running.set(false)
            notifyDone()
        }
    }

    private fun fetch(url: String, part: File, size: Long, onProgress: (Long, Long) -> Unit) {
        var have = if (part.exists()) part.length() else 0L
        if (have > size) { part.delete(); have = 0L }
        if (have == size) return
        val conn = URL(url).openConnection() as HttpURLConnection
        conn.connectTimeout = 15000
        conn.readTimeout = 30000
        if (have > 0) conn.setRequestProperty("Range", "bytes=$have-")
        try {
            val code = conn.responseCode
            if (code !in 200..299) throw Exception("HTTP $code")
            val append = have > 0 && code == HttpURLConnection.HTTP_PARTIAL
            if (!append) have = 0L
            var total = have
            var lastEmit = 0L
            conn.inputStream.use { input ->
                FileOutputStream(part, append).use { out ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        if (cancelRequested) throw Cancelled()
                        val n = input.read(buf)
                        if (n < 0) break
                        total += n
                        if (total > size) throw IllegalStateException("Fichier plus gros que prévu")
                        out.write(buf, 0, n)
                        val now = System.currentTimeMillis()
                        if (now - lastEmit > 250) {
                            lastEmit = now
                            onProgress(total, size)
                            notifyProgress(total, size)
                        }
                    }
                }
            }
            onProgress(total, size)
            if (total != size) throw Exception("Transfert interrompu")
        } finally {
            conn.disconnect()
        }
    }

    fun canInstall(): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || ctx.packageManager.canRequestPackageInstalls()

    /** Opens the system installer, or the permission screen first (install resumes in onResume). */
    fun install(sha256: String): String {
        val apk = apkFor(sha256)
        if (!apk.exists()) throw IllegalStateException("Mise à jour introuvable, relancez le téléchargement")
        if (!canInstall()) {
            pendingInstall = apk
            ctx.startActivity(
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + ctx.packageName))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            )
            return "permission"
        }
        launchInstaller(apk)
        return "launched"
    }

    /** Called when the app comes back to the foreground. True if the installer was launched. */
    fun resumePendingInstall(): Boolean {
        val apk = pendingInstall ?: return false
        if (!canInstall()) return false
        pendingInstall = null
        if (!apk.exists()) return false
        launchInstaller(apk)
        return true
    }

    private fun launchInstaller(apk: File) {
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".fileprovider", apk)
        ctx.startActivity(
            Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        )
    }

    private fun sha256Of(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                digest.update(buf, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    // Progress notification, so the download stays visible if the app goes to the background.
    private val notifications get() = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    private fun notifyProgress(received: Long, total: Long) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                notifications.createNotificationChannel(
                    NotificationChannel(CHANNEL, "Mises à jour", NotificationManager.IMPORTANCE_LOW)
                )
            }
            val pct = if (total > 0) (received * 100 / total).toInt() else 0
            val n = NotificationCompat.Builder(ctx, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Mise à jour d'Audook")
                .setContentText("Téléchargement… $pct %")
                .setProgress(100, pct, false)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setSilent(true)
                .build()
            notifications.notify(NOTIFICATION_ID, n)
        } catch (e: Exception) {
            // Notifications refused: the in-app progress bar is enough.
        }
    }

    private fun notifyDone() {
        try { notifications.cancel(NOTIFICATION_ID) } catch (e: Exception) { }
    }

    companion object {
        private const val CHANNEL = "audook_updates"
        private const val NOTIFICATION_ID = 7301
        private const val MAX_STALLED = 6
    }
}
