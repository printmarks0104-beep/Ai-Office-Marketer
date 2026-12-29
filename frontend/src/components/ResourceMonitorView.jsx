import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function ResourceMonitorView({ onLimitsUpdated }) {
  const [hardware, setHardware] = useState(null);
  const [limits, setLimits] = useState(null);
  const [guard, setGuard] = useState(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError('');
    try {
      const [hw, lim, status] = await Promise.all([
        api.getHardware(true),
        api.getResourceLimits(),
        api.getResourceGuardStatus(),
      ]);
      setHardware(hw);
      setLimits(lim);
      setGuard(status);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMessage('');
    setError('');
    try {
      const res = await api.updateResourceLimits(limits);
      setLimits(res.limits);
      setMessage('Low Resource Mode limits saved and persisted.');
      await load();
      if (onLimitsUpdated) onLimitsUpdated();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleTogglePause = async () => {
    if (!guard) return;
    setBusy(true);
    setMessage('');
    setError('');
    try {
      const next = !guard.paused_nonessential;
      const res = await api.togglePauseNonessential(next);
      setGuard(res);
      setMessage(next ? 'Nonessential background tasks paused.' : 'Nonessential tasks resumed.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleEmergencyStop = async () => {
    setBusy(true);
    setMessage('');
    setError('');
    try {
      const res = await api.emergencyStopTasks();
      setGuard(res.guard);
      setMessage(
        `Emergency Stop active: cleared ${res.cleared_jobs_count} active job(s), preserved ${res.tasks_preserved_as_pending} task(s) as pending.`
      );
      if (onLimitsUpdated) onLimitsUpdated();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleResume = async () => {
    setBusy(true);
    setMessage('');
    setError('');
    try {
      const res = await api.resumeResourceOperations();
      setGuard(res.guard);
      setMessage('Operations resumed. Sequential task processing is active.');
      if (onLimitsUpdated) onLimitsUpdated();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (!hardware || !limits) {
    return <div className="card">Detecting hardware resources...</div>;
  }

  const slots = guard?.slots || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <h2>Hardware Detection & Live Resource Guard</h2>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn btn-secondary" onClick={load} disabled={busy}>Re-scan Hardware</button>
            <button className="btn btn-secondary" onClick={handleTogglePause} disabled={busy}>
              {guard?.paused_nonessential ? 'Resume Nonessential' : 'Pause Nonessential Tasks'}
            </button>
            {guard?.emergency_stop_active ? (
              <button className="btn btn-primary" onClick={handleResume} disabled={busy}>
                Resume Operations
              </button>
            ) : (
              <button
                className="btn"
                style={{ background: '#dc2626', color: '#fff' }}
                onClick={handleEmergencyStop}
                disabled={busy}
              >
                Emergency Stop All Heavy Tasks
              </button>
            )}
          </div>
        </div>
        {message && <div className="pill ok" style={{ marginTop: 10, padding: '8px 12px', borderRadius: 8 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 10 }}>{error}</div>}
        {guard?.emergency_stop_active && (
          <div className="error-banner" style={{ marginTop: 10 }}>
            Emergency Stop is ACTIVE — new heavy LLM, video render, and transcription jobs are blocked until you click Resume Operations.
          </div>
        )}
        <div className="grid-4" style={{ marginTop: 14 }}>
          <div><div className="muted">CPU Usage</div><div className="metric-value">{hardware.cpu.utilization_percent}%</div></div>
          <div><div className="muted">RAM Used</div><div className="metric-value">{hardware.memory.used_percent}%</div></div>
          <div><div className="muted">RAM Available</div><div className="metric-value">{hardware.memory.available_mb} MB</div></div>
          <div><div className="muted">Disk Free</div><div className="metric-value">{hardware.disk.free_gb} GB</div></div>
        </div>
      </div>

      <div className="card">
        <h3>Sequential Workload Slots (Ryzen 3 / GTX 750 Ti Protection)</h3>
        <div className="grid-3" style={{ marginTop: 10 }}>
          <div className="card" style={{ padding: 12 }}>
            <div className="muted">LLM Requests</div>
            <strong>{slots.llm?.active ?? 0} / {slots.llm?.max ?? limits.max_active_llm_requests} active</strong>
          </div>
          <div className="card" style={{ padding: 12 }}>
            <div className="muted">FFmpeg Video Renders</div>
            <strong>{slots.video_render?.active ?? 0} / {slots.video_render?.max ?? limits.max_active_video_renders} active</strong>
          </div>
          <div className="card" style={{ padding: 12 }}>
            <div className="muted">Subtitle Transcriptions</div>
            <strong>{slots.transcription?.active ?? 0} / {slots.transcription?.max ?? limits.max_active_transcriptions} active</strong>
          </div>
        </div>
        <div style={{ marginTop: 10 }}>
          {(guard?.active_jobs || []).length === 0 ? (
            <span className="muted">No heavy jobs running right now.</span>
          ) : (
            guard.active_jobs.map((j) => (
              <div key={j.id} style={{ fontSize: 13, padding: '4px 0' }}>
                <span className="pill ok" style={{ marginRight: 8 }}>{j.slot_type}</span>
                <strong>{j.label}</strong> · started {j.started_at}
              </div>
            ))
          )}
        </div>
      </div>

      <form className="card" onSubmit={handleSave}>
        <h3>Configurable Low Resource Mode Limits</h3>
        <div className="form-grid" style={{ marginTop: 12 }}>
          <label className="field">
            Low Resource Mode
            <select
              value={limits.low_resource_mode ? 'true' : 'false'}
              onChange={(e) => setLimits({ ...limits, low_resource_mode: e.target.value === 'true' })}
            >
              <option value="true">Enabled (Recommended for Ryzen 3 / 16GB)</option>
              <option value="false">Disabled</option>
            </select>
          </label>
          <label className="field">
            Max Active LLM Requests
            <input
              type="number"
              min={1}
              max={4}
              value={limits.max_active_llm_requests}
              onChange={(e) => setLimits({ ...limits, max_active_llm_requests: Number(e.target.value) })}
            />
          </label>
          <label className="field">
            Max Active Video Renders
            <input
              type="number"
              min={1}
              max={2}
              value={limits.max_active_video_renders}
              onChange={(e) => setLimits({ ...limits, max_active_video_renders: Number(e.target.value) })}
            />
          </label>
          <label className="field">
            Max Active Transcriptions
            <input
              type="number"
              min={1}
              max={2}
              value={limits.max_active_transcriptions}
              onChange={(e) => setLimits({ ...limits, max_active_transcriptions: Number(e.target.value) })}
            />
          </label>
          <label className="field">
            LLM Context Limit (tokens)
            <input
              type="number"
              min={1024}
              max={32768}
              step={512}
              value={limits.llm_context_limit}
              onChange={(e) => setLimits({ ...limits, llm_context_limit: Number(e.target.value) })}
            />
          </label>
          <label className="field">
            Minimum Free RAM Reserve (MB)
            <input
              type="number"
              min={512}
              max={16384}
              step={256}
              value={limits.min_free_ram_mb}
              onChange={(e) => setLimits({ ...limits, min_free_ram_mb: Number(e.target.value) })}
            />
          </label>
        </div>
        <div style={{ marginTop: 16 }}>
          <button className="btn btn-primary" type="submit" disabled={busy}>Save Resource Limits</button>
        </div>
      </form>
    </div>
  );
}
