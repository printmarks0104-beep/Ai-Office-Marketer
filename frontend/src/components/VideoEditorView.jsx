import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function VideoEditorView() {
  const [cutflow, setCutflow] = useState(null);
  const [embedCutFlow, setEmbedCutFlow] = useState(false);
  const [projects, setProjects] = useState([]);
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState({
    name: 'PrintMarks 9:16 Promo Reel',
    aspect_ratio: '9:16',
    resolution: '720p',
    fps: 30,
  });
  const [subtitleScript, setSubtitleScript] = useState(
    'Need fast tarpaulin or sticker printing?\nPrintMarks delivers crisp prints same day!\nMessage us now to order.'
  );
  const [srtPreview, setSrtPreview] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadAll = async () => {
    try {
      const [cf, pr] = await Promise.all([api.getCutFlowStatus(), api.getVideoProjects()]);
      setCutflow(cf);
      setProjects(pr.projects || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    setMessage('');
    try {
      const proj = await api.createVideoProject({
        ...form,
        timeline_config: { reference_style: 'marketing_reel_fast_cut', clips: [] },
      });
      setMessage(`Saved video project '${proj.name}' (${proj.aspect_ratio}, ${proj.resolution}).`);
      await loadAll();
      const detail = await api.getVideoProject(proj.id);
      setSelected(detail);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleReopen = async (id) => {
    setError('');
    try {
      const detail = await api.getVideoProject(id);
      setSelected(detail);
      setForm({
        name: detail.name,
        aspect_ratio: detail.aspect_ratio,
        resolution: detail.resolution,
        fps: detail.fps,
      });
      setMessage(`Reopened project '${detail.name}' (CutFlow manifest ready).`);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubtitles = async () => {
    if (!selected) return;
    setError('');
    setMessage('');
    try {
      const lines = subtitleScript.split('\n').map((l) => l.trim()).filter(Boolean);
      const res = await api.generateSubtitles(selected.id, {
        script_lines: lines,
        language: 'tl',
        model_size: 'tiny',
      });
      setSrtPreview(res.srt_preview);
      setMessage(`Generated ${res.segment_count} SRT subtitle cues (${res.engine_used}).`);
      await handleReopen(selected.id);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2>Video & Reels Editor — CutFlow AI Studio + Sequential FFmpeg Engine</h2>
          <p className="muted" style={{ margin: 0 }}>
            Bridges your <strong>CutFlow-AI-Studio</strong> NLE with our Ryzen 3 / 16 GB RAM CPU-first FFmpeg sequential H.264 renderer and independent Faster-Whisper SRT engine.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className={`pill ${cutflow?.connected ? 'ok' : ''}`}>
            CutFlow Local: {cutflow?.connected ? 'Connected (port 3000)' : 'Offline (FFmpeg Engine Active)'}
          </span>
          {cutflow?.connected && (
            <button className="btn" onClick={() => setEmbedCutFlow((v) => !v)}>
              {embedCutFlow ? 'Hide CutFlow Workspace' : 'Open CutFlow Workspace'}
            </button>
          )}
          <button className="btn btn-secondary" onClick={loadAll}>Check CutFlow</button>
        </div>
      </div>

      {message && <div className="notice">{message}</div>}
      {error && <div className="error-banner">{error}</div>}

      {embedCutFlow && cutflow?.connected && (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <iframe
            title="CutFlow AI Studio"
            src={cutflow.url}
            style={{ width: '100%', height: 560, border: 'none' }}
          />
        </div>
      )}

      <div className="grid-2">
        <form className="card" onSubmit={handleCreate}>
          <h3>Create / Configure Video Project</h3>
          <div className="form-grid" style={{ marginTop: 10 }}>
            <label className="field" style={{ gridColumn: 'span 2' }}>
              Project Name
              <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </label>
            <label className="field">
              Aspect Ratio
              <select value={form.aspect_ratio} onChange={(e) => setForm({ ...form, aspect_ratio: e.target.value })}>
                <option value="9:16">9:16 Vertical Reel</option>
                <option value="16:9">16:9 Landscape</option>
                <option value="1:1">1:1 Square</option>
              </select>
            </label>
            <label className="field">
              Render Preset
              <select value={form.resolution} onChange={(e) => setForm({ ...form, resolution: e.target.value })}>
                <option value="720p">720p (Low-Resource Preview)</option>
                <option value="1080p">1080p (Final H.264 Export)</option>
              </select>
            </label>
          </div>
          <div style={{ marginTop: 12 }}>
            <button className="btn" type="submit">Save New Video Project</button>
          </div>

          {selected && (
            <div style={{ marginTop: 16, paddingTop: 14, borderTop: '1px solid var(--border)' }}>
              <h3>Subtitle Studio (Independent SRT Generator)</h3>
              <textarea
                rows={4}
                value={subtitleScript}
                onChange={(e) => setSubtitleScript(e.target.value)}
                style={{ width: '100%', background: 'var(--bg-elevated)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 6, padding: 8 }}
              />
              <div style={{ marginTop: 8, display: 'flex', gap: 8 }}>
                <button type="button" className="btn btn-secondary" onClick={handleSubtitles}>
                  Generate SRT Subtitles
                </button>
                {selected.download_url && (
                  <a className="btn" href={selected.download_url} download>
                    Download Validated MP4
                  </a>
                )}
              </div>
              {srtPreview && (
                <pre style={{ marginTop: 10, padding: 10, background: '#070d19', borderRadius: 8, fontSize: 12, overflowX: 'auto' }}>
                  {srtPreview}
                </pre>
              )}
            </div>
          )}
        </form>

        <div className="card">
          <h3>Saved Video Projects ({projects.length})</h3>
          {projects.length === 0 ? (
            <p className="muted">No saved video projects yet.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Format</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {projects.map((p) => (
                  <tr key={p.id}>
                    <td><strong>{p.name}</strong></td>
                    <td>{p.aspect_ratio} · {p.resolution}</td>
                    <td>{p.render_status}{p.output_validated ? ' (Validated)' : ''}</td>
                    <td>
                      <button className="btn btn-secondary" onClick={() => handleReopen(p.id)}>
                        Reopen
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
