import React, { useState, useEffect, useCallback } from 'react';
import { RefreshCw, Eye, EyeOff } from 'lucide-react';
import axios from 'axios';
import { getApiBase } from '../../config';
import { cardStyle, inputStyle, labelStyle, buttonStyle, secondaryButtonStyle, iconButtonStyle } from './styles';

type ServerType = 'plex' | 'audiobookshelf' | 'local';

interface ServerEntry {
  id: string;
  type: ServerType;
  name: string;
  url: string;
  remote_url: string | null;
  use_remote: boolean;
  hidden: boolean;
  sync_enabled: boolean;
  last_sync: string | null;
}

const TYPE_LABELS: Record<ServerType, string> = {
  plex: 'Plex',
  audiobookshelf: 'Audiobookshelf',
  local: 'Dossier local'
};

// "Serveurs" card of the Settings page: list, add, scan, hide, remote access
// and delete the library sources (Plex, Audiobookshelf, local folders).
const ServersCard: React.FC = () => {
  const [servers, setServers] = useState<ServerEntry[]>([]);
  const [loadingServers, setLoadingServers] = useState(true);
  const [showAddForm, setShowAddForm] = useState(false);
  const [formType, setFormType] = useState<ServerType>('audiobookshelf');
  const [formName, setFormName] = useState('');
  const [formUrl, setFormUrl] = useState('');
  const [formApiKey, setFormApiKey] = useState('');
  const [formUsername, setFormUsername] = useState('');
  const [formPassword, setFormPassword] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [busyServerId, setBusyServerId] = useState<string | null>(null);
  const [syncingAll, setSyncingAll] = useState(false);
  const [remoteUrlDrafts, setRemoteUrlDrafts] = useState<Record<string, string>>({});
  const [savingRemoteId, setSavingRemoteId] = useState<string | null>(null);
  const [togglingHiddenId, setTogglingHiddenId] = useState<string | null>(null);

  const loadServers = useCallback(async () => {
    try {
      setLoadingServers(true);
      const response = await axios.get(`${getApiBase()}/servers`);
      setServers(response.data);
    } catch (error) {
      console.error('Failed to load servers:', error);
    } finally {
      setLoadingServers(false);
    }
  }, []);

  useEffect(() => {
    loadServers();
  }, [loadServers]);

  const resetForm = () => {
    setFormName('');
    setFormUrl('');
    setFormApiKey('');
    setFormUsername('');
    setFormPassword('');
    setFormError(null);
  };

  const handleBrowseFolder = async () => {
    if (!window.electron) {
      setFormError("Sélection de dossier indisponible hors de l'application Electron");
      return;
    }
    const folder = await window.electron.selectFolder();
    if (folder) {
      setFormUrl(folder);
      if (!formName) {
        const parts = folder.split(/[\\/]/).filter(Boolean);
        setFormName(parts[parts.length - 1] || 'Dossier local');
      }
    }
  };

  const handleAddServer = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!formName.trim() || !formUrl.trim()) {
      setFormError('Le nom et l\'URL (ou le dossier) sont requis');
      return;
    }

    const payload: any = { type: formType, name: formName.trim(), url: formUrl.trim() };
    if (formType === 'plex') {
      payload.api_key = formApiKey.trim();
    } else if (formType === 'audiobookshelf') {
      payload.username = formUsername.trim();
      payload.password = formPassword;
    }

    try {
      setSubmitting(true);
      await axios.post(`${getApiBase()}/servers`, payload);
      resetForm();
      setShowAddForm(false);
      await loadServers();
    } catch (error: any) {
      setFormError(error?.response?.data?.error || 'Impossible de se connecter au serveur');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteServer = async (id: string, name: string) => {
    if (!window.confirm(`Supprimer le serveur "${name}" ?`)) return;
    try {
      setBusyServerId(id);
      await axios.delete(`${getApiBase()}/servers/${id}`);
      await loadServers();
    } catch (error) {
      console.error('Failed to delete server:', error);
    } finally {
      setBusyServerId(null);
    }
  };

  const handleScanServer = async (id: string) => {
    try {
      setBusyServerId(id);
      await axios.post(`${getApiBase()}/servers/${id}/scan`);
      await loadServers();
    } catch (error) {
      console.error('Failed to scan server:', error);
    } finally {
      setBusyServerId(null);
    }
  };

  const handleSaveRemoteUrl = async (id: string) => {
    const remoteUrl = (remoteUrlDrafts[id] ?? '').trim();
    try {
      setSavingRemoteId(id);
      await axios.post(`${getApiBase()}/servers/${id}/remote-access`, { remote_url: remoteUrl || null });
      await loadServers();
    } catch (error) {
      console.error('Failed to save remote URL:', error);
    } finally {
      setSavingRemoteId(null);
    }
  };

  const handleToggleRemote = async (server: ServerEntry) => {
    try {
      setSavingRemoteId(server.id);
      await axios.post(`${getApiBase()}/servers/${server.id}/remote-access`, { use_remote: !server.use_remote });
      await loadServers();
    } catch (error) {
      console.error('Failed to toggle remote access:', error);
    } finally {
      setSavingRemoteId(null);
    }
  };

  const handleToggleHidden = async (server: ServerEntry) => {
    try {
      setTogglingHiddenId(server.id);
      await axios.post(`${getApiBase()}/servers/${server.id}/hidden`, { hidden: !server.hidden });
      await loadServers();
    } catch (error) {
      console.error('Failed to toggle server visibility:', error);
    } finally {
      setTogglingHiddenId(null);
    }
  };

  const handleSyncAll = async () => {
    if (syncingAll) return;
    try {
      setSyncingAll(true);
      await axios.post(`${getApiBase()}/sync`);

      const pollInterval = setInterval(async () => {
        try {
          const statusRes = await axios.get(`${getApiBase()}/sync/status`);
          if (!statusRes.data.syncing) {
            clearInterval(pollInterval);
            setSyncingAll(false);
            await loadServers();
          }
        } catch (error) {
          console.error('Failed to poll sync status:', error);
          clearInterval(pollInterval);
          setSyncingAll(false);
        }
      }, 800);
    } catch (error) {
      console.error('Failed to sync:', error);
      setSyncingAll(false);
    }
  };


  return (
    <div style={cardStyle}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
        <h2 style={{ color: 'var(--text-primary)', margin: 0 }}>Serveurs</h2>
        <div style={{ display: 'flex', gap: '10px' }}>
          <button
            onClick={handleSyncAll}
            disabled={syncingAll}
            className="cta-button"
            style={{ ...secondaryButtonStyle, display: 'flex', alignItems: 'center', gap: '8px', opacity: syncingAll ? 0.7 : 1 }}
          >
            <RefreshCw size={14} className={syncingAll ? 'spin' : ''} />
            {syncingAll ? 'Synchronisation...' : 'Synchroniser tout'}
          </button>
          <button
            onClick={() => {
              setShowAddForm(!showAddForm);
              resetForm();
            }}
            className="cta-button"
            style={buttonStyle}
          >
            {showAddForm ? 'Annuler' : '+ Ajouter un serveur'}
          </button>
        </div>
      </div>

      {showAddForm && (
        <form
          onSubmit={handleAddServer}
          style={{
            backgroundColor: 'var(--surface-muted)',
            borderRadius: 'var(--radius-sm)',
            padding: '20px',
            marginBottom: '20px'
          }}
        >
          <div style={{ marginBottom: '15px' }}>
            <label style={labelStyle}>Type de serveur</label>
            <select
              className="settings-select"
              value={formType}
              onChange={(e) => {
                setFormType(e.target.value as ServerType);
                setFormUrl('');
              }}
              style={inputStyle}
            >
              <option value="audiobookshelf">Audiobookshelf</option>
              <option value="plex">Plex</option>
              <option value="local">Dossier local</option>
            </select>
          </div>

          <div style={{ marginBottom: '15px' }}>
            <label style={labelStyle}>Nom</label>
            <input
              type="text"
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
              placeholder="Mon serveur"
              style={inputStyle}
            />
          </div>

          {formType === 'local' ? (
            <div style={{ marginBottom: '15px' }}>
              <label style={labelStyle}>Dossier</label>
              <div style={{ display: 'flex', gap: '10px' }}>
                <input
                  type="text"
                  value={formUrl}
                  onChange={(e) => setFormUrl(e.target.value)}
                  placeholder="C:\Musique\Livres audio"
                  style={{ ...inputStyle, flex: 1 }}
                />
                <button type="button" className="cta-button" onClick={handleBrowseFolder} style={secondaryButtonStyle}>
                  Parcourir
                </button>
              </div>
            </div>
          ) : (
            <div style={{ marginBottom: '15px' }}>
              <label style={labelStyle}>URL du serveur</label>
              <input
                type="text"
                value={formUrl}
                onChange={(e) => setFormUrl(e.target.value)}
                placeholder={formType === 'plex' ? 'http://192.168.1.100:32400' : 'http://votre-nas:13378'}
                style={inputStyle}
              />
            </div>
          )}

          {formType === 'plex' && (
            <div style={{ marginBottom: '15px' }}>
              <label style={labelStyle}>Clé API (token)</label>
              <input
                type="text"
                value={formApiKey}
                onChange={(e) => setFormApiKey(e.target.value)}
                style={inputStyle}
              />
            </div>
          )}

          {formType === 'audiobookshelf' && (
            <>
              <div style={{ marginBottom: '15px' }}>
                <label style={labelStyle}>Nom d'utilisateur</label>
                <input
                  type="text"
                  value={formUsername}
                  onChange={(e) => setFormUsername(e.target.value)}
                  style={inputStyle}
                />
              </div>
              <div style={{ marginBottom: '15px' }}>
                <label style={labelStyle}>Mot de passe</label>
                <input
                  type="password"
                  value={formPassword}
                  onChange={(e) => setFormPassword(e.target.value)}
                  style={inputStyle}
                />
              </div>
            </>
          )}

          {formError && (
            <p style={{ color: '#ff6b6b', fontSize: '13px', marginBottom: '15px' }}>{formError}</p>
          )}

          <button type="submit" className="cta-button" disabled={submitting} style={{ ...buttonStyle, opacity: submitting ? 0.6 : 1 }}>
            {submitting ? 'Connexion...' : 'Enregistrer'}
          </button>
        </form>
      )}

      {loadingServers ? (
        <p style={{ color: 'var(--text-secondary)' }}>Chargement...</p>
      ) : servers.length === 0 ? (
        <p style={{ color: 'var(--text-secondary)' }}>Aucun serveur configuré</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {servers.map((server) => (
            <div
              key={server.id}
              style={{
                backgroundColor: 'var(--surface-muted)',
                borderRadius: 'var(--radius-sm)',
                padding: '14px 18px'
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <div style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                    {server.name}{' '}
                    <span style={{ color: 'var(--text-secondary)', fontSize: '12px', fontWeight: 400 }}>
                      ({TYPE_LABELS[server.type]})
                    </span>
                    {server.hidden && (
                      <span style={{ color: 'var(--text-tertiary)', fontSize: '12px', fontWeight: 400 }}> · masqué de la bibliothèque</span>
                    )}
                  </div>
                  <div style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>
                    {server.use_remote && server.remote_url ? server.remote_url : server.url}
                    {server.use_remote && server.remote_url && (
                      <span style={{ color: 'var(--text-secondary)', fontWeight: 600 }}> (distant)</span>
                    )}
                  </div>
                  <div style={{ color: 'var(--text-secondary)', fontSize: '11px' }}>
                    {server.last_sync ? `Dernière sync : ${new Date(server.last_sync).toLocaleString('fr-FR')}` : 'Jamais synchronisé'}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    onClick={() => handleToggleHidden(server)}
                    disabled={togglingHiddenId === server.id}
                    className="cta-button"
                    title={server.hidden ? 'Afficher dans la bibliothèque' : 'Masquer de la bibliothèque'}
                    style={{
                      ...iconButtonStyle,
                      opacity: togglingHiddenId === server.id ? 0.6 : 1,
                      color: server.hidden ? 'var(--text-tertiary)' : 'var(--text-primary)'
                    }}
                  >
                    {server.hidden ? <EyeOff size={14} /> : <Eye size={14} />}
                  </button>
                  <button
                    onClick={() => handleScanServer(server.id)}
                    disabled={busyServerId === server.id}
                    className="cta-button"
                    style={{ ...secondaryButtonStyle, opacity: busyServerId === server.id ? 0.6 : 1 }}
                  >
                    Scanner
                  </button>
                  <button
                    onClick={() => handleDeleteServer(server.id, server.name)}
                    disabled={busyServerId === server.id}
                    className="cta-button"
                    style={{ ...secondaryButtonStyle, color: '#ff6b6b', opacity: busyServerId === server.id ? 0.6 : 1 }}
                  >
                    Supprimer
                  </button>
                </div>
              </div>

              {server.type === 'audiobookshelf' && (
                <div
                  style={{
                    marginTop: '12px',
                    paddingTop: '12px',
                    borderTop: '1px solid var(--border)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    flexWrap: 'wrap'
                  }}
                >
                  <input
                    type="text"
                    value={remoteUrlDrafts[server.id] ?? server.remote_url ?? ''}
                    onChange={(e) => setRemoteUrlDrafts(prev => ({ ...prev, [server.id]: e.target.value }))}
                    onBlur={() => {
                      if ((remoteUrlDrafts[server.id] ?? server.remote_url ?? '') !== (server.remote_url ?? '')) {
                        handleSaveRemoteUrl(server.id);
                      }
                    }}
                    placeholder="URL distante (ex: https://abs.mondomaine.com)"
                    style={{ ...inputStyle, flex: 1, minWidth: '220px', padding: '8px 14px', fontSize: '12px' }}
                  />
                  <label
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '8px',
                      fontSize: '12px',
                      color: 'var(--text-primary)',
                      cursor: server.remote_url ? 'pointer' : 'not-allowed',
                      opacity: server.remote_url ? 1 : 0.5,
                      whiteSpace: 'nowrap'
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={server.use_remote}
                      disabled={!server.remote_url || savingRemoteId === server.id}
                      onChange={() => handleToggleRemote(server)}
                      style={{ cursor: 'pointer', width: '16px', height: '16px' }}
                    />
                    Accès distant
                  </label>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default ServersCard;
