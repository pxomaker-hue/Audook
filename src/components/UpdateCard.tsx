import React, { useEffect } from 'react';
import {
  useUpdateState, checkForUpdates, startUpdateDownload, cancelUpdateDownload, openUpdateDialog,
  installDownloadedUpdate, APP_VERSION,
} from '../updates';
import { UpdateProgress } from './UpdateDialog';

interface Props {
  style?: React.CSSProperties;
}

const buttonStyle: React.CSSProperties = {
  background: 'var(--primary)', color: '#fff', border: 'none', padding: '10px 18px',
  borderRadius: '999px', cursor: 'pointer', fontSize: '13px', fontWeight: 600, marginRight: '10px',
};
const secondaryButton: React.CSSProperties = { ...buttonStyle, background: 'var(--surface-muted)', color: 'var(--text-primary)' };

const UpdateCard: React.FC<Props> = ({ style }) => {
  const state = useUpdateState();
  const { phase, info } = state;
  const secondary: React.CSSProperties = { color: 'var(--text-secondary)', fontSize: '13px', marginBottom: '10px' };
  // Opening Settings refreshes the status (unless a download/install is under way).
  useEffect(() => { if (phase === 'idle' || phase === 'available') checkForUpdates(true); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const working = ['checking', 'downloading', 'installing'].includes(phase);

  return (
    <div style={style}>
      <h2 style={{ color: 'var(--primary)', marginBottom: '15px' }}>Mise à jour</h2>
      <p style={secondary}>Version installée : <strong>{APP_VERSION ? `v${APP_VERSION}` : info?.current ? `v${info.current}` : '?'}</strong></p>
      {info && !info.available && phase !== 'checking' && <p style={secondary}>Audook est à jour (v{info.latest}).</p>}
      {info?.available && (
        <>
          <p style={secondary}>La version <strong>v{info.latest}</strong> est disponible.</p>
          {info.notes && <pre style={{ ...secondary, whiteSpace: 'pre-wrap', fontFamily: 'inherit' }}>{info.notes}</pre>}
          {!info.selfUpdate && (
            <p style={secondary}>Ce serveur (conteneur Docker) se met à jour à la main : reconstruisez l'image (voir le README).</p>
          )}
          {info.selfUpdate && phase === 'downloading' && (
            <>
              <UpdateProgress state={state} />
              <button style={secondaryButton} onClick={cancelUpdateDownload}>Annuler</button>
            </>
          )}
          {info.selfUpdate && (phase === 'ready' || phase === 'permission') && (
            <button style={buttonStyle} onClick={installDownloadedUpdate}>Installer maintenant</button>
          )}
          {info.selfUpdate && (phase === 'available' || phase === 'error') && (
            <button style={buttonStyle} onClick={() => { openUpdateDialog(); startUpdateDownload(); }}>Télécharger et installer</button>
          )}
        </>
      )}
      {phase === 'error' && state.error && (
        <p role="alert" style={{ color: 'var(--danger, #e5484d)', fontSize: '13px', margin: '10px 0' }}>{state.error}</p>
      )}
      {!['downloading', 'ready', 'permission', 'installing'].includes(phase) && (
        <button style={secondaryButton} onClick={() => checkForUpdates(true)} disabled={working}>
          {phase === 'checking' ? 'Vérification…' : 'Rechercher une mise à jour'}
        </button>
      )}
    </div>
  );
};

export default UpdateCard;
