import React from 'react';
import { useDialogA11y } from '../hooks/useDialogA11y';
import { isCapacitorPlatform } from '../native/platform';
import {
  useUpdateState, snoozeUpdate, hideUpdateDialog, startUpdateDownload, cancelUpdateDownload,
  installDownloadedUpdate, UpdateState,
} from '../updates';

export const formatMb = (bytes: number) => `${(bytes / 1024 / 1024).toFixed(1)} Mo`;

export const UpdateProgress: React.FC<{ state: UpdateState }> = ({ state }) => {
  const pct = state.total > 0 ? Math.min(100, Math.floor((state.received / state.total) * 100)) : 0;
  return (
    <div style={{ margin: '0 0 18px' }}>
      <div
        role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}
        style={{ height: 8, borderRadius: 999, background: 'var(--surface-muted)', overflow: 'hidden' }}
      >
        <div style={{ width: `${pct}%`, height: '100%', background: 'var(--primary)', transition: 'width .25s' }} />
      </div>
      <p className="confirm-dialog-message" style={{ margin: '8px 0 0' }}>
        {pct} % · {formatMb(state.received)} / {formatMb(state.total)}
      </p>
    </div>
  );
};

// The automatic update flow: offer -> download with progress -> confirm install.
const UpdateDialog: React.FC = () => {
  const state = useUpdateState();
  const { phase, info } = state;
  const open = state.dialogOpen && !!info?.available
    && ['available', 'downloading', 'ready', 'permission', 'installing', 'error'].includes(phase);
  const onDismiss = phase === 'available' ? snoozeUpdate : hideUpdateDialog;
  const dialogRef = useDialogA11y<HTMLDivElement>(open, onDismiss);
  if (!open || !info) return null;

  let title = `Audook v${info.latest} est disponible`;
  let body: React.ReactNode = null;
  let actions: React.ReactNode = null;

  if (phase === 'available' || phase === 'error') {
    body = (
      <>
        {info.notes && <p className="confirm-dialog-message" style={{ whiteSpace: 'pre-wrap', marginBottom: 12 }}>{info.notes}</p>}
        <p className="confirm-dialog-message">
          Version installée : v{info.current}{info.asset ? ` · Téléchargement : ${formatMb(info.asset.size)}` : ''}
        </p>
        {phase === 'error' && <p role="alert" className="confirm-dialog-message" style={{ color: 'var(--danger, #e5484d)' }}>{state.error}</p>}
      </>
    );
    actions = (
      <>
        <button className="confirm-dialog-cancel" onClick={snoozeUpdate}>Plus tard</button>
        <button className="confirm-dialog-confirm" onClick={startUpdateDownload}>
          {phase === 'error' ? 'Réessayer' : 'Mettre à jour'}
        </button>
      </>
    );
  } else if (phase === 'downloading') {
    title = `Téléchargement de la v${info.latest}`;
    body = <UpdateProgress state={state} />;
    actions = (
      <>
        <button className="confirm-dialog-cancel" onClick={cancelUpdateDownload}>Annuler</button>
        <button className="confirm-dialog-confirm" onClick={hideUpdateDialog}>Masquer</button>
      </>
    );
  } else if (phase === 'ready') {
    title = 'Installer la mise à jour ?';
    body = (
      <p className="confirm-dialog-message">
        La v{info.latest} est téléchargée et vérifiée.{' '}
        {isCapacitorPlatform
          ? "Android va vous demander de confirmer l'installation."
          : "Audook va se fermer pendant l'installation, puis vous pourrez le relancer."}
      </p>
    );
    actions = (
      <>
        <button className="confirm-dialog-cancel" onClick={hideUpdateDialog}>Plus tard</button>
        <button className="confirm-dialog-confirm" onClick={installDownloadedUpdate}>Installer maintenant</button>
      </>
    );
  } else if (phase === 'permission') {
    title = 'Autorisation nécessaire';
    body = (
      <p className="confirm-dialog-message">
        Dans l'écran qui vient de s'ouvrir, activez « Autoriser depuis cette source » pour Audook, puis revenez :
        l'installation démarrera toute seule.
      </p>
    );
    actions = (
      <>
        <button className="confirm-dialog-cancel" onClick={hideUpdateDialog}>Fermer</button>
        <button className="confirm-dialog-confirm" onClick={installDownloadedUpdate}>Ouvrir les réglages</button>
      </>
    );
  } else {
    title = 'Installation…';
    body = <p className="confirm-dialog-message">L'installeur démarre, Audook va se fermer.</p>;
  }

  return (
    <div className="confirm-dialog-backdrop" onClick={phase === 'downloading' ? hideUpdateDialog : undefined}>
      <div
        className="confirm-dialog" ref={dialogRef} role="alertdialog" aria-modal="true"
        aria-labelledby="update-dialog-title" onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: 420, margin: '0 16px' }}
      >
        <h3 id="update-dialog-title" className="confirm-dialog-title">{title}</h3>
        {body}
        {actions && <div className="confirm-dialog-actions">{actions}</div>}
      </div>
    </div>
  );
};

export default UpdateDialog;
