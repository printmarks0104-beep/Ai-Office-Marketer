import React from 'react';

export default function DashboardView({ summary, onNavigate, onRefresh }) {
  if (!summary) {
    return <div className="card">Loading live agency telemetry...</div>;
  }

  const { hardware, budget, providers, agents, counts } = summary;
  const ram = hardware?.memory || {};
  const deps = hardware?.dependencies || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h2>Local AI Marketing Agency — Operations Dashboard</h2>
          <div className="muted">{summary.phase}</div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="btn" onClick={() => onNavigate('team')}>
            Enter 3D AI Office
          </button>
          <button className="btn btn-secondary" onClick={onRefresh}>
            Refresh Telemetry
          </button>
        </div>
      </div>

      <div className="grid-4">
        <div className="card">
          <div className="muted">Available System RAM</div>
          <div className="metric-value">{ram.available_gb ?? '—'} GB</div>
          <div className="muted">
            of {ram.total_gb ?? '—'} GB ({ram.memory_pressure ? 'Memory Pressure' : 'Healthy >= 3 GB target'})
          </div>
        </div>

        <div className="card">
          <div className="muted">Monthly API Budget</div>
          <div className="metric-value">
            {budget ? `PHP ${budget.remaining_php} / ${budget.monthly_limit_php}` : '—'}
          </div>
          <div className="muted">
            Warn {budget?.warn_threshold_pct}% · Hard Stop {budget?.stop_threshold_pct}%
          </div>
        </div>

        <div className="card">
          <div className="muted">AI Marketing Team</div>
          <div className="metric-value">{agents?.length || 0} Employees</div>
          <div className="muted">Shared local-first AI router architecture</div>
        </div>

        <div className="card">
          <div className="muted">Local Runtime Readiness</div>
          <div className="metric-value">
            {deps.ffmpeg?.available ? 'FFmpeg Ready' : 'FFmpeg Missing'}
          </div>
          <div className="muted">
            Ollama: {deps.ollama?.running ? 'Online' : 'Offline (optional until Phase 2)'} · Campaigns: {counts?.campaigns ?? 0}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3>Configured AI Providers</h3>
          <table className="table">
            <thead>
              <tr>
                <th>Provider</th>
                <th>Type</th>
                <th>Default Model</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(providers || []).map((p) => (
                <tr key={p.provider_key}>
                  <td><strong>{p.display_name}</strong></td>
                  <td>{p.provider_type}</td>
                  <td><code>{p.default_model}</code></td>
                  <td>{p.enabled ? 'Enabled' : 'Disabled'} ({p.health_status})</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h3>Hardware & Low Resource Mode</h3>
          <div style={{ fontSize: 13, display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div><strong>OS:</strong> {hardware?.os?.system} {hardware?.os?.release} ({hardware?.os?.architecture})</div>
            <div><strong>CPU:</strong> {hardware?.cpu?.model} ({hardware?.cpu?.physical_cores}C / {hardware?.cpu?.logical_cores}T)</div>
            <div>
              <strong>GPU:</strong>{' '}
              {hardware?.gpu?.detected
                ? hardware.gpu.devices.map((g) => `${g.name} (${g.vram_total_mb || '?'} MB)`).join(', ')
                : 'CPU-First Mode (No mandatory CUDA)'}
            </div>
            <div><strong>Disk Free:</strong> {hardware?.disk?.free_gb} GB / {hardware?.disk?.total_gb} GB</div>
            <div>
              <strong>Low Resource Mode:</strong>{' '}
              {hardware?.low_resource_mode?.active ? 'Active' : 'Off'}{' '}
              ({hardware?.low_resource_mode?.recommended ? 'Recommended for this machine' : 'Optional'})
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
