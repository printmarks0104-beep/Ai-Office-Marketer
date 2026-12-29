import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function AutomationCenterView() {
  const [schedules, setSchedules] = useState([]);
  const [logs, setLogs] = useState([]);
  const [name, setName] = useState('Daily Manila Publishing Check');
  const [cadence, setCadence] = useState('daily');
  const [hour, setHour] = useState(9);
  const [minute, setMinute] = useState(0);
  const [requireApproval, setRequireApproval] = useState(true);
  const [enabled, setEnabled] = useState(true);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const loadData = async () => {
    setError('');
    try {
      const res = await api.getAutomationSchedules();
      setSchedules(res.schedules || []);
      setLogs(res.logs || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.createAutomationSchedule({
        name,
        cadence,
        timezone_name: 'Asia/Manila',
        hour: Number(hour),
        minute: Number(minute),
        require_approval: requireApproval,
        enabled,
      });
      setNotice(`Created schedule "${res.schedule.name}" (Next run: ${res.schedule.next_run_local})`);
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleToggle = async (s) => {
    setBusy(true);
    setError('');
    try {
      await api.updateAutomationSchedule(s.id, { enabled: !s.enabled });
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRunNow = async (s) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.runAutomationNow(s.id);
      const r = res.result;
      setNotice(
        `Ran "${s.name}": status=${r.status}, published=${r.published_count || 0}, skipped_unapproved=${r.skipped_unapproved || 0}, expired_swept=${r.expired_swept || 0}`
      );
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleTick = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.tickAutomation();
      setNotice(`Checked ${res.checked_enabled} enabled schedules; executed ${res.executed_count} due job(s).`);
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id) => {
    setBusy(true);
    setError('');
    try {
      await api.deleteAutomationSchedule(id);
      setNotice('Schedule deleted.');
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      {notice && <div className="pill ok" style={{ padding: '10px 14px', borderRadius: 8 }}>{notice}</div>}
      {error && <div className="error-banner">{error}</div>}

      <div className="grid-2">
        <div className="card">
          <h2>Create Asia/Manila Automation Schedule</h2>
          <p className="muted">
            Schedules sweep expired posts, respect Approval Mode (never publishing unapproved drafts), and automatically pause when RAM pressure is high.
          </p>
          <form onSubmit={handleCreate} className="stack">
            <label>
              <span>Schedule Name</span>
              <input value={name} onChange={(e) => setName(e.target.value)} required />
            </label>
            <div className="grid-2">
              <label>
                <span>Cadence</span>
                <select value={cadence} onChange={(e) => setCadence(e.target.value)}>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </label>
              <label>
                <span>Run Time (Asia/Manila, 24h)</span>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input type="number" min={0} max={23} value={hour} onChange={(e) => setHour(e.target.value)} />
                  <input type="number" min={0} max={59} value={minute} onChange={(e) => setMinute(e.target.value)} />
                </div>
              </label>
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <input type="checkbox" checked={requireApproval} onChange={(e) => setRequireApproval(e.target.checked)} />
              <span>Require Explicit User Approval before publishing scheduled posts</span>
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
              <span>Enabled immediately</span>
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? 'Saving...' : 'Create Automation Schedule'}
            </button>
          </form>
        </div>

        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <h2>Active Schedules ({schedules.length})</h2>
            <button className="btn btn-secondary" onClick={handleTick} disabled={busy}>
              Tick Due Jobs
            </button>
          </div>
          {schedules.length === 0 ? (
            <p className="muted">No automation schedules configured yet.</p>
          ) : (
            <div className="stack">
              {schedules.map((s) => (
                <div key={s.id} className="card" style={{ padding: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong>{s.name}</strong>
                    <span className={`pill ${s.enabled ? 'ok' : 'warn'}`}>{s.enabled ? 'Enabled' : 'Paused'}</span>
                  </div>
                  <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                    Cadence: {s.cadence} · TZ: {s.timezone_name} · Approval Mode: {s.require_approval ? 'ON' : 'OFF'}
                  </div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    Next Run: {s.next_run_local || '—'} · Last Run: {s.last_run_local || 'Never'}
                  </div>
                  <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                    <button className="btn btn-primary" onClick={() => handleRunNow(s)} disabled={busy}>Run Now</button>
                    <button className="btn btn-secondary" onClick={() => handleToggle(s)} disabled={busy}>
                      {s.enabled ? 'Pause' : 'Enable'}
                    </button>
                    <button className="btn btn-secondary" onClick={() => handleDelete(s.id)} disabled={busy}>Delete</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h2>Recent Automation Execution Logs ({logs.length})</h2>
        {logs.length === 0 ? (
          <p className="muted">No automation runs logged yet.</p>
        ) : (
          <div className="stack">
            {logs.map((l) => (
              <div key={l.id} style={{ fontSize: 13, borderBottom: '1px solid var(--border)', paddingBottom: 6 }}>
                <span className={`pill ${l.level === 'INFO' ? 'ok' : 'warn'}`} style={{ marginRight: 8 }}>{l.level}</span>
                <strong>{l.message}</strong>
                <span className="muted" style={{ marginLeft: 8, fontSize: 11 }}>{l.created_at}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
