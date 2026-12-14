import { ThemePreference, getThemePreference, setThemePreference } from '../theme';
import React, { useState, useEffect } from 'react';
import { RotateCcw } from 'lucide-react';
import axios from 'axios';
import { CloseBehavior } from '../electron';
import EqualizerSettings from '../components/EqualizerSettings';
import UpdateCard from '../components/UpdateCard';
import ServersCard from './settings/ServersCard';
import { cardStyle, inputStyle, labelStyle, buttonStyle, secondaryButtonStyle } from './settings/styles';
import { getApiBase, getDefaultApiBase, setApiBase, resetApiBase, getApiToken, setApiToken } from '../config';

const SettingsPage: React.FC = () => {
  const [theme, setTheme] = useState<ThemePreference>(getThemePreference());
  const [closeBehavior, setCloseBehaviorState] = useState<CloseBehavior>('ask');

  const [resettingProgress, setResettingProgress] = useState(false);
  const [serverUrlDraft, setServerUrlDraft] = useState(getApiBase());
  const [serverUrlSaved, setServerUrlSaved] = useState(false);
  const [apiTokenDraft, setApiTokenDraft] = useState(getApiToken());

  useEffect(() => {
    window.electron?.getCloseBehavior().then((value) => {
      if (value) setCloseBehaviorState(value);
    });
  }, []);

  const handleCloseBehaviorChange = (value: CloseBehavior) => {
    setCloseBehaviorState(value);
    window.electron?.setCloseBehavior(value);
  };

  const handleSaveServerUrl = () => {
    const trimmed = serverUrlDraft.trim();
    if (!trimmed) return;
    setApiBase(trimmed);
    setApiToken(apiTokenDraft);
    setServerUrlDraft(getApiBase());
    setServerUrlSaved(true);
    setTimeout(() => setServerUrlSaved(false), 2000);
  };

  const handleResetServerUrl = () => {
    resetApiBase();
    setApiToken('');
    setApiTokenDraft('');
    setServerUrlDraft(getApiBase());
    setServerUrlSaved(true);
    setTimeout(() => setServerUrlSaved(false), 2000);
  };

  const handleResetAllProgress = async () => {
    if (!window.confirm("Réinitialiser toute la progression de lecture ? Tous les livres seront retirés de \"Reprendre l'écoute\".")) return;
    try {
      setResettingProgress(true);
      await axios.delete(`${getApiBase()}/progress`);
    } catch (error) {
      console.error('Failed to reset progress:', error);
    } finally {
      setResettingProgress(false);
    }
  };

  return (
    <div className="page-content">
      <div className="page-header">
        <h1 className="page-title">Paramètres</h1>
        <p className="page-subtitle">Personnalisez votre expérience</p>
      </div>

      <div style={{ ...cardStyle, marginTop: 0 }}>
        <div>
          <label style={labelStyle} htmlFor="settings-theme">Thème</label>
          <select
            id="settings-theme"
            className="settings-select"
            value={theme}
            onChange={(e) => {
              const next = e.target.value as ThemePreference;
              setTheme(next);
              setThemePreference(next);
            }}
            style={inputStyle}
          >
            <option value="dark">Sombre</option>
            <option value="light">Clair</option>
            <option value="auto">Auto</option>
          </select>
        </div>
      </div>

      {window.electron && (
        <div style={cardStyle}>
          <h2 style={{ color: 'var(--text-primary)', marginBottom: '15px' }}>Fermeture de l'application</h2>
          <label style={labelStyle} htmlFor="settings-close">Quand je clique sur fermer</label>
          <select
            id="settings-close"
            className="settings-select"
            value={closeBehavior}
            onChange={(e) => handleCloseBehaviorChange(e.target.value as CloseBehavior)}
            style={inputStyle}
          >
            <option value="ask">Toujours demander</option>
            <option value="tray">Réduire dans la barre système</option>
            <option value="quit">Fermer l'application</option>
          </select>
        </div>
      )}

      <div style={cardStyle}>
        <h2 style={{ color: 'var(--text-primary)', marginBottom: '15px' }}>Serveur Audook (NAS)</h2>
        <p style={{ color: 'var(--text-secondary)', fontSize: '13px', marginBottom: '15px' }}>
          Adresse du serveur Audook utilisé par l'appli, par exemple celui de votre NAS : <code>http://192.168.1.50:5000/api</code>.
        </p>
        <label style={labelStyle}>Serveur</label>
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            type="text"
            value={serverUrlDraft}
            onChange={(e) => setServerUrlDraft(e.target.value)}
            placeholder={getDefaultApiBase()}
            style={{ ...inputStyle, flex: 1, minWidth: '260px' }}
          />
          <button type="button" className="cta-button" onClick={handleSaveServerUrl} style={buttonStyle}>
            Enregistrer
          </button>
          <button type="button" className="cta-button" onClick={handleResetServerUrl} style={secondaryButtonStyle}>
            Réinitialiser
          </button>
        </div>
        <label style={{ ...labelStyle, marginTop: '15px' }}>Jeton d'accès (optionnel)</label>
        <input
          type="password"
          value={apiTokenDraft}
          onChange={(e) => setApiTokenDraft(e.target.value)}
          placeholder="Laisser vide si le serveur n'en demande pas"
          autoComplete="off"
          style={{ ...inputStyle, width: '100%', boxSizing: 'border-box' }}
        />
        <p style={{ color: 'var(--text-secondary)', fontSize: '12px', marginTop: '8px' }}>
          Seulement si le serveur a été lancé avec la variable <code>AUDOOK_API_TOKEN</code>. Enregistré avec l'adresse, par le bouton Enregistrer ci-dessus.
        </p>
        {serverUrlSaved && (
          <p role="status" style={{ color: 'var(--text-secondary)', fontSize: '12px', marginTop: '10px' }}>✓ Adresse enregistrée.</p>
        )}
      </div>

      <ServersCard />

      <EqualizerSettings />

      <div style={cardStyle}>
        <h2 style={{ color: 'var(--text-primary)', marginBottom: '15px' }}>Maintenance</h2>
        <p style={{ color: 'var(--text-secondary)', fontSize: '13px', marginBottom: '15px' }}>
          Retire tous les livres de la section "Reprendre l'écoute" en réinitialisant leur progression de lecture.
        </p>
        <button
          className="cta-button"
          onClick={handleResetAllProgress}
          disabled={resettingProgress}
          style={{
            background: 'var(--surface-muted)',
            color: 'var(--text-primary)',
            border: 'none',
            padding: '10px 18px',
            borderRadius: '999px',
            cursor: 'pointer',
            fontSize: '13px',
            fontWeight: 600,
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            opacity: resettingProgress ? 0.6 : 1
          }}
        >
          <RotateCcw size={14} /> Réinitialiser toutes les progressions
        </button>
      </div>

      <UpdateCard style={cardStyle} />

      <div style={cardStyle}>
        <h2 style={{ color: 'var(--text-primary)', marginBottom: '15px' }}>À propos</h2>
        <p style={{ color: 'var(--text-secondary)', marginBottom: '8px' }}>
          <strong>Audook</strong>{process.env.REACT_APP_VERSION ? ` v${process.env.REACT_APP_VERSION}` : ''}
        </p>
        <p style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>
          Lecteur d'audiolivres moderne et élégant pour Windows
        </p>
      </div>
    </div>
  );
};

export default SettingsPage;
