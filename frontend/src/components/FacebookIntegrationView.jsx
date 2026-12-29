import React, { useEffect, useState } from 'react';
import { api } from '../api/client.js';

export default function FacebookIntegrationView() {
  const [accounts, setAccounts] = useState([]);
  const [publications, setPublications] = useState([]);
  const [calendarPosts, setCalendarPosts] = useState([]);
  const [contentItems, setContentItems] = useState([]);
  const [mediaAssets, setMediaAssets] = useState([]);

  const [pageId, setPageId] = useState('');
  const [pageName, setPageName] = useState('');
  const [accessToken, setAccessToken] = useState('');
  const [tokenExpiresAt, setTokenExpiresAt] = useState('');
  const [verifyLive, setVerifyLive] = useState(true);

  const [selectedAccountId, setSelectedAccountId] = useState('');
  const [selectedScheduledId, setSelectedScheduledId] = useState('');
  const [selectedContentId, setSelectedContentId] = useState('');
  const [selectedMediaId, setSelectedMediaId] = useState('');
  const [postType, setPostType] = useState('text');
  const [customMessage, setCustomMessage] = useState('');
  const [userApproved, setUserApproved] = useState(false);

  const [manualBundle, setManualBundle] = useState(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    setError('');
    try {
      const [accRes, pubRes, calRes, contRes, medRes] = await Promise.all([
        api.getFacebookAccounts(),
        api.getFacebookPublications(),
        api.getCalendar(),
        api.getContentItems(),
        api.getMediaAssets(),
      ]);
      const accs = accRes.accounts || [];
      setAccounts(accs);
      if (!selectedAccountId && accs.length > 0) {
        const active = accs.find((a) => a.is_active) || accs[0];
        setSelectedAccountId(active.id);
      }
      setPublications(pubRes.publications || []);
      setCalendarPosts(calRes.posts || []);
      setContentItems(contRes.items || []);
      setMediaAssets(medRes.assets || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleConnect = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.connectFacebookAccount({
        page_id: pageId,
        page_name: pageName,
        access_token: accessToken,
        token_expires_at: tokenExpiresAt ? new Date(tokenExpiresAt).toISOString() : null,
        verify_live: verifyLive,
      });
      setAccessToken('');
      setNotice(`Connected Facebook Page "${res.account.page_name}" (${res.account.page_id}) securely.`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyAccount = async (id) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.verifyFacebookAccount(id);
      setNotice(`Verified live with Facebook Graph API: ${res.account.page_name}`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async (id) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api.disconnectFacebookAccount(id);
      setNotice('Facebook Page disconnected and token removed from secure vault.');
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.publishFacebookPost({
        social_account_id: selectedAccountId,
        post_type: postType,
        scheduled_post_id: selectedScheduledId || null,
        content_id: selectedContentId || null,
        media_asset_id: selectedMediaId || null,
        message: customMessage || null,
        user_approved: userApproved,
      });
      setNotice(`Published to Facebook! Post ID: ${res.publication.platform_post_id}`);
      setUserApproved(false);
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyPublication = async (pubId) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.verifyFacebookPublication(pubId);
      setNotice(`Verified post ${res.publication.platform_post_id}: status=${res.publication.status}`);
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleManualExport = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.createFacebookManualExport({
        scheduled_post_id: selectedScheduledId || null,
        content_id: selectedContentId || null,
        media_asset_id: selectedMediaId || null,
        message: customMessage || null,
        post_type: postType,
      });
      setManualBundle(res.bundle);
      setNotice(`Manual export bundle saved to ${res.bundle.bundle_json_relative_path}`);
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
          <h2>Connect Authorized Facebook Page</h2>
          <p className="muted">
            Uses official Facebook Graph API v21.0 Page Access Tokens stored in OS Keyring / encrypted local vault. No password login or browser scraping.
          </p>
          <form onSubmit={handleConnect} className="stack">
            <label>
              <span>Facebook Page ID</span>
              <input value={pageId} onChange={(e) => setPageId(e.target.value)} placeholder="e.g. 102938475612345" required />
            </label>
            <label>
              <span>Page Name (auto-filled when Live Verify is on)</span>
              <input value={pageName} onChange={(e) => setPageName(e.target.value)} placeholder="Optional display name" />
            </label>
            <label>
              <span>Official Page Access Token</span>
              <input
                type="password"
                value={accessToken}
                onChange={(e) => setAccessToken(e.target.value)}
                placeholder="EAAG..."
                required
              />
            </label>
            <label>
              <span>Token Expiry Date (Optional, for renewal alerts)</span>
              <input type="datetime-local" value={tokenExpiresAt} onChange={(e) => setTokenExpiresAt(e.target.value)} />
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <input type="checkbox" checked={verifyLive} onChange={(e) => setVerifyLive(e.target.checked)} />
              <span>Verify Page ID & permissions live with Facebook Graph API</span>
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? 'Connecting...' : 'Save & Connect Facebook Page'}
            </button>
          </form>
        </div>

        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h2>Connected Pages ({accounts.length})</h2>
            <button className="btn btn-secondary" onClick={loadAll} disabled={busy}>Refresh</button>
          </div>
          {accounts.length === 0 ? (
            <p className="muted">No Facebook Pages connected yet. You can still generate Manual Export Bundles below.</p>
          ) : (
            <div className="stack">
              {accounts.map((acc) => (
                <div key={acc.id} className="card" style={{ padding: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong>{acc.page_name}</strong>
                    <span className={`pill ${acc.token_health?.status === 'valid' ? 'ok' : 'warn'}`}>
                      Token: {acc.token_health?.status || 'unknown'}
                    </span>
                  </div>
                  <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                    Page ID: {acc.page_id} · Hint: {acc.token_hint || 'none'} · Active: {acc.is_active ? 'Yes' : 'No'}
                  </div>
                  {acc.token_health?.warning && (
                    <div className="muted" style={{ fontSize: 12, color: '#f59e0b', marginTop: 4 }}>
                      {acc.token_health.warning}
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                    <button className="btn btn-secondary" onClick={() => handleVerifyAccount(acc.id)} disabled={busy || !acc.is_active}>
                      Verify Live
                    </button>
                    <button className="btn btn-secondary" onClick={() => handleDisconnect(acc.id)} disabled={busy || !acc.is_active}>
                      Disconnect
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h2>Publish Approved Post or Generate Manual Export</h2>
        <form onSubmit={handlePublish} className="stack">
          <div className="grid-2">
            <label>
              <span>Target Facebook Page</span>
              <select value={selectedAccountId} onChange={(e) => setSelectedAccountId(e.target.value)}>
                <option value="">-- Select Connected Page --</option>
                {accounts.filter((a) => a.is_active).map((a) => (
                  <option key={a.id} value={a.id}>{a.page_name} ({a.page_id})</option>
                ))}
              </select>
            </label>
            <label>
              <span>Post Type</span>
              <select value={postType} onChange={(e) => setPostType(e.target.value)}>
                <option value="text">Text Post (/feed)</option>
                <option value="photo">Photo / Poster (/photos)</option>
                <option value="video">Video (/videos)</option>
                <option value="reel">Vertical Facebook Reel (/video_reels)</option>
              </select>
            </label>
          </div>

          <div className="grid-2">
            <label>
              <span>Link Approved Scheduled Post (Optional)</span>
              <select value={selectedScheduledId} onChange={(e) => setSelectedScheduledId(e.target.value)}>
                <option value="">-- None (Direct Publish) --</option>
                {calendarPosts.map((p) => (
                  <option key={p.id} value={p.id}>
                    [{p.approval_status}/{p.publish_status}] {p.scheduled_for}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span>Select Content Draft (Optional)</span>
              <select value={selectedContentId} onChange={(e) => setSelectedContentId(e.target.value)}>
                <option value="">-- None --</option>
                {contentItems.map((c) => (
                  <option key={c.id} value={c.id}>
                    [{c.language}] {c.headline || c.caption?.slice(0, 48)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label>
            <span>Attach Media Asset / Poster / Rendered Reel (Required for Photo, Video, Reel)</span>
            <select value={selectedMediaId} onChange={(e) => setSelectedMediaId(e.target.value)}>
              <option value="">-- No Media --</option>
              {mediaAssets.map((m) => (
                <option key={m.id} value={m.id}>
                  [{m.media_type}] {m.filename} ({m.width}x{m.height})
                </option>
              ))}
            </select>
          </label>

          <label>
            <span>Caption / Message Override (Optional if Content Draft selected)</span>
            <textarea
              rows={3}
              value={customMessage}
              onChange={(e) => setCustomMessage(e.target.value)}
              placeholder="Write or override your Facebook caption..."
            />
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <input type="checkbox" checked={userApproved} onChange={(e) => setUserApproved(e.target.checked)} />
            <span>I explicitly approve publishing this post to the selected Facebook Page.</span>
          </label>

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button type="submit" className="btn btn-primary" disabled={busy || !selectedAccountId}>
              {busy ? 'Publishing...' : 'Publish via Facebook Graph API'}
            </button>
            <button type="button" className="btn btn-secondary" onClick={handleManualExport} disabled={busy}>
              Generate Manual Export Bundle (Offline Fallback)
            </button>
          </div>
        </form>

        {manualBundle && (
          <div className="card" style={{ marginTop: 12, padding: 12 }}>
            <strong>Manual Export Ready:</strong> <code>{manualBundle.caption_txt_relative_path}</code>
            <pre style={{ whiteSpace: 'pre-wrap', marginTop: 8 }}>{manualBundle.caption_to_copy}</pre>
          </div>
        )}
      </div>

      <div className="card">
        <h2>Publication History & Live Verification ({publications.length})</h2>
        {publications.length === 0 ? (
          <p className="muted">No publication attempts recorded yet.</p>
        ) : (
          <div className="stack">
            {publications.map((pub) => (
              <div key={pub.id} className="card" style={{ padding: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <strong>{pub.platform_post_id || '(No Platform Post ID)'}</strong>
                  <span className={`pill ${pub.status === 'published' ? 'ok' : 'warn'}`}>{pub.status}</span>
                </div>
                {pub.permalink_url && (
                  <div style={{ fontSize: 12, marginTop: 4 }}>
                    <a href={pub.permalink_url} target="_blank" rel="noreferrer">{pub.permalink_url}</a>
                  </div>
                )}
                {pub.error_message && (
                  <div style={{ fontSize: 12, color: '#ef4444', marginTop: 4 }}>{pub.error_message}</div>
                )}
                {pub.platform_post_id && (
                  <div style={{ marginTop: 8 }}>
                    <button className="btn btn-secondary" onClick={() => handleVerifyPublication(pub.id)} disabled={busy}>
                      Verify Live Status
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
