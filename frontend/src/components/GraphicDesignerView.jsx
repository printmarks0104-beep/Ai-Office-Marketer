import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function GraphicDesignerView({ reopenAsset, onClearReopen }) {
  const [form, setForm] = useState({
    asset_id: null,
    template: 'promo_bold',
    preset: '1080x1080',
    export_format: 'PNG',
    promo_badge: 'LIMITED PROMO',
    headline: 'High-Quality Tarpaulin & Sticker Printing',
    subheadline: 'Fast turnaround, vibrant waterproof prints for your business and events.',
    price_text: 'Starts at PHP 25 / sq ft',
    cta_text: 'Message us today for a free quote!',
    primary_color: '#1E3A8A',
    secondary_color: '#F59E0B',
    accent_color: '#10B981',
  });
  const [rendered, setRendered] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (reopenAsset && reopenAsset.project_config) {
      const cfg = reopenAsset.project_config;
      setForm({
        asset_id: reopenAsset.id,
        template: cfg.template || 'promo_bold',
        preset: cfg.preset || '1080x1080',
        export_format: cfg.export_format || 'PNG',
        promo_badge: cfg.promo_badge || '',
        headline: cfg.headline || '',
        subheadline: cfg.subheadline || '',
        price_text: cfg.price_text || '',
        cta_text: cfg.cta_text || '',
        primary_color: cfg.primary_color || '#1E3A8A',
        secondary_color: cfg.secondary_color || '#F59E0B',
        accent_color: cfg.accent_color || '#10B981',
      });
      setRendered(reopenAsset);
      setMessage(`Reopened editable poster project: ${reopenAsset.filename}`);
    }
  }, [reopenAsset]);

  const handleRender = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await api.renderPoster(form);
      setRendered(res);
      setForm((prev) => ({ ...prev, asset_id: res.id }));
      setMessage(`Rendered ${res.width}x${res.height} ${form.export_format} poster (${res.file_size_bytes.toLocaleString()} bytes) locally with Pillow + OpenCV.`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid-2">
      <form className="card" onSubmit={handleRender}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>Local Graphic Designer (Pillow + OpenCV)</h2>
          {form.asset_id && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                setForm((p) => ({ ...p, asset_id: null }));
                if (onClearReopen) onClearReopen();
              }}
            >
              New Design
            </button>
          )}
        </div>
        {message && <div className="notice" style={{ marginTop: 10 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 10 }}>{error}</div>}
        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            Template
            <select value={form.template} onChange={(e) => setForm({ ...form, template: e.target.value })}>
              <option value="promo_bold">Promo Bold</option>
              <option value="service_spotlight">Service Spotlight</option>
              <option value="seasonal_banner">Seasonal Banner</option>
              <option value="minimal_price_card">Minimal Price Card</option>
            </select>
          </label>
          <label className="field">
            Dimensions
            <select value={form.preset} onChange={(e) => setForm({ ...form, preset: e.target.value })}>
              <option value="1080x1080">1080x1080 (FB Square)</option>
              <option value="1080x1350">1080x1350 (FB Portrait)</option>
              <option value="1200x630">1200x630 (FB Landscape)</option>
              <option value="1080x1920">1080x1920 (Story / Reel Cover)</option>
            </select>
          </label>
          <label className="field">
            Export Format
            <select value={form.export_format} onChange={(e) => setForm({ ...form, export_format: e.target.value })}>
              <option value="PNG">PNG</option>
              <option value="JPEG">JPEG</option>
            </select>
          </label>
          <label className="field">
            Promo Badge
            <input value={form.promo_badge} onChange={(e) => setForm({ ...form, promo_badge: e.target.value })} />
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Headline
            <input value={form.headline} onChange={(e) => setForm({ ...form, headline: e.target.value })} required />
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Subheadline
            <input value={form.subheadline} onChange={(e) => setForm({ ...form, subheadline: e.target.value })} />
          </label>
          <label className="field">
            Price Callout
            <input value={form.price_text} onChange={(e) => setForm({ ...form, price_text: e.target.value })} />
          </label>
          <label className="field">
            Call to Action
            <input value={form.cta_text} onChange={(e) => setForm({ ...form, cta_text: e.target.value })} />
          </label>
          <label className="field">
            Primary Color
            <input type="color" value={form.primary_color} onChange={(e) => setForm({ ...form, primary_color: e.target.value })} />
          </label>
          <label className="field">
            Secondary Color
            <input type="color" value={form.secondary_color} onChange={(e) => setForm({ ...form, secondary_color: e.target.value })} />
          </label>
          <label className="field">
            Accent Color
            <input type="color" value={form.accent_color} onChange={(e) => setForm({ ...form, accent_color: e.target.value })} />
          </label>
        </div>
        <div style={{ marginTop: 14 }}>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? 'Rendering...' : form.asset_id ? 'Update & Re-render Poster' : 'Generate Promotional Poster'}
          </button>
        </div>
      </form>

      <div className="card">
        <h3>Live Rendered Poster Preview</h3>
        {!rendered ? (
          <p className="muted">Configure your poster on the left and click Generate Promotional Poster.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <img
              src={`${rendered.file_url}?t=${Date.now()}`}
              alt={rendered.filename}
              style={{ width: '100%', maxHeight: 460, objectFit: 'contain', borderRadius: 10, border: '1px solid var(--border)' }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="muted">
                {rendered.filename} ({rendered.width}x{rendered.height})
              </span>
              <a className="btn btn-secondary" href={rendered.file_url} download={rendered.filename}>
                Download {rendered.project_config?.export_format || 'Image'}
              </a>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
