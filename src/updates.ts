import { useEffect, useState } from 'react';
import { getApiBase, authHeaders } from './config';
import { isCapacitorPlatform } from './native/platform';
import AudookPlayer from './native/AudookPlayer';

export const APP_VERSION = process.env.REACT_APP_VERSION || '';

export interface UpdateInfo {
  current: string;
  latest: string;
  available: boolean;
  notes: string;
  selfUpdate: boolean;
  asset: { file: string; url: string; sha256: string; size: number } | null;
}

export type UpdatePhase =
  | 'idle'          // nothing to do (or not checked yet)
  | 'checking'
  | 'available'     // a newer version exists, nothing downloaded yet
  | 'downloading'
  | 'ready'         // downloaded and verified: waiting for the user's confirmation
  | 'permission'    // Android: waiting for "install unknown apps" to be allowed
  | 'installing'    // Windows: installer launched, the app is quitting
  | 'error';

export interface UpdateState {
  phase: UpdatePhase;
  info: UpdateInfo | null;
  received: number;
  total: number;
  error: string;
  dialogOpen: boolean;
}

const SNOOZE_KEY = 'audook.updateSnooze';
const SNOOZE_MS = 24 * 60 * 60 * 1000;          // "Plus tard"
const RECHECK_MS = 6 * 60 * 60 * 1000;          // when the app comes back to the foreground
const RETRY_MS = 5 * 60 * 1000;                 // after a failed automatic check
const POLL_MS = 500;                            // Windows download progress

const canSelfUpdate = isCapacitorPlatform || !!window.electron;

let state: UpdateState = { phase: 'idle', info: null, received: 0, total: 0, error: '', dialogOpen: false };
const listeners = new Set<(s: UpdateState) => void>();

function set(patch: Partial<UpdateState>) {
  state = { ...state, ...patch };
  listeners.forEach((l) => l(state));
}

export const getUpdateState = (): UpdateState => state;

export function useUpdateState(): UpdateState {
  const [value, setValue] = useState(state);
  useEffect(() => {
    listeners.add(setValue);
    setValue(state);
    return () => { listeners.delete(setValue); };
  }, []);
  return value;
}

// --- version / check ---------------------------------------------------------

let nativeVersion: Promise<string> | null = null;
async function installedVersion(): Promise<string> {
  if (APP_VERSION || !isCapacitorPlatform) return APP_VERSION;
  // Build without REACT_APP_VERSION: ask Android, never compare against the NAS' version.
  nativeVersion = nativeVersion || AudookPlayer.getAppVersion().then((r) => r.version || '').catch(() => '');
  return nativeVersion;
}

export async function fetchUpdateInfo(): Promise<UpdateInfo> {
  const platform = isCapacitorPlatform ? 'android' : 'windows';
  const current = isCapacitorPlatform ? await installedVersion() : '';
  const query = current ? `&current=${encodeURIComponent(current)}` : '';
  const response = await fetch(`${getApiBase()}/update/check?platform=${platform}${query}`, { headers: authHeaders() });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data as UpdateInfo;
}

function isSnoozed(version: string): boolean {
  try {
    const s = JSON.parse(localStorage.getItem(SNOOZE_KEY) || 'null');
    return !!s && s.version === version && Date.now() < s.until;
  } catch {
    return false;
  }
}

const busy = () => ['downloading', 'ready', 'permission', 'installing'].includes(state.phase);
let lastSuccess = 0;
let retryTimer: ReturnType<typeof setTimeout> | null = null;

// manual = from the Settings card: shows errors and ignores "Plus tard".
export async function checkForUpdates(manual = false): Promise<void> {
  if (busy()) return;
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
  if (manual) set({ phase: 'checking', error: '' });
  try {
    const info = await fetchUpdateInfo();
    lastSuccess = Date.now();
    if (busy()) return;
    const offer = info.available && info.selfUpdate && canSelfUpdate;
    set({
      info,
      phase: info.available ? 'available' : 'idle',
      error: '',
      dialogOpen: state.dialogOpen || (offer && !manual && !isSnoozed(info.latest)),
    });
  } catch (e: any) {
    if (manual) set({ phase: 'error', error: e?.message || 'Vérification impossible' });
    else if (state.phase === 'checking') set({ phase: 'idle' });
    // The server may just not be reachable yet (NAS asleep, VPN starting): try again later.
    if (!manual) retryTimer = setTimeout(() => checkForUpdates(false), RETRY_MS);
  }
}

let started = false;
// Called once by the app shell: check now, then whenever the app comes back to the foreground.
export function startAutomaticUpdateChecks(): void {
  if (started) return;
  started = true;
  checkForUpdates(false);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && Date.now() - lastSuccess > RECHECK_MS) checkForUpdates(false);
  });
  if (isCapacitorPlatform) {
    // The installer opens by itself once "install unknown apps" has been allowed.
    AudookPlayer.addListener('updateInstallerLaunched', () => {
      if (state.phase === 'permission') set({ phase: 'ready', dialogOpen: false });
    });
  }
}

// --- dialog ------------------------------------------------------------------

export function openUpdateDialog(): void { set({ dialogOpen: true }); }

export function hideUpdateDialog(): void { set({ dialogOpen: false }); }

export function snoozeUpdate(): void {
  if (state.info) {
    localStorage.setItem(SNOOZE_KEY, JSON.stringify({ version: state.info.latest, until: Date.now() + SNOOZE_MS }));
  }
  set({ dialogOpen: false });
}

// --- download ----------------------------------------------------------------

let pollTimer: ReturnType<typeof setTimeout> | null = null;

export async function startUpdateDownload(): Promise<void> {
  const info = state.info;
  if (!info?.available || !info.asset || state.phase === 'downloading') return;
  set({ phase: 'downloading', received: 0, total: info.asset.size, error: '', dialogOpen: true });
  if (isCapacitorPlatform) {
    const sub = await AudookPlayer.addListener('updateProgress', ({ received, total }) => {
      if (state.phase === 'downloading') set({ received, total });
    });
    try {
      await AudookPlayer.downloadUpdate({ url: info.asset.url, sha256: info.asset.sha256, size: info.asset.size });
      set({ phase: 'ready', received: info.asset.size, dialogOpen: true });
    } catch (e: any) {
      if (e?.code === 'CANCELLED') set({ phase: 'available' });
      else set({ phase: 'error', error: e?.message || 'Téléchargement impossible' });
    } finally {
      sub.remove();
    }
    return;
  }
  try {
    const response = await fetch(`${getApiBase()}/update/download`, { method: 'POST', headers: authHeaders() });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    pollDesktopDownload();
  } catch (e: any) {
    set({ phase: 'error', error: e?.message || 'Téléchargement impossible' });
  }
}

function pollDesktopDownload() {
  if (pollTimer) clearTimeout(pollTimer);
  pollTimer = setTimeout(async () => {
    pollTimer = null;
    if (state.phase !== 'downloading') return;
    try {
      const response = await fetch(`${getApiBase()}/update/download`, { headers: authHeaders() });
      const job = await response.json();
      if (state.phase !== 'downloading') return;
      if (job.state === 'ready') set({ phase: 'ready', received: job.total, total: job.total, dialogOpen: true });
      else if (job.state === 'error') set({ phase: 'error', error: job.error || 'Téléchargement impossible' });
      else if (job.state === 'idle') set({ phase: 'available' });
      else { set({ received: job.received, total: job.total || state.total }); pollDesktopDownload(); }
    } catch {
      pollDesktopDownload(); // transient: keep polling
    }
  }, POLL_MS);
}

export async function cancelUpdateDownload(): Promise<void> {
  if (state.phase !== 'downloading') return;
  if (isCapacitorPlatform) {
    await AudookPlayer.cancelUpdateDownload().catch(() => {});
    return; // downloadUpdate() rejects with CANCELLED and resets the phase
  }
  set({ phase: 'available' });
  await fetch(`${getApiBase()}/update/download`, { method: 'DELETE', headers: authHeaders() }).catch(() => {});
}

// --- install (after the user's confirmation) ----------------------------------

export async function installDownloadedUpdate(): Promise<void> {
  const info = state.info;
  if (!info?.asset || (state.phase !== 'ready' && state.phase !== 'permission')) return;
  set({ error: '' });
  if (isCapacitorPlatform) {
    try {
      const { result } = await AudookPlayer.installDownloadedUpdate({ sha256: info.asset.sha256 });
      // 'launched': Android's installer is on screen and asks for its own confirmation.
      set(result === 'permission' ? { phase: 'permission' } : { phase: 'ready', dialogOpen: false });
    } catch (e: any) {
      set({ phase: 'error', error: e?.message || 'Installation impossible' });
    }
    return;
  }
  if (!window.electron?.installUpdate) {
    set({ phase: 'error', error: 'Installation automatique indisponible ici' });
    return;
  }
  set({ phase: 'installing' });
  const result = await window.electron.installUpdate().catch((e: any) => ({ error: e?.message }));
  if (result?.error) set({ phase: 'error', error: result.error });
}
