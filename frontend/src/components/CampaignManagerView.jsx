import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function CampaignManagerView({ onNavigate }) {
  const [campaigns, setCampaigns] = useState([]);
  const [selected, setSelected] = useState(null);
  const [name, setName] = useState('7-Day Printing Shop Promo');
  const [objective, setObjective] = useState('Create a seven-day promotional campaign for our printing business.');
  const [language, setLanguage] = useState('Taglish');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadCampaigns = async () => {
    try {
      const res = await api.getCampaigns();
      setCampaigns(res.campaigns || []);
    } catch (err) {
      setError(err.message);
    }
  };

  const loadDetail = async (id) => {
    try {
      const detail = await api.getCampaignDetail(id);
      setSelected(detail);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadCampaigns();
  }, []);

  const handlePlan = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await api.planSevenDayCampaign({ name, objective, language, require_approval: true });
      setMessage(`Planned 7-day campaign '${res.name}' with ${res.task_count} sequential agent tasks.`);
      await loadCampaigns();
      await loadDetail(res.campaign_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRun = async (campaignId) => {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await api.runCampaign(campaignId);
      setMessage(
        `Run finished: status=${res.status}, completed ${res.completed_tasks}/${res.total_tasks} tasks.` +
          (res.last_error ? ` Last issue: ${res.last_error}` : '')
      );
      await loadCampaigns();
      await loadDetail(campaignId);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRecover = async () => {
    setError('');
    try {
      const res = await api.recoverTasks();
      setMessage(`Recovery complete: ${res.recovered_count} interrupted task(s) reset to pending.`);
      if (selected) await loadDetail(selected.id);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <form className="card" onSubmit={handlePlan}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <h2>Multi-Agent Campaign Manager (7-Day Planner)</h2>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-secondary" onClick={handleRecover}>
              Recover Pending Tasks
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => onNavigate('team')}>
              Watch Live in 3D Office
            </button>
          </div>
        </div>
        {message && <div className="notice" style={{ marginTop: 10 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 10 }}>{error}</div>}
        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            Campaign Name
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label className="field">
            Preferred Language
            <select value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="Taglish">Taglish</option>
              <option value="Filipino">Filipino</option>
              <option value="English">English</option>
            </select>
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Campaign Objective
            <input value={objective} onChange={(e) => setObjective(e.target.value)} required />
          </label>
        </div>
        <div style={{ marginTop: 12 }}>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? 'Working...' : 'Plan 7-Day Campaign (8 AI Employees)'}
          </button>
        </div>
      </form>

      <div className="grid-2">
        <div className="card">
          <h3>Saved Campaigns</h3>
          {campaigns.length === 0 ? (
            <p className="muted">No campaigns planned yet.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Status</th>
                  <th>Progress</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {campaigns.map((c) => (
                  <tr key={c.id}>
                    <td><strong>{c.name}</strong></td>
                    <td>{c.status}</td>
                    <td>{c.completed_tasks}/{c.total_tasks}</td>
                    <td style={{ display: 'flex', gap: 6 }}>
                      <button className="btn btn-secondary" onClick={() => loadDetail(c.id)}>Inspect</button>
                      <button className="btn" disabled={busy} onClick={() => handleRun(c.id)}>Run</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h3>Campaign Task Queue (DAG)</h3>
          {!selected ? (
            <p className="muted">Select a campaign to inspect the 8-employee task pipeline.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Employee</th>
                  <th>Task</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {selected.tasks.map((t) => (
                  <tr key={t.id}>
                    <td>{t.priority}</td>
                    <td><code>{t.agent_slug}</code></td>
                    <td>{t.title}</td>
                    <td>
                      <span className={`status-dot status-${t.status === 'in_progress' ? 'working' : t.status}`} />
                      {t.status}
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
