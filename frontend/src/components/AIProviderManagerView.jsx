import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function AIProviderManagerView({ onUpdated }) {
  const [providers, setProviders] = useState([]);
  const [budget, setBudget] = useState(null);
  const [keyInputs, setKeyInputs] = useState({ openai: '', claude: '' });
  const [testPrompt, setTestPrompt] = useState('Write one short Taglish promo line for a local printing shop.');
  const [testProvider, setTestProvider] = useState('ollama');
  const [testResult, setTestResult] = useState(null);
  const [testing, setTesting] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadAll = async () => {
    try {
      const [provRes, budRes] = await Promise.all([api.getProviders(), api.getBudget(30)]);
      setProviders(provRes.providers || []);
      setBudget(budRes);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSaveKey = async (providerKey) => {
    const val = (keyInputs[providerKey] || '').trim();
    if (!val) return;
    setError('');
    setMessage('');
    try {
      const res = await api.saveProviderKey(providerKey, val);
      setKeyInputs((prev) => ({ ...prev, [providerKey]: '' }));
      setMessage(`Stored ${providerKey} API key securely (${res.storage_backend}, hint: ${res.credential_hint}).`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeleteKey = async (providerKey) => {
    if (!window.confirm(`Remove stored API key for ${providerKey} and disable it?`)) return;
    setError('');
    setMessage('');
    try {
      await api.deleteProviderKey(providerKey);
      setMessage(`Removed ${providerKey} API key and disabled provider.`);
      await loadAll();
      if (onUpdated) onUpdated();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleToggleProvider = async (prov) => {
    setError('');
    setMessage('');
    try {
      await api.updateProvider(prov.provider_key, { enabled: !prov.enabled });
      setMessage(`${prov.display_name} is now ${!prov.enabled ? 'enabled' : 'disabled'}.`);
      await loadAll();
      if (onUpdated) onUpdated();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleModelChange = async (providerKey, modelId) => {
    setError('');
    try {
      await api.updateProvider(providerKey, { default_model: modelId });
      setMessage(`Updated default model for ${providerKey} to ${modelId}.`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCheckHealth = async (providerKey) => {
    setError('');
    setMessage('');
    try {
      const res = await api.checkProvider(providerKey);
      setMessage(`${providerKey}: ${res.status} — ${res.detail}`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSwitchAll = async (providerKey) => {
    setError('');
    setMessage('');
    const isPaid = providerKey === 'openai' || providerKey === 'claude';
    if (isPaid && !window.confirm(`Switch all 8 AI employees to paid provider ${providerKey}?`)) {
      return;
    }
    try {
      const res = await api.switchProvider({
        target_provider: providerKey,
        confirm_paid_switch: isPaid,
      });
      setMessage(`Switched ${res.updated_agents.length} employees to ${res.provider_key} (${res.model_id}).`);
      if (onUpdated) onUpdated();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSaveBudget = async (e) => {
    e.preventDefault();
    if (!budget) return;
    setError('');
    setMessage('');
    const confirmInc = window.confirm('Save updated API budget settings? (Required if increasing monthly ceiling.)');
    if (!confirmInc) return;
    try {
      const updated = await api.updateBudget({
        monthly_limit_php: Number(budget.monthly_limit_php),
        daily_limit_php: Number(budget.daily_limit_php),
        openai_allocation_php: Number(budget.allocations_php.openai),
        claude_allocation_php: Number(budget.allocations_php.claude),
        usd_to_php_rate: Number(budget.usd_to_php_rate),
        claude_budget_approved: Boolean(budget.claude_budget_approved),
        confirm_increase: true,
      });
      setBudget(updated);
      setMessage('Budget guard settings saved.');
      if (onUpdated) onUpdated();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleTestGenerate = async (e) => {
    e.preventDefault();
    setTesting(true);
    setError('');
    setTestResult(null);
    try {
      const res = await api.testGenerate({
        prompt: testPrompt,
        provider: testProvider,
        agent_slug: 'copywriter',
        allow_local_fallback: true,
      });
      setTestResult(res);
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="card">
        <h2>AI Provider Manager & PHP Budget Guard</h2>
        <p className="muted" style={{ margin: 0 }}>
          Centralized router for OpenAI API, Anthropic Claude API (disabled until approved), and local CPU-first Ollama. API keys stay encrypted locally and are never sent back to the browser.
        </p>
        {message && <div className="notice" style={{ marginTop: 12 }}>{message}</div>}
        {error && <div className="error-banner" style={{ marginTop: 12 }}>{error}</div>}
      </div>

      <div className="grid-4">
        {providers.map((p) => (
          <div className="card" key={p.provider_key} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>{p.display_name}</strong>
              <span className={`pill ${p.enabled ? 'ok' : ''}`}>{p.enabled ? 'Enabled' : 'Disabled'}</span>
            </div>
            <div className="muted">
              Health: <strong>{p.health_status}</strong> · Type: {p.provider_type}
            </div>

            <label className="field">
              Active Model
              <select
                value={p.default_model}
                onChange={(e) => handleModelChange(p.provider_key, e.target.value)}
              >
                {(p.available_models || [p.default_model]).map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </label>

            {p.provider_key !== 'ollama' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div className="muted">
                  API Key: {p.has_credentials ? `Configured (${p.credential_hint})` : 'Not configured'}
                </div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input
                    type="password"
                    placeholder={`Paste ${p.display_name} key`}
                    value={keyInputs[p.provider_key] || ''}
                    onChange={(e) => setKeyInputs({ ...keyInputs, [p.provider_key]: e.target.value })}
                    style={{ flex: 1, padding: '6px 8px', borderRadius: 6, border: '1px solid var(--border)', background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
                  />
                  <button className="btn" onClick={() => handleSaveKey(p.provider_key)}>Save</button>
                </div>
                {p.has_credentials && (
                  <button className="btn btn-secondary" onClick={() => handleDeleteKey(p.provider_key)}>
                    Remove Key
                  </button>
                )}
              </div>
            )}

            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 'auto' }}>
              <button className="btn btn-secondary" onClick={() => handleCheckHealth(p.provider_key)}>
                Check Health
              </button>
              <button className="btn btn-secondary" onClick={() => handleToggleProvider(p)}>
                {p.enabled ? 'Disable' : 'Enable'}
              </button>
              {p.enabled && (
                <button className="btn" onClick={() => handleSwitchAll(p.provider_key)}>
                  Use for Team
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {budget && (
        <form className="card" onSubmit={handleSaveBudget}>
          <h3>Monthly API Budget Guard (Warn {budget.warn_threshold_pct}% · Stop {budget.stop_threshold_pct}% · Reserve {budget.reserve_pct}%)</h3>
          <div className="muted" style={{ marginBottom: 12 }}>
            Spent this month: <strong>PHP {budget.monthly_spent_php}</strong> / PHP {budget.monthly_limit_php} ({budget.used_percent}%) · Hard stop ceiling: PHP {budget.stop_ceiling_php}
          </div>
          <div className="form-grid">
            <label className="field">
              Monthly Limit (PHP)
              <input
                type="number"
                min={0}
                step={50}
                value={budget.monthly_limit_php}
                onChange={(e) => setBudget({ ...budget, monthly_limit_php: e.target.value })}
              />
            </label>
            <label className="field">
              Daily Limit (PHP)
              <input
                type="number"
                min={0}
                step={5}
                value={budget.daily_limit_php}
                onChange={(e) => setBudget({ ...budget, daily_limit_php: e.target.value })}
              />
            </label>
            <label className="field">
              OpenAI Allocation (PHP)
              <input
                type="number"
                min={0}
                step={50}
                value={budget.allocations_php.openai}
                onChange={(e) =>
                  setBudget({
                    ...budget,
                    allocations_php: { ...budget.allocations_php, openai: e.target.value },
                  })
                }
              />
            </label>
            <label className="field">
              Claude Allocation (PHP)
              <input
                type="number"
                min={0}
                step={50}
                value={budget.allocations_php.claude}
                onChange={(e) =>
                  setBudget({
                    ...budget,
                    allocations_php: { ...budget.allocations_php, claude: e.target.value },
                  })
                }
              />
            </label>
            <label className="field">
              USD to PHP Rate
              <input
                type="number"
                min={1}
                step={0.5}
                value={budget.usd_to_php_rate}
                onChange={(e) => setBudget({ ...budget, usd_to_php_rate: e.target.value })}
              />
            </label>
            <label className="field">
              Claude Budget Approved
              <select
                value={budget.claude_budget_approved ? 'true' : 'false'}
                onChange={(e) => setBudget({ ...budget, claude_budget_approved: e.target.value === 'true' })}
              >
                <option value="false">No (Disabled by default)</option>
                <option value="true">Yes (Allow Claude API)</option>
              </select>
            </label>
          </div>
          <div style={{ marginTop: 14 }}>
            <button className="btn" type="submit">Save Budget Guard</button>
          </div>
        </form>
      )}

      <form className="card" onSubmit={handleTestGenerate}>
        <h3>Live Central AI Router Test</h3>
        <div className="form-grid" style={{ marginBottom: 10 }}>
          <label className="field">
            Target Provider
            <select value={testProvider} onChange={(e) => setTestProvider(e.target.value)}>
              <option value="ollama">Ollama Local AI (PHP 0)</option>
              <option value="openai">OpenAI API</option>
              <option value="claude">Anthropic Claude API</option>
            </select>
          </label>
          <label className="field" style={{ gridColumn: 'span 2' }}>
            Prompt
            <input value={testPrompt} onChange={(e) => setTestPrompt(e.target.value)} />
          </label>
        </div>
        <button className="btn" type="submit" disabled={testing}>
          {testing ? 'Generating...' : 'Run Through AI Router'}
        </button>

        {testResult && (
          <div className="notice" style={{ marginTop: 12 }}>
            <div>
              <strong>Provider:</strong> {testResult.provider_key} ({testResult.model_id}) ·{' '}
              <strong>Tokens:</strong> {testResult.input_tokens} in / {testResult.output_tokens} out ·{' '}
              <strong>Est. Cost:</strong> PHP {testResult.estimated_cost_php}
              {testResult.used_local_fallback && ' · [Local Ollama Fallback Used]'}
            </div>
            <div style={{ marginTop: 8, whiteSpace: 'pre-wrap' }}>{testResult.text}</div>
          </div>
        )}
      </form>
    </div>
  );
}
