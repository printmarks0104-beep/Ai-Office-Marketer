import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

function fmtMetric(val, suffix = '') {
  if (val === null || val === undefined) return 'N/A (Unavailable)';
  return `${val}${suffix}`;
}

export default function MarketingAnalyticsView() {
  const [periodType, setPeriodType] = useState('weekly');
  const [report, setReport] = useState(null);
  const [publications, setPublications] = useState([]);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const loadAll = async (period = periodType) => {
    setError('');
    try {
      const [rep, pubRes] = await Promise.all([
        api.getAnalyticsReport(period, false),
        api.getFacebookPublications(),
      ]);
      setReport(rep);
      setPublications((pubRes.publications || []).filter((p) => p.status === 'published'));
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll(periodType);
  }, [periodType]);

  const handleSync = async (pubId) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.syncFacebookInsights(pubId);
      setNotice(`Synced real insights for publication (Unavailable metrics: ${(res.record.unavailable_metrics || []).join(', ') || 'None'}).`);
      await loadAll(periodType);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleExportReport = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const rep = await api.getAnalyticsReport(periodType, true);
      setReport(rep);
      setNotice(`Exported real-data analytics report to ${rep.exported_relative_path}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const totals = report?.totals || {};

  return (
    <div className="stack">
      {notice && <div className="pill ok" style={{ padding: '10px 14px', borderRadius: 8 }}>{notice}</div>}
      {error && <div className="error-banner">{error}</div>}

      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2>Marketing Analytics (Real Data Only)</h2>
          <p className="muted">
            Zero fabricated metrics. Missing or unpermitted Facebook metrics are explicitly labeled <strong>N/A (Unavailable)</strong>.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <select value={periodType} onChange={(e) => setPeriodType(e.target.value)}>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
          <button className="btn btn-primary" onClick={handleExportReport} disabled={busy}>
            Export Report JSON
          </button>
        </div>
      </div>

      <div className="grid-4">
        <div className="card">
          <div className="muted">Published Posts</div>
          <h2>{report?.published_posts_count ?? 0}</h2>
        </div>
        <div className="card">
          <div className="muted">Real Reach</div>
          <h2>{fmtMetric(totals.reach)}</h2>
        </div>
        <div className="card">
          <div className="muted">Impressions</div>
          <h2>{fmtMetric(totals.impressions)}</h2>
        </div>
        <div className="card">
          <div className="muted">Engagement Rate</div>
          <h2>{fmtMetric(report?.overall_engagement_rate, '%')}</h2>
        </div>
      </div>

      <div className="grid-4">
        <div className="card"><div className="muted">Reactions</div><h3>{fmtMetric(totals.reactions)}</h3></div>
        <div className="card"><div className="muted">Comments</div><h3>{fmtMetric(totals.comments)}</h3></div>
        <div className="card"><div className="muted">Shares</div><h3>{fmtMetric(totals.shares)}</h3></div>
        <div className="card"><div className="muted">Clicks / Video Views</div><h3>{fmtMetric(totals.clicks)} / {fmtMetric(totals.video_views)}</h3></div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>Sync Live Facebook Post Insights ({publications.length})</h2>
          {publications.length === 0 ? (
            <p className="muted">No published Facebook posts yet. Publish an approved post in Tab 10 first.</p>
          ) : (
            <div className="stack">
              {publications.map((p) => (
                <div key={p.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border)', paddingBottom: 8 }}>
                  <div>
                    <strong>{p.platform_post_id}</strong>
                    <div className="muted" style={{ fontSize: 12 }}>{p.published_at || p.created_at}</div>
                  </div>
                  <button className="btn btn-secondary" onClick={() => handleSync(p.id)} disabled={busy}>
                    Sync Insights
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <h2>Analyst Recommendations</h2>
          <ul style={{ paddingLeft: 18 }}>
            {(report?.recommendations || []).map((rec, i) => (
              <li key={i} style={{ marginBottom: 6 }}>{rec}</li>
            ))}
          </ul>
          {report?.unavailable_metrics?.length > 0 && (
            <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>
              Currently unavailable metrics: <code>{report.unavailable_metrics.join(', ')}</code>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h2>Campaign Performance Comparison</h2>
        {(report?.campaign_comparison || []).length === 0 ? (
          <p className="muted">No campaign analytics snapshots recorded yet.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--border)' }}>
                <th>Campaign</th>
                <th>Snapshots</th>
                <th>Reach</th>
                <th>Impressions</th>
                <th>Reactions</th>
                <th>Comments</th>
                <th>Shares</th>
                <th>Eng. Rate</th>
              </tr>
            </thead>
            <tbody>
              {report.campaign_comparison.map((row, idx) => (
                <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                  <td><strong>{row.campaign_name}</strong></td>
                  <td>{row.records_count}</td>
                  <td>{fmtMetric(row.reach)}</td>
                  <td>{fmtMetric(row.impressions)}</td>
                  <td>{fmtMetric(row.reactions)}</td>
                  <td>{fmtMetric(row.comments)}</td>
                  <td>{fmtMetric(row.shares)}</td>
                  <td>{fmtMetric(row.engagement_rate, '%')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
