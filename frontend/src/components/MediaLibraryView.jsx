import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function MediaLibraryView({ onReopenPoster }) {
  const [assets, setAssets] = useState([]);
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const res = await api.getMediaAssets();
      setAssets(res.assets || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <h2>Local Media Library ({assets.length})</h2>
        <button className="btn btn-secondary" onClick={load}>Refresh</button>
      </div>
      {error && <div className="error-banner">{error}</div>}
      {assets.length === 0 ? (
        <p className="muted">No generated posters or media assets yet.</p>
      ) : (
        <div className="grid-4">
          {assets.map((a) => (
            <div key={a.id} className="card" style={{ padding: 12, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <img
                src={a.file_url}
                alt={a.filename}
                style={{ width: '100%', height: 160, objectFit: 'cover', borderRadius: 8 }}
              />
              <div style={{ fontSize: 13 }}>
                <strong>{a.project_config?.headline || a.filename}</strong>
                <div className="muted">{a.width}x{a.height} · {a.mime_type}</div>
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                <button className="btn" style={{ flex: 1, fontSize: 12 }} onClick={() => onReopenPoster(a)}>
                  Edit Design
                </button>
                <a className="btn btn-secondary" style={{ fontSize: 12 }} href={a.file_url} download={a.filename}>
                  Save
                </a>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
