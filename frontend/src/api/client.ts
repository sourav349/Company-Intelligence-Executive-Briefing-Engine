import type {
  BriefAction,
  Company,
  Competitor,
  CrawlSnapshot,
  IntelligenceSignal,
  InterviewQuestion,
  MondayBrief,
  Source,
} from "../types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || JSON.stringify(data);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listCompanies: () => req<Company[]>("/api/companies"),
  createCompany: (name: string, website_url: string) =>
    req<Company>("/api/companies", { method: "POST", body: JSON.stringify({ name, website_url }) }),
  deleteCompany: (id: number) => req<{ deleted: boolean }>(`/api/companies/${id}`, { method: "DELETE" }),
  runResearch: (id: number) => req<Company>(`/api/companies/${id}/research`, { method: "POST" }),
  updateProfile: (id: number, body: Record<string, any>) =>
    req<{ company: Company; reassessment: any }>(`/api/companies/${id}/profile`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  listReassessments: (id: number) => req<any[]>(`/api/companies/${id}/reassessments`),

  startInterview: (id: number) => req<InterviewQuestion[]>(`/api/companies/${id}/interview/start`, { method: "POST" }),
  getInterview: (id: number) => req<InterviewQuestion[]>(`/api/companies/${id}/interview`),
  answerQuestion: (companyId: number, questionId: number, payload: { answer_text: string; is_skipped: boolean; generate_followup: boolean }) =>
    req<{ question: InterviewQuestion; profile: Record<string, any> }>(
      `/api/companies/${companyId}/interview/questions/${questionId}/answer`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  answerFollowup: (companyId: number, questionId: number, payload: { follow_up_answer: string; follow_up_skipped: boolean }) =>
    req<{ question: InterviewQuestion; profile: Record<string, any> }>(
      `/api/companies/${companyId}/interview/questions/${questionId}/followup`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  editQuestion: (companyId: number, questionId: number, payload: Record<string, any>) =>
    req<{ question: InterviewQuestion; profile: Record<string, any>; reassessment: any }>(
      `/api/companies/${companyId}/interview/questions/${questionId}`,
      { method: "PUT", body: JSON.stringify(payload) }
    ),

  buildSignalStack: (id: number) => req<any>(`/api/companies/${id}/signal-stack/build`, { method: "POST" }),
  listCompetitors: (id: number) => req<Competitor[]>(`/api/companies/${id}/competitors`),
  listSources: (id: number, params?: Record<string, string>) => {
    const qs = params ? "?" + new URLSearchParams(params).toString() : "";
    return req<Source[]>(`/api/companies/${id}/sources${qs}`);
  },
  addSource: (id: number, payload: Record<string, any>) =>
    req<Source>(`/api/companies/${id}/sources`, { method: "POST", body: JSON.stringify(payload) }),
  updateSourceApproval: (companyId: number, sourceId: number, approval_status: string) =>
    req<Source>(`/api/companies/${companyId}/sources/${sourceId}/approval`, {
      method: "PATCH",
      body: JSON.stringify({ approval_status }),
    }),
  deleteSource: (companyId: number, sourceId: number) =>
    req<{ deleted: boolean }>(`/api/companies/${companyId}/sources/${sourceId}`, { method: "DELETE" }),
  monitorSources: (companyId: number, sourceId?: number) =>
    req<any>(`/api/companies/${companyId}/monitor${sourceId ? `?source_id=${sourceId}` : ""}`, { method: "POST" }),
  listSnapshots: (companyId: number, sourceId?: number) =>
    req<CrawlSnapshot[]>(`/api/companies/${companyId}/snapshots${sourceId ? `?source_id=${sourceId}` : ""}`),

  listInternalDocs: (companyId: number) => req<any[]>(`/api/companies/${companyId}/internal`),
  uploadInternalDoc: async (companyId: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`/api/companies/${companyId}/internal/upload`, { method: "POST", body: fd });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },

  listSignals: (companyId: number, params?: Record<string, string>) => {
    const qs = params ? "?" + new URLSearchParams(params).toString() : "";
    return req<IntelligenceSignal[]>(`/api/companies/${companyId}/signals${qs}`);
  },
  getSignalStats: (companyId: number) => req<any>(`/api/companies/${companyId}/signals/stats`),

  listBriefs: (companyId: number) => req<MondayBrief[]>(`/api/companies/${companyId}/briefs`),
  generateBrief: (companyId: number) => req<MondayBrief>(`/api/companies/${companyId}/briefs/generate`, { method: "POST" }),
  updateActionStatus: (companyId: number, actionId: number, status: string) =>
    req<BriefAction>(`/api/companies/${companyId}/briefs/actions/${actionId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  getSettings: () => req<any>("/api/settings"),
  updateSettings: (payload: Record<string, any>) =>
    req<any>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
  testLlm: (provider?: string) =>
    req<any>(`/api/settings/test-llm${provider ? `?provider=${provider}` : ""}`, { method: "POST" }),
  runWeeklyJobNow: (companyId?: number) =>
    req<any>(`/api/jobs/weekly-brief${companyId ? `?company_id=${companyId}` : ""}`, { method: "POST" }),
  runMonthlyAuditNow: (companyId?: number) =>
    req<any>(`/api/jobs/monthly-audit${companyId ? `?company_id=${companyId}` : ""}`, { method: "POST" }),
  listJobRuns: (companyId?: number) =>
    req<any[]>(`/api/jobs/runs${companyId ? `?company_id=${companyId}` : ""}`),
  listAudits: (companyId: number) => req<any[]>(`/api/companies/${companyId}/audits`),
};
