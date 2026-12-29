import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function ContentStudioView({ onNavigate }) {
  const [items, setItems] = useState([]);
  const [media, setMedia] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [form, setForm] = useState({
    content_type: 'facebook_post',
    language: 'Taglish',
    headline: '',
    caption: '',
    hashtags_text: '#LocalBusiness #PromoPH',
    call_to_action: 'Message us today!',
    media_asset_id: '',
    schedule_iso: '2026-12-29T09:00:00+08:00',
  });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [cRes, mRes] = await Promise.all([api.getContentItems(), api.getMediaAssets()]);
      setItems(cRes.items || []);
      setMedia(mRes.assets || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const selectItem = (item) => {
    setSelectedId(item.id);
    setForm((prev) => ({
      ...prev,
      content_type: item.content_type || 'facebook_post',
      language: item.language || 'Taglish',
      headline: item.headline || '',
      caption: item.caption || '',
      hashtags_text: (item.hashtags || []).join(' '),
      call_to_action: item.call_to_action || '',
    }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    setMessage('');
    const hashtags = form.hashtags_text.split(/\s+/).filter(Boolean);
    const payload = {
      content_type: form.content_type,
      language: form.language,
      headline: form.headline,
      caption: form.caption,
      hashtags,
      call_to_action: form.call_to_action,
    };
    try {
      if (selectedId) {
        await api.updateContentDraft(selectedId, payload);
        setMessage('Draft updated.');
      } else {
        const created = await api.createContentDraft(payload);
        setSelectedId(created.id);
        setMessage(`Draft saved (${created.qa_status}).`);
      }
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAction = async (fn, successMsg) => {
    if (!selectedId) return;
    setError('');
    setMessage('');
    try {
      await fn(selectedId);
      setMessage(successMsg);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSchedule = async () => {
    if (!selectedId) return;
    setError('');
    setMessage('');
    try {
      const res = await api.schedulePost({
        content_id: selectedId,
        media_asset_id: form.media_asset_id || null,
        scheduled_for_iso: form.schedule_iso,
        timezone_name: 'Asia/Manila',
      });
      setMessage(`Scheduled for ${res.scheduled_for_manila} (${res.approval_status}).`);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="grid-2">
      <form className="card" onSubmit={handleSave}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2>Content Studio</h2>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setSelectedId(null);
              setForm((p) => ({ ...p, headline: '', caption: '' }));
            }}
          >
            New Draft
          </button>
        </div>
        {message && <div className="notice" style={{ marginTop: 10 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 10 }}>{error}</div>}
        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            Content Type
            <select value={form.content_type} onChange={(e) => setForm({ ...form, content_type: e.target.value })}>
              <option value="facebook_post">Facebook Image Post</option>
              <option value="promotional_poster">Promotional Poster</option>
              <option value="product_announcement">Product Announcement</option>
              <option value="educational_content">Educational Content</option>
              <option value="promotional_reel">Promotional Reel</option>
              <option value="seasonal_promotion">Seasonal Promotion</option>
            </select>
          </label>
          <label className="field">
            Language
            <select value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
              <option value="Taglish">Taglish</option>
              <option value="Filipino">Filipino</option>
              <option value="English">English</option>
            </select>
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Headline
            <input value={form.headline} onChange={(e) => setForm({ ...form, headline: e.target.value })} required />
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Caption
            <textarea
              rows={4}
              value={form.caption}
              onChange={(e) => setForm({ ...form, caption: e.target.value })}
              required
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)', border: '1px solid var(--border)', borderRadius: 6, padding: 8 }}
            />
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Hashtags
            <input value={form.hashtags_text} onChange={(e) => setForm({ ...form, hashtags_text: e.target.value })} />
          </label>
          <label className="field">
            Call to Action
            <input value={form.call_to_action} onChange={(e) => setForm({ ...form, call_to_action: e.target.value })} />
          </label>
          <label className="field">
            Attach Poster / Media
            <select value={form.media_asset_id} onChange={(e) => setForm({ ...form, media_asset_id: e.target.value })}>
              <option value="">None</option>
              {media.map((m) => (
                <option key={m.id} value={m.id}>{m.filename} ({m.width}x{m.height})</option>
              ))}
            </select>
          </label>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 14 }}>
          <button className="btn" type="submit">{selectedId ? 'Save Changes' : 'Save Draft'}</button>
          {selectedId && (
            <>
              <button type="button" className="btn btn-secondary" onClick={() => handleAction(api.duplicateContentDraft, 'Duplicated as new variation.')}>
                Duplicate Variation
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => handleAction(api.submitContentApproval, 'Submitted for approval.')}>
                Submit for Approval
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => handleAction(api.approveContent, 'Content approved.')}>
                Approve
              </button>
            </>
          )}
        </div>
        {selectedId && (
          <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--border)', display: 'flex', gap: 8, alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <label className="field" style={{ flex: 1 }}>
              Schedule Time (Asia/Manila ISO)
              <input value={form.schedule_iso} onChange={(e) => setForm({ ...form, schedule_iso: e.target.value })} />
            </label>
            <button type="button" className="btn" onClick={handleSchedule}>Schedule to Calendar</button>
            <button type="button" className="btn btn-secondary" onClick={() => onNavigate('calendar')}>Open Calendar</button>
          </div>
        )}
      </form>

      <div className="card">
        <h3>Content Drafts & Variations ({items.length})</h3>
        {items.length === 0 ? (
          <p className="muted">No content drafts yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Headline</th>
                <th>Type</th>
                <th>Approval</th>
                <th>QA</th>
              </tr>
            </thead>
            <tbody>
              {items.map((c) => (
                <tr key={c.id} style={{ cursor: 'pointer' }} onClick={() => selectItem(c)}>
                  <td><strong>{c.headline}</strong></td>
                  <td>{c.content_type}</td>
                  <td>{c.approval_status}</td>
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
