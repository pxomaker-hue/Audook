import SeekBar from './SeekBar';
import React, { useState } from 'react';
import { Play, Pause, SkipBack, SkipForward, Rewind, FastForward, Minimize2, Bookmark, Loader2, Check } from 'lucide-react';
import { usePlayerState, formatTime } from '../hooks/usePlayerState';
import PlayerMoreMenu from './PlayerMoreMenu';
import { useCoverBlobUrl } from '../hooks/useCoverBlobUrl';
import GeneratedCover from './GeneratedCover';

// Rendered in the detached mini-player Electron window (see electron/main.js
// createMiniWindow, loaded at the '#/mini' hash route). Deliberately shows
// only the player, nothing else - the whole point is a small always-on-top
// widget instead of the full library window.
const MiniPlayerView: React.FC = () => {
  const {
    state,
    addingBookmark,
    bookmarkAdded,
    handlePlayPause,
    handlePreviousClick,
    handleNextClick,
    handleSeek,
    handleSeekStep,
    handleVolumeChange,
    handleAddBookmark,
    handleCycleSpeed,
    equalizerPresets,
    handleCycleEqualizer,
    handleToggleLoudnessNormalization,
    handleCycleCompression,
    handleCycleSleepTimer,
    castDevices,
    castScanning,
    castConnecting,
    castError,
    handleScanCastDevices,
    handleConnectCastDevice,
    handleDisconnectCastDevice,
    SEEK_STEP_SECONDS
  } = usePlayerState();

  const coverSrc = useCoverBlobUrl(state.currentBook?.id ?? '', state.currentBook?.cover_url);
  // A cover that fails to load falls back to the generated one.
  const [failedCover, setFailedCover] = useState<string | null>(null);
  const showCover = !!coverSrc && coverSrc !== failedCover;

  return (
    <div className="mini-player">
      <div className="mini-player-drag-region">
        <button
          className="player-button"
          onClick={() => window.electron?.miniPlayer.deactivate()}
          title="Revenir à la fenêtre principale"
        >
          <Minimize2 size={14} />
        </button>
      </div>

      {!state.currentBook ? (
        <div className="mini-player-empty">Aucune lecture en cours</div>
      ) : (
        <>
          <div className="mini-player-body">
            <div
              className="mini-player-cover-wrap"
              onClick={() => window.electron?.miniPlayer.openBook(state.currentBook.id)}
              style={{ cursor: 'pointer' }}
              title="Voir la page du livre"
            >
              {showCover ? (
                <img src={coverSrc!} alt={state.currentBook.title} onError={() => setFailedCover(coverSrc)} />
              ) : (
                <GeneratedCover title={state.currentBook.title} compact />
              )}
            </div>
            <div className="mini-player-info">
              <div className="mini-player-title">{state.currentBook.title}</div>
              <div className="mini-player-subtitle">{state.currentBook.author}</div>
              {state.currentChapterTitle && (
                <div className="mini-player-subtitle">{state.currentChapterTitle}</div>
              )}
            </div>
          </div>

          <SeekBar position={state.position} duration={state.duration} onSeek={handleSeek} onStep={handleSeekStep} />
          <div className="player-time-row">
            <span className="player-time">{formatTime(state.position)}</span>
            <span className="player-time">{formatTime(state.duration)}</span>
          </div>

          <div className="player-controls">
            <button
              className={`player-button ${bookmarkAdded ? 'confirmed' : ''}`}
              onClick={handleAddBookmark}
              disabled={addingBookmark || bookmarkAdded || state.currentChapterIndex === null}
              title={state.currentChapterIndex === null ? 'Lancez la lecture pour marquer la position actuelle' : 'Marquer la position actuelle'}
            >
              {addingBookmark ? (
                <Loader2 size={14} className="spin" />
              ) : bookmarkAdded ? (
                <Check size={14} />
              ) : (
                <Bookmark size={14} />
              )}
            </button>
            <button className="player-button" onClick={handlePreviousClick} title="Chapitre précédent / Redémarrer">
              <SkipBack size={14} />
            </button>
            <button className="player-button" onClick={() => handleSeekStep(-SEEK_STEP_SECONDS)} title="Reculer de 30s">
              <Rewind size={14} />
            </button>
            <button
              className={`player-button main ${state.isPlaying ? 'playing' : ''}`}
              onClick={handlePlayPause}
              title={state.isPlaying ? 'Pause' : 'Lecture'}
            >
              {state.isPlaying ? <Pause size={18} /> : <Play size={18} />}
            </button>
            <button className="player-button" onClick={() => handleSeekStep(SEEK_STEP_SECONDS)} title="Avancer de 30s">
              <FastForward size={14} />
            </button>
            <button className="player-button" onClick={handleNextClick} title="Chapitre suivant">
              <SkipForward size={14} />
            </button>
            <PlayerMoreMenu
              speed={state.speed}
              onCycleSpeed={handleCycleSpeed}
              equalizerPresetId={state.equalizerPresetId}
              equalizerPresets={equalizerPresets}
              onCycleEqualizer={handleCycleEqualizer}
              loudnessNormalizationEnabled={state.loudnessNormalizationEnabled}
              onToggleLoudnessNormalization={handleToggleLoudnessNormalization}
              compressionPreset={state.compressionPreset}
              onCycleCompression={handleCycleCompression}
              volume={state.volume}
              onVolumeChange={handleVolumeChange}
              sleepTimerRemainingSeconds={state.sleepTimerRemainingSeconds}
              onCycleSleepTimer={handleCycleSleepTimer}
              isCasting={state.isCasting}
              castDeviceName={state.castDeviceName}
              castDevices={castDevices}
              castScanning={castScanning}
              castConnecting={castConnecting}
              castError={castError}
              onScanCast={handleScanCastDevices}
              onConnectCast={handleConnectCastDevice}
              onDisconnectCast={handleDisconnectCastDevice}
              buttonSize={14}
              layout="pill"
            />
          </div>
        </>
      )}
    </div>
  );
};

export default MiniPlayerView;
