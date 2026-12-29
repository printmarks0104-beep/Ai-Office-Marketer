import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function ContentCalendarView() {
  const [posts, setPosts] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const res = await api.getCalendar();
      setPosts(res.posts || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleApprove = async (id) => {
    setError('');
    try {
      await api.approveScheduledPost(id);
      setMessage('Scheduled post approved.');
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCancel = async (id) => {
    setError('');
    try {
      await api.cancelScheduledPost(id);
      setMessage('Scheduled post cancelled.');
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSweep = async () => {
    setError('');
    try {
      const res = await api.sweepExpiredPosts();
      setMessage(`Expired-content check complete: ${res.expired_count} obsolete post(s) blocked from auto-publishing.`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2>Content Calendar & Social Media Queue (Asia/Manila)</h2>
          <p className="muted" style={{ margin: 0 }}>
            Duplicate-protected schedule with approval gating and expired-post protection.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="btn btn-secondary" onClick={handleSweep}>Sweep Expired Posts</button>
          <button className="btn btn-secondary" onClick={load}>Refresh</button>
        </div>
      </div>

      {message && <div className="notice" style={{ marginTop: 12 }}>{message}</div>}
      {error && <div className="error-banner" style={{ marginTop: 12 }}>{error}</div>}

      {posts.length === 0 ? (
        <p className="muted" style={{ marginTop: 16 }}>No scheduled posts yet. Create and schedule one from Content Studio or Campaign Manager.</p>
      ) : (
        <table className="table" style={{ marginTop: 14 }}>
          <thead>
            <tr>
              <th>Scheduled (Asia/Manila)</th>
              <th>Headline</th>
              <th>Approval</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {posts.map((p) => (
              <tr key={p.id}>
                <td>{p.scheduled_for_manila}</td>
                <td>
                  <strong>{p.headline}</strong>
                  {p.caption_preview && <div className="muted">{p.caption_preview}</div>}
                </td>
                <td>{p.approval_status}</td>
                <td>{p.publish_status}</td>
                <td style={{ display: 'flex', gap: 6 }}>
                  {p.approval_status !== 'approved' && p.publish_status === 'scheduled' && (
                    <button className="btn" style={{ padding: '4px 10px', fontSize: 12 }} onClick={() => handleApprove(p.id)}>
                      Approve
                    </button>
                  )}
                  {p.publish_status === 'scheduled' && (
                    <button className="btn btn-secondary" style={{ padding: '4px 10px', fontSize: 12 }} onClick={() => handleCancel(p.id)}>
                      Cancel
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
