const API_BASE = '/api/v1';

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = typeof body.detail === 'string' ? body.detail : body.detail?.message;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return response.json();
}

export const api = {
  getHealth: () => request('/health'),
  getDashboardSummary: (checkOllama = false) =>
    request(`/dashboard/summary?check_ollama=${checkOllama}`),
  getHardware: (checkOllama = true) =>
    request(`/system/hardware?check_ollama=${checkOllama}`),
  getResourceLimits: () => request('/system/resource-limits'),
  updateResourceLimits: (limits) =>
    request('/system/resource-limits', { method: 'PUT', body: JSON.stringify(limits) }),
  getOfficeState: () => request('/office/state'),
  updateAgentStatus: (slug, status, current_activity) =>
    request(`/office/agents/${slug}/status`, {
      method: 'POST',
      body: JSON.stringify({ status, current_activity }),
    }),
  listBackups: () => request('/system/database/backups'),
  createBackup: (label = 'manual') =>
    request('/system/database/backup', { method: 'POST', body: JSON.stringify({ label }) }),
  restoreBackup: (filename) =>
    request('/system/database/restore', { method: 'POST', body: JSON.stringify({ filename }) }),
  // Phase 2
  getProviders: () => request('/providers'),
  updateProvider: (providerKey, payload) =>
    request(`/providers/${providerKey}`, { method: 'PUT', body: JSON.stringify(payload) }),
  saveProviderKey: (providerKey, apiKey) =>
    request(`/providers/${providerKey}/credentials`, {
      method: 'POST',
      body: JSON.stringify({ api_key: apiKey }),
    }),
  deleteProviderKey: (providerKey) =>
    request(`/providers/${providerKey}/credentials`, { method: 'DELETE' }),
  checkProvider: (providerKey) => request(`/providers/${providerKey}/check`, { method: 'POST' }),
  switchProvider: (payload) =>
    request('/providers/switch', { method: 'POST', body: JSON.stringify(payload) }),
  getBudget: (periodDays = 30) => request(`/budget?period_days=${periodDays}`),
  updateBudget: (payload) =>
    request('/budget', { method: 'PUT', body: JSON.stringify(payload) }),
  testGenerate: (payload) =>
    request('/ai/test-generate', { method: 'POST', body: JSON.stringify(payload) }),
  // Phase 3
  getCampaigns: () => request('/campaigns'),
  getCampaignDetail: (id) => request(`/campaigns/${id}`),
  planSevenDayCampaign: (payload) =>
    request('/campaigns/plan-7day', { method: 'POST', body: JSON.stringify(payload) }),
  runCampaign: (id, payload = {}) =>
    request(`/campaigns/${id}/run`, { method: 'POST', body: JSON.stringify(payload) }),
  recoverTasks: () => request('/tasks/recover', { method: 'POST' }),
  cancelTask: (id) => request(`/tasks/${id}/cancel`, { method: 'POST' }),
  retryTask: (id) => request(`/tasks/${id}/retry`, { method: 'POST' }),
  getCaptions: () => request('/captions'),
  generateCaption: (payload) =>
    request('/captions/generate', { method: 'POST', body: JSON.stringify(payload) }),
  // Phase 4
  getBusinesses: () => request('/brands'),
  createBusiness: (payload) =>
    request('/brands', { method: 'POST', body: JSON.stringify(payload) }),
  updateBusiness: (id, payload) =>
    request(`/brands/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  renderPoster: (payload) =>
    request('/graphics/render', { method: 'POST', body: JSON.stringify(payload) }),
  getMediaAssets: () => request('/media'),
  // Phase 5
  getContentItems: () => request('/content'),
  createContentDraft: (payload) =>
    request('/content', { method: 'POST', body: JSON.stringify(payload) }),
  updateContentDraft: (id, payload) =>
    request(`/content/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  duplicateContentDraft: (id) =>
    request(`/content/${id}/duplicate`, { method: 'POST' }),
  requestContentRevision: (id, notes) =>
    request(`/content/${id}/request-revision`, { method: 'POST', body: JSON.stringify({ notes }) }),
  submitContentApproval: (id) =>
    request(`/content/${id}/submit-approval`, { method: 'POST' }),
  approveContent: (id) =>
    request(`/content/${id}/approve`, { method: 'POST' }),
  getCalendar: () => request('/calendar'),
  schedulePost: (payload) =>
    request('/calendar/schedule', { method: 'POST', body: JSON.stringify(payload) }),
  approveScheduledPost: (id) =>
    request(`/calendar/${id}/approve`, { method: 'POST' }),
  cancelScheduledPost: (id) =>
    request(`/calendar/${id}/cancel`, { method: 'POST' }),
  sweepExpiredPosts: () =>
    request('/calendar/sweep-expired', { method: 'POST' }),
  // Phase 6: CutFlow AI Studio Bridge + FFmpeg Video & Subtitles
  getCutFlowStatus: () => request('/video/cutflow/status'),
  getVideoProjects: () => request('/video/projects'),
  getVideoProject: (id) => request(`/video/projects/${id}`),
  createVideoProject: (payload) =>
    request('/video/projects', { method: 'POST', body: JSON.stringify(payload) }),
  updateVideoProject: (id, payload) =>
    request(`/video/projects/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  generateSubtitles: (id, payload) =>
    request(`/video/projects/${id}/subtitles`, { method: 'POST', body: JSON.stringify(payload) }),
  renderVideoProject: (id, payload) =>
    request(`/video/projects/${id}/render`, { method: 'POST', body: JSON.stringify(payload) }),
  // Phase 7: Official Facebook Graph API Authorization & Publishing
  getFacebookAccounts: () => request('/facebook/accounts'),
  connectFacebookAccount: (payload) =>
    request('/facebook/accounts/connect', { method: 'POST', body: JSON.stringify(payload) }),
  verifyFacebookAccount: (id) =>
    request(`/facebook/accounts/${id}/verify`, { method: 'POST' }),
  disconnectFacebookAccount: (id) =>
    request(`/facebook/accounts/${id}`, { method: 'DELETE' }),
  publishFacebookPost: (payload) =>
    request('/facebook/publish', { method: 'POST', body: JSON.stringify(payload) }),
  getFacebookPublications: () => request('/facebook/publications'),
  verifyFacebookPublication: (id) =>
    request(`/facebook/publications/${id}/verify`, { method: 'POST' }),
  createFacebookManualExport: (payload) =>
    request('/facebook/manual-export', { method: 'POST', body: JSON.stringify(payload) }),
  // Phase 8: Automation Center & Real-Data Marketing Analytics
  getAutomationSchedules: () => request('/automation/schedules'),
  createAutomationSchedule: (payload) =>
    request('/automation/schedules', { method: 'POST', body: JSON.stringify(payload) }),
  updateAutomationSchedule: (id, payload) =>
    request(`/automation/schedules/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteAutomationSchedule: (id) =>
    request(`/automation/schedules/${id}`, { method: 'DELETE' }),
  runAutomationNow: (id) =>
    request(`/automation/schedules/${id}/run-now`, { method: 'POST' }),
  tickAutomation: () => request('/automation/tick', { method: 'POST' }),
  getAnalyticsReport: (periodType = 'weekly', exportDisk = false) =>
    request(`/analytics/report?period_type=${periodType}&export=${exportDisk}`),
  syncFacebookInsights: (publicationId) =>
    request(`/analytics/sync/facebook/${publicationId}`, { method: 'POST' }),
  recordVerifiedMetrics: (payload) =>
    request('/analytics/records', { method: 'POST', body: JSON.stringify(payload) }),
  // Phase 9: Resource Guard & Emergency Stop
  getResourceGuardStatus: () => request('/system/resources/status'),
  togglePauseNonessential: (paused) =>
    request('/system/resources/pause-nonessential', { method: 'POST', body: JSON.stringify({ paused }) }),
  emergencyStopTasks: () => request('/system/resources/emergency-stop', { method: 'POST' }),
  resumeResourceOperations: () => request('/system/resources/resume', { method: 'POST' }),
};
