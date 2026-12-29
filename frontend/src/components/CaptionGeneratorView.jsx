import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function CaptionGeneratorView() {
  const [topic, setTopic] = useState('Affordable tarpaulin & sticker printing in Bacoor');
  const [language, setLanguage] = useState('Taglish');
  const [captions, setCaptions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadCaptions = async () => {
    try {
      const res = await api.getCaptions();
      setCaptions(res.captions || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadCaptions();
  }, []);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await api.generateCaption({ topic, language });
      setMessage(
        `Generated ${res.language} caption via ${res.provider_key} (${res.model_id}) — QA: ${res.qa_status}.`
      );
      await loadCaptions();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <form className="card" onSubmit={handleGenerate}>
        <h2>Copywriter — Taglish, Filipino & English Caption Generator</h2>
        <p className="muted" style={{ margin: 0 }}>
          Generates grounded captions strictly from your saved business profile via the centralized AI Router and checks for exact duplicates automatically.
        </p>
        {message && <div className="notice" style={{ marginTop: 10 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 10 }}>{error}</div>}
        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            Language
            <select value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="Taglish">Taglish</option>
              <option value="Filipino">Filipino</option>
              <option value="English">English</option>
            </select>
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Promotion / Topic
            <input value={topic} onChange={(e) => setTopic(e.target.value)} required />
          </label>
        </div>
        <div style={{ marginTop: 12 }}>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? 'Generating...' : 'Generate Caption'}
          </button>
        </div>
      </form>

      <div className="card">
        <h3>Saved Captions ({captions.length})</h3>
        {captions.length === 0 ? (
          <p className="muted">No captions generated yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Language</th>
                <th>Headline</th>
                <th>Caption Preview</th>
                <th>QA</th>
              </tr>
            </thead>
            <tbody>
              {captions.map((c) => (
                <tr key={c.id}>
                  <td>{c.language}</td>
                  <td><strong>{c.headline}</strong></td>
                  <td>{c.caption}</td>
                  <td>{c.qa_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
