package com.audook.app

import android.content.Context
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import androidx.media3.common.C
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService

/**
 * Foreground service hosting the single ExoPlayer + MediaSession instance.
 * MediaSessionService automatically promotes itself to a foreground service
 * with a lock-screen/notification-shade media notification while a session
 * is active, and keeps playing when the app is backgrounded or the screen
 * is locked - the standard pattern for background audio on Android.
 */
class AudookPlaybackService : MediaSessionService() {

    private var mediaSession: MediaSession? = null
    private val retryHandler = Handler(Looper.getMainLooper())
    private var retryAttempt = 0

    companion object {
        // Generated once here (rather than relying on ExoPlayer to assign
        // and report one of its own via Player.Listener.onAudioSessionIdChanged)
        // and handed to setAudioSessionId() below - AudookPlayerPlugin's
        // equalizer/normalization/compression all need a real session id to
        // attach to, and that callback was never actually firing in
        // practice, silently leaving every audio effect uncreated.
        var audioSessionId: Int = 0
            private set

        const val HTTP_CONNECT_TIMEOUT_MS = 15_000
        const val HTTP_READ_TIMEOUT_MS = 30_000
        const val MIN_BUFFER_MS = 60_000
        const val MAX_BUFFER_MS = 180_000
        const val MAX_RETRIES = 5
        const val RETRY_BASE_DELAY_MS = 2_000L
    }

    override fun onCreate() {
        super.onCreate()
        val audioManager = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        audioSessionId = audioManager.generateAudioSessionId()
        // Audio comes from the NAS, which can be slow to answer while it
        // serves other devices: longer timeouts than ExoPlayer's 8 s.
        val httpFactory = DefaultHttpDataSource.Factory()
            .setConnectTimeoutMs(HTTP_CONNECT_TIMEOUT_MS)
            .setReadTimeoutMs(HTTP_READ_TIMEOUT_MS)
            .setAllowCrossProtocolRedirects(true)
        val mediaSourceFactory = DefaultMediaSourceFactory(DefaultDataSource.Factory(this, httpFactory))
        // A larger buffer rides out short Wi-Fi drops without stopping.
        val loadControl = DefaultLoadControl.Builder()
            .setBufferDurationsMs(MIN_BUFFER_MS, MAX_BUFFER_MS, 2_500, 5_000)
            .build()
        val player = ExoPlayer.Builder(this)
            .setMediaSourceFactory(mediaSourceFactory)
            .setLoadControl(loadControl)
            // Keeps the Wi-Fi radio and CPU awake while playing with the
            // screen off; without it the stream could stall once the buffer ran out.
            .setWakeMode(C.WAKE_MODE_NETWORK)
            .build()
        player.setAudioSessionId(audioSessionId)
        player.addListener(object : Player.Listener {
            override fun onPlayerError(error: PlaybackException) {
                retryAfterNetworkError(player, error)
            }

            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_READY) retryAttempt = 0
            }
        })
        mediaSession = MediaSession.Builder(this, player).build()
    }

    /**
     * A network error (NAS restarting, Wi-Fi to mobile data switch) used to
     * leave the player stopped until the user pressed play again. Retries a
     * few times with a growing delay, from the same position.
     */
    private fun retryAfterNetworkError(player: ExoPlayer, error: PlaybackException) {
        if (!AudookMath.isRetryableNetworkError(error.errorCode) || retryAttempt >= MAX_RETRIES) return
        val delayMs = AudookMath.retryDelayMs(retryAttempt, RETRY_BASE_DELAY_MS)
        retryAttempt += 1
        retryHandler.postDelayed({
            if (player.playerError != null) {
                player.prepare()
            }
        }, delayMs)
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? {
        return mediaSession
    }

    override fun onDestroy() {
        retryHandler.removeCallbacksAndMessages(null)
        mediaSession?.run {
            player.release()
            release()
            mediaSession = null
        }
        super.onDestroy()
    }
}
