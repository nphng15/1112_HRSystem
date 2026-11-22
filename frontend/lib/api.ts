// Typed fetch wrapper cho FastAPI backend.
// Dev: /api/* rewrite sang http://localhost:8000/api/* (next.config.js).
import type {
  Job, Candidate, ResumeListItem, ScreeningResult, Transcript,
  Evaluation, FusionResult, InterviewSession, Explainability,
  Health, AnswerResult,
} from "./types";

const BASE = "/api/v1";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = `${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}

async function responseError(res: Response, fallback: string): Promise<Error> {
  const body = await res.text();
  try {
    const parsed = JSON.parse(body);
    return new Error(parsed.detail || fallback);
  } catch {
    return new Error(body || fallback);
  }
}

// ---- Health ----
export const getHealth = () => fetch("/health", { cache: "no-store" })
  .then((r) => r.json() as Promise<Health>);

// ---- Jobs ----
export const listJobs = (status?: string) =>
  req<Job[]>(`/jobs${status ? `?status=${status}` : ""}`);
export const getJob = (id: string) => req<Job>(`/jobs/${id}`);
export const createJob = (body: Partial<Job>) =>
  req<Job>(`/jobs`, { method: "POST", body: JSON.stringify(body) });

// ---- Candidates / Resumes ----
export const listCandidates = () => req<Candidate[]>(`/candidates`);
export const listResumes = (jobId?: string) =>
  req<ResumeListItem[]>(`/resumes${jobId ? `?job_id=${jobId}` : ""}`);

export async function uploadResume(
  file: File, meta: { full_name?: string; email?: string; job_id?: string }
): Promise<{ candidate_id: string; resume_id: string }> {
  const fd = new FormData();
  fd.append("file", file);
  if (meta.full_name) fd.append("full_name", meta.full_name);
  if (meta.email) fd.append("email", meta.email);
  if (meta.job_id) fd.append("job_id", meta.job_id);
  const res = await fetch(`${BASE}/resumes`, { method: "POST", body: fd });
  if (!res.ok) throw await responseError(res, `upload ${res.status}`);
  return res.json();
}

// ---- Screening ----
export type RankerName = "greedy" | "neural" | "fsegnn-pjf";

export const runScreening = (jobId: string, topK = 10, useBaselines = true, ranker?: RankerName) =>
  req<{ run_id: string; job_id: string; status: "queued" }>(
    `/screening/top-k/${jobId}`,
    { method: "POST", body: JSON.stringify({ top_k: topK, use_baselines: useBaselines, ranker }) });

export const getScreeningRun = (runId: string) =>
  req<{ run_id: string; status: "queued" | "running" | "done" | "error"; count?: number; ranker?: RankerName; results?: ScreeningResult[]; note?: string }>(
    `/screening/run/${runId}`);

export const getScreening = (jobId: string, topK?: number) =>
  req<{ results: ScreeningResult[] }>(
    `/screening/${jobId}${topK ? `?top_k=${topK}` : ""}`);

// ---- Interviews ----
export const listInterviews = (jobId?: string) =>
  req<InterviewSession[]>(`/interviews${jobId ? `?job_id=${jobId}` : ""}`);

export const startInterview = (body: {
  candidate_id: string; job_id: string; mode?: string;
  max_questions?: number; seniority?: string;      // C2
}) => req<{ session_id: string; first_question: string }>(
  `/interview/start`, { method: "POST", body: JSON.stringify(body) });

export const submitAnswer = (sessionId: string, text: string,
  meta?: { duration_ms?: number; paste_used?: boolean; word_count?: number }) =>
  req<AnswerResult>(`/interview/${sessionId}/answer`,
    { method: "POST", body: JSON.stringify({ text, ...(meta || {}) }) });

export async function submitAudio(sessionId: string, blob: Blob): Promise<{
  text: string; answer_result: AnswerResult | null; note?: string;
}> {
  const fd = new FormData();
  fd.append("file", blob, "answer.wav");
  const res = await fetch(`${BASE}/interview/${sessionId}/audio`,
    { method: "POST", body: fd });
  if (res.status === 501) throw new Error("STT offline");
  if (!res.ok) throw new Error((await res.json()).detail || `audio ${res.status}`);
  return res.json();
}

export const getTranscript = (sessionId: string) =>
  req<{ session: InterviewSession; transcript: Transcript[]; evaluations: Evaluation[] }>(
    `/interview/${sessionId}/transcript`);

// ---- Fusion + Explainability + Override ----
export const runFusion = (sessionId: string, alpha?: number, beta?: number) =>
  req<{ fusion: FusionResult; explain: Explainability }>(
    `/fusion/${sessionId}`,
    { method: "POST", body: JSON.stringify({ alpha, beta }) });

export const getFusion = (sessionId: string) =>
  req<{ fusion: FusionResult; explain: Explainability }>(`/fusion/${sessionId}`);

export const overrideScore = (sessionId: string, score: number, reason: string, actor: string) =>
  req<FusionResult>(`/fusion/${sessionId}/override`,
    { method: "POST", body: JSON.stringify({ score, reason, actor }) });

// ---- Evaluations (dashboard aggregate) ----
export const getEvaluation = (sessionId: string) =>
  req<{
    session: InterviewSession; transcript: Transcript[];
    evaluations: Evaluation[]; fusion: FusionResult | null;
    audit: Array<{ action: string; actor: string; payload: any; created_at: string }>;
  }>(`/evaluations/${sessionId}`);

// ---- LLM Config ----
export const getLLMConfig = () =>
  req<{
    provider: string; backend: string; model: string;
    base_url: string; available: boolean; providers: string[];
  }>(`/llm/config`);

export const listLLMModels = () =>
  req<{ provider: string; models: string[] }>(`/llm/models`);

export const setLLMConfig = (body: {
  provider: string; model?: string; base_url?: string; api_key?: string;
}) => req<ReturnType<typeof getLLMConfig>>(`/llm/config`,
  { method: "POST", body: JSON.stringify(body) });

// ---- Test Mode ----
export const listTestModules = () =>
  req<{ modules: string[] }>(`/test/modules`);

export const runTest = (module: string, input: string, params: Record<string, any> = {}) =>
  req<{ module: string; ok: boolean; output: any; note?: string }>(
    `/test/${module}`, { method: "POST", body: JSON.stringify({ input, params }) });

// ---- B6 Status ----
export const getStatus = () =>
  req<{
    ok: boolean; version: string;
    services: Array<{ name: string; ok: boolean; ms: number; backend?: string; provider?: string; model?: string }>;
    counts: Record<string, number>;
    sessions_ram: number;
  }>(`/status`);

// ---- R1 Bulk upload ----
export async function bulkUploadResumes(files: File[], jobId?: string) {
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f));
  if (jobId) fd.append("job_id", jobId);
  const res = await fetch(`${BASE}/resumes/bulk`, { method: "POST", body: fd });
  if (!res.ok) throw await responseError(res, `bulk ${res.status}`);
  return res.json() as Promise<{ uploaded: number; failed: number; results: any[] }>;
}

// ---- R4 Export ----
export const getExportJson = (sessionId: string) =>
  req<any>(`/evaluations/${sessionId}/export?fmt=json`);

export const getExportMd = (sessionId: string) =>
  fetch(`${BASE}/evaluations/${sessionId}/export?fmt=md`).then((r) => r.text());
