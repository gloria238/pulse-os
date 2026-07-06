const BASE = "/api/pulse";
const DEFAULT_TENANT = "00000000-0000-0000-0000-000000000000";

async function get<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function post<T>(url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function put<T>(url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export const api = {
  // Entities
  getEntities: (tenantId = DEFAULT_TENANT, type?: string) => {
    const params = new URLSearchParams({ tenant_id: tenantId });
    if (type) params.set("type", type);
    return get<any[]>(`${BASE}/entities?${params}`);
  },
  getEntity: (id: string, tenantId = DEFAULT_TENANT) =>
    get<any>(`${BASE}/entities/${id}?tenant_id=${tenantId}`),

  // Contexts
  getContext: (entityId: string, tenantId = DEFAULT_TENANT) =>
    get<any>(`${BASE}/contexts/${entityId}?tenant_id=${tenantId}`),
  rebuildContext: (entityId: string, tenantId = DEFAULT_TENANT) =>
    post<any>(`${BASE}/contexts/${entityId}/rebuild?tenant_id=${tenantId}`),

  // Plans
  getPlans: (tenantId = DEFAULT_TENANT, entityId?: string, status?: string) => {
    const params = new URLSearchParams({ tenant_id: tenantId });
    if (entityId) params.set("entity_id", entityId);
    if (status) params.set("status", status);
    return get<any[]>(`${BASE}/plans?${params}`);
  },
  getPlan: (planId: string, tenantId = DEFAULT_TENANT) =>
    get<any>(`${BASE}/plans/${planId}?tenant_id=${tenantId}`),
  createPlan: (entityId: string, goal: string, tenantId = DEFAULT_TENANT) => {
    const params = new URLSearchParams({ entity_id: entityId, goal, tenant_id: tenantId });
    return post<any>(`${BASE}/plans?${params}`);
  },
  activatePlan: (planId: string, tenantId = DEFAULT_TENANT) =>
    put<any>(`${BASE}/plans/${planId}/activate?tenant_id=${tenantId}`),
  abandonPlan: (planId: string, tenantId = DEFAULT_TENANT) =>
    put<any>(`${BASE}/plans/${planId}/abandon?tenant_id=${tenantId}`),

  // Tasks
  updateTaskStatus: (taskId: string, status: string, resultNote?: string, tenantId = DEFAULT_TENANT) => {
    const params = new URLSearchParams({ status, tenant_id: tenantId });
    if (resultNote) params.set("result_note", resultNote);
    return put<any>(`${BASE}/tasks/${taskId}/status?${params}`);
  },

  // Analytics
  getDriftLog: (tenantId = DEFAULT_TENANT, assessorVersion?: string) => {
    const params = new URLSearchParams({ tenant_id: tenantId });
    if (assessorVersion) params.set("assessor_version", assessorVersion);
    return get<any[]>(`${BASE}/analytics/drift-log?${params}`);
  },
  getModelComparison: (decisionType: string, tenantId = DEFAULT_TENANT) =>
    get<any[]>(`${BASE}/analytics/model-comparison?decision_type=${encodeURIComponent(decisionType)}&tenant_id=${tenantId}`),
  getOutcomeSummary: (period = "7d", tenantId = DEFAULT_TENANT) =>
    get<any>(`${BASE}/analytics/outcome-summary?period=${period}&tenant_id=${tenantId}`),

  // Search
  semanticSearch: (q: string, tenantId = DEFAULT_TENANT, limit = 10) =>
    get<any>(`${BASE}/events/semantic-search?q=${encodeURIComponent(q)}&tenant_id=${tenantId}&limit=${limit}`),

  // Outcomes
  submitOutcome: (contextId: string, contextVersion: number, signal: string, tenantId = DEFAULT_TENANT) =>
    post<any>(`${BASE}/outcomes`, {
      context_id: contextId,
      context_version: contextVersion,
      decision_type: "context.review",
      outcome_signal: signal,
      signal_source: "human",
      tenant_id: tenantId,
    }),
};
