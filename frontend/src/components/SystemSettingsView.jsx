import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function SystemSettingsView() {
  const [backups, setBackups] = useState([]);
  const [label, setLabel] = useState('manual');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadBackups = async () => {
    try {
      const data = await api.listBackups();
      setBackups(data.backups || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadBackups();
  }, []);

  const handleBackup = async () => {
    setMessage('');
    setError('');
    try {
      const res = await api.createBackup(label);
      setMessage(`Backup created: ${res.backup.filename} (${res.backup.size_bytes} bytes)`);
      await loadBackups();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRestore = async (filename) => {
    if (!window.confirm(`Restore database from ${filename}? A safety snapshot will be created first.`)) {
      return;
    }
    setMessage('');
    setError('');
    try {
      const res = await api.restoreBackup(filename);
      setMessage(`Database restored from ${res.restore.restored_from}. Integrity: ${res.restore.integrity}`);
      await loadBackups();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="card">
      <h2>System Settings — Local SQLite Backup & Restore</h2>
      <p className="muted">
        All agency data stays local in SQLite (WAL mode). Backups use SQLite online backup with automatic integrity checks.
      </p>
      {message && <div className="notice" style={{ marginBottom: 12 }}>{message}</div>}
      {error && <div className="error-banner" style={{ marginBottom: 12 }}>{error}</div>}

      <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end', marginBottom: 18, flexWrap: 'wrap' }}>
        <label className="field">
          Backup Label
          <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="manual" />
        </label>
        <button className="btn" onClick={handleBackup}>Create Database Backup</button>
      </div>

      <h3>Available Local Backups</h3>
      {backups.length === 0 ? (
        <p className="muted">No backups yet. Create one above to test local backup and restore.</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Size</th>
              <th>Modified (UTC)</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {backups.map((b) => (
              <tr key={b.filename}>
                <td><code>{b.filename}</code></td>
                <td>{b.size_bytes.toLocaleString()} bytes</td>
                <td>{b.modified_at}</td>
                <td>
                  <button className="btn btn-secondary" onClick={() => handleRestore(b.filename)}>
                    Restore
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
