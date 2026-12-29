import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function BrandManagementView({ onUpdated }) {
  const [businesses, setBusinesses] = useState([]);
  const [form, setForm] = useState({
    name: '',
    industry: 'Printing Services',
    contact_phone: '',
    contact_email: '',
    address: '',
    target_customers: 'Local small businesses, schools, and event organizers',
    brand_voice: 'Friendly, clear, trustworthy, Taglish-ready',
    primary: '#1E3A8A',
    secondary: '#F59E0B',
    accent: '#10B981',
    services_text: 'Tarpaulin Printing - PHP 25/sq ft\nSticker Printing - PHP 150/sheet',
  });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const res = await api.getBusinesses();
      setBusinesses(res.businesses || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    setMessage('');
    const services_catalog = form.services_text
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [name, price] = line.split('-').map((p) => p.trim());
        return { name, price: price || '' };
      });

    try {
      await api.createBusiness({
        name: form.name,
        industry: form.industry,
        contact_phone: form.contact_phone,
        contact_email: form.contact_email,
        address: form.address,
        target_customers: form.target_customers,
        brand_voice: form.brand_voice,
        brand_colors: { primary: form.primary, secondary: form.secondary, accent: form.accent },
        services_catalog,
      });
      setMessage(`Saved business profile '${form.name}'. All AI employees will ground copy and posters in these real details.`);
      setForm((prev) => ({ ...prev, name: '' }));
      await load();
      if (onUpdated) onUpdated();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <form className="card" onSubmit={handleSave}>
        <h2>Brand Management & Business Profile</h2>
        <p className="muted" style={{ margin: 0 }}>
          Store real business details, colors, services, and prices so AI employees never invent offers or contact info.
        </p>
        {message && <div className="notice" style={{ marginTop: 10 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 10 }}>{error}</div>}
        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            Business Name
            <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g., Bacoor Print Hub" required />
          </label>
          <label className="field">
            Industry
            <input value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })} />
          </label>
          <label className="field">
            Phone / Messenger
            <input value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} placeholder="0917-xxx-xxxx" />
          </label>
          <label className="field">
            Address
            <input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} placeholder="Bacoor, Cavite" />
          </label>
          <label className="field">
            Primary Color
            <input type="color" value={form.primary} onChange={(e) => setForm({ ...form, primary: e.target.value })} />
          </label>
          <label className="field">
            Secondary Color
            <input type="color" value={form.secondary} onChange={(e) => setForm({ ...form, secondary: e.target.value })} />
          </label>
          <label className="field">
            Accent Color
            <input type="color" value={form.accent} onChange={(e) => setForm({ ...form, accent: e.target.value })} />
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Services & Prices (one per line: Name - Price)
            <textarea
              rows={3}
              value={form.services_text}
              onChange={(e) => setForm({ ...form, services_text: e.target.value })}
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 6, padding: 8 }}
            />
          </label>
        </div>
        <div style={{ marginTop: 12 }}>
          <button className="btn" type="submit">Save Business Profile</button>
        </div>
      </form>

      <div className="card">
        <h3>Saved Business Profiles ({businesses.length})</h3>
        {businesses.length === 0 ? (
          <p className="muted">No business profiles saved yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Business</th>
                <th>Industry</th>
                <th>Contact</th>
                <th>Brand Colors</th>
              </tr>
            </thead>
            <tbody>
              {businesses.map((b) => (
                <tr key={b.id}>
                  <td><strong>{b.name}</strong></td>
                  <td>{b.industry}</td>
                  <td>{b.contact_phone || b.address || '—'}</td>
                  <td>
                    <span style={{ display: 'inline-flex', gap: 6 }}>
                      {Object.values(b.brand?.brand_colors || {}).map((c, i) => (
                        <span key={i} style={{ width: 16, height: 16, borderRadius: 4, background: c, display: 'inline-block', border: '1px solid #fff3' }} />
                      ))}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
