// window.electron must exist before the module loads (it decides whether to self-update).
(window as any).electron = { installUpdate: jest.fn() };

jest.mock('./native/AudookPlayer', () => ({ __esModule: true, default: {} }));

const info = {
  current: '1.0.7', latest: '1.0.8', available: true, notes: 'n', selfUpdate: true,
  asset: { file: 'Audook-Setup-1.0.8.exe', url: 'https://x/a.exe', sha256: 'a'.repeat(64), size: 10 },
};

describe('automatic update offer', () => {
  beforeEach(() => {
    jest.resetModules();
    localStorage.clear();
    (global as any).fetch = jest.fn(async () => ({ ok: true, json: async () => info }));
  });

  it('opens the dialog when a newer version exists', async () => {
    const updates = require('./updates');
    await updates.checkForUpdates(false);
    expect(updates.getUpdateState()).toMatchObject({ phase: 'available', dialogOpen: true });
  });

  it('does not reopen a snoozed version, but the manual check still reports it', async () => {
    localStorage.setItem('audook.updateSnooze', JSON.stringify({ version: '1.0.8', until: Date.now() + 1000 }));
    const updates = require('./updates');
    await updates.checkForUpdates(false);
    expect(updates.getUpdateState()).toMatchObject({ phase: 'available', dialogOpen: false });
  });

  it('"Plus tard" hides this version for 24 h', async () => {
    const updates = require('./updates');
    await updates.checkForUpdates(false);
    updates.snoozeUpdate();
    const snooze = JSON.parse(localStorage.getItem('audook.updateSnooze') || '{}');
    expect(snooze.version).toBe('1.0.8');
    expect(snooze.until - Date.now()).toBeGreaterThan(23 * 3600 * 1000);
  });
});
