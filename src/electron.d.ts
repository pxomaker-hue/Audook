export interface IElectronAPI {
  getAppConfig: () => Promise<any>;
  getBooks: () => Promise<any[]>;
  searchBooks: (query: string) => Promise<any[]>;
  getBookDetails: (bookId: string) => Promise<any>;
  playBook: (bookId: string) => Promise<void>;
  pausePlayback: () => Promise<void>;
  resumePlayback: () => Promise<void>;
  stopPlayback: () => Promise<void>;
  seekTo: (position: number) => Promise<void>;
  setVolume: (volume: number) => Promise<void>;
  setSpeed: (speed: number) => Promise<void>;
  syncServers: () => Promise<void>;
  selectFolder: () => Promise<string | null>;
  minimizeWindow: () => void;
  toggleMaximizeWindow: () => void;
  closeWindow: () => void;
  isWindowMaximized: () => Promise<boolean>;
  onWindowMaximizedChange: (callback: (isMaximized: boolean) => void) => void;
  onPlayerState: (callback: (state: any) => void) => () => void;
  onPlayerPosition: (callback: (data: any) => void) => () => void;
  miniPlayer: {
    activate: () => void;
    deactivate: () => void;
    openBook: (bookId: string) => void;
  };
  onNavigateToBook: (callback: (bookId: string) => void) => void;
  onCloseRequested: (callback: () => void) => void;
  respondToClose: (action: CloseBehavior, remember: boolean) => void;
  getCloseBehavior: () => Promise<CloseBehavior>;
  setCloseBehavior: (action: CloseBehavior) => void;
  installUpdate: () => Promise<{ ok?: boolean; error?: string }>;
}

export type CloseBehavior = 'ask' | 'quit' | 'tray';

declare global {
  interface Window {
    electron?: IElectronAPI;
  }
}
