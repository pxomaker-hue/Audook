const { contextBridge, ipcRenderer } = require('electron');

// Expose IPC to renderer process
contextBridge.exposeInMainWorld('electron', {
  // Launch the downloaded, verified installer (detached), then quit so it
  // can replace the app files. Resolves { ok: true } or { error }.
  installUpdate: () => ipcRenderer.invoke('app:install-update'),

  // App communication
  getAppConfig: () => {
    return new Promise((resolve) => {
      ipcRenderer.once('app-config', (event, data) => {
        resolve(data);
      });
      ipcRenderer.send('app-ready');
    });
  },

  // Library operations
  getBooks: () => ipcRenderer.invoke('library:getBooks'),
  searchBooks: (query) => ipcRenderer.invoke('library:searchBooks', query),
  getBookDetails: (bookId) => ipcRenderer.invoke('library:getBookDetails', bookId),

  // Player operations
  playBook: (bookId) => ipcRenderer.invoke('player:play', bookId),
  pausePlayback: () => ipcRenderer.invoke('player:pause'),
  resumePlayback: () => ipcRenderer.invoke('player:resume'),
  stopPlayback: () => ipcRenderer.invoke('player:stop'),
  seekTo: (position) => ipcRenderer.invoke('player:seek', position),
  setVolume: (volume) => ipcRenderer.invoke('player:setVolume', volume),
  setSpeed: (speed) => ipcRenderer.invoke('player:setSpeed', speed),

  // Sync operations
  syncServers: () => ipcRenderer.invoke('sync:syncServers'),

  // Native folder picker (for local audiobook folders)
  selectFolder: () => ipcRenderer.invoke('dialog:selectFolder'),

  // Custom title bar controls (the window is frameless, no native ones)
  minimizeWindow: () => ipcRenderer.send('window:minimize'),
  toggleMaximizeWindow: () => ipcRenderer.send('window:toggle-maximize'),
  closeWindow: () => ipcRenderer.send('window:close'),
  isWindowMaximized: () => ipcRenderer.invoke('window:is-maximized'),
  onWindowMaximizedChange: (callback) => {
    ipcRenderer.on('window:maximized-change', (event, isMaximized) => callback(isMaximized));
  },

  // Listen for player events
  // Both return an unsubscribe function so React effects can clean up
  // instead of stacking a new listener on every mount.
  onPlayerState: (callback) => {
    const handler = (event, state) => callback(state);
    ipcRenderer.on('player:stateChange', handler);
    return () => ipcRenderer.removeListener('player:stateChange', handler);
  },
  onPlayerPosition: (callback) => {
    const handler = (event, data) => callback(data);
    ipcRenderer.on('player:position', handler);
    return () => ipcRenderer.removeListener('player:position', handler);
  },

  // Detached mini-player window
  miniPlayer: {
    activate: () => ipcRenderer.send('mini-player:activate'),
    deactivate: () => ipcRenderer.send('mini-player:deactivate'),
    openBook: (bookId) => ipcRenderer.send('mini-player:open-book', bookId)
  },

  // Sent from the mini-player window to the main window, telling it to
  // navigate to a book's detail page (used when opening a book's page from
  // the mini-player, which has no router of its own to navigate with).
  onNavigateToBook: (callback) => {
    ipcRenderer.on('navigate-to-book', (event, bookId) => callback(bookId));
  },

  // Close-button behavior: quit, minimize to tray, or ask every time
  onCloseRequested: (callback) => {
    ipcRenderer.on('window:close-requested', () => callback());
  },
  respondToClose: (action, remember) => {
    ipcRenderer.send('window:close-response', { action, remember });
  },
  getCloseBehavior: () => ipcRenderer.invoke('settings:get-close-behavior'),
  setCloseBehavior: (action) => ipcRenderer.send('settings:set-close-behavior', action)
});
