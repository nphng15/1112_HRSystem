// Typed fetch wrapper cho FastAPI backend.
// Dev: /api/* rewrite sang http://localhost:8000/api/* (next.config.js).
import type {
  Job, Candidate, ResumeListItem, ScreeningResult, Transcript,
  Evaluation, FusionResult, InterviewSession, Explainability,
  Health, AnswerResult, RankerConfig,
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
    throw Object.assign(new Error(msg), { status: res.status });
  }
  return res.json();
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
export const listCandidates = (jobId?: string) =>
  req<Candidate[]>(`/candidates${jobId ? `?job_id=${encodeURIComponent(jobId)}` : ""}`);
export const listResumes = (jobId?: string) =>
  req<ResumeListItem[]>(`/resumes${jobId ? `?job_id=${jobId}` : ""}`);

// ---- Database Admin ----
export const clearDatabase = () =>
  req<{ ok: boolean; deleted: Record<string, number> }>(`/db/clear`, {
    method: "POST",
  });

export async function uploadResume(
  file: File, meta: { full_name?: string; email?: string; job_id?: string }
): Promise<{ candidate_id: string; resume_id: string }> {
  const fd = new FormData();
  fd.append("file", file);
  if (meta.full_name) fd.append("full_name", meta.full_name);
  if (meta.email) fd.append("email", meta.email);
  if (meta.job_id) fd.append("job_id", meta.job_id);
  const res = await fetch(`${BASE}/resumes`, { method: "POST", body: fd });
  if (!res.ok) throw new Error((await res.json()).detail || `upload ${res.status}`);
  return res.json();
}

// ---- Screening ----
export const getScreeningRun = (runId: string) =>
  req<{
    run_id: string;
    status: "queued" | "running" | "done" | "error";
    note?: string;
    count?: number;
    ranker?: string;
    results?: ScreeningResult[];
  }>(`/screening/run/${runId}`);

export async function runScreening(
  jobId: string,
  topK = 10,
  useBaselines = true,
  ranker?: string
): Promise<{ count: number; ranker?: string; results: ScreeningResult[] }> {
  const payload: Record<string, any> = { top_k: topK, use_baselines: useBaselines };
  if (ranker) payload.ranker = ranker;

  const init = await req<any>(`/screening/top-k/${jobId}`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

  if (Array.isArray(init.results)) {
    return init;
  }
  const runId: string | undefined = init.run_id;
  if (!runId) {
    return { count: 0, results: [] };
  }

  // Poll background screening worker until done/error
  for (let i = 0; i < 240; i++) {
    await new Promise((r) => setTimeout(r, 500));
    const st = await getScreeningRun(runId);
    if (st.status === "done") {
      return {
        count: st.count ?? st.results?.length ?? 0,
        ranker: st.ranker,
        results: st.results || [],
      };
    }
    if (st.status === "error") {
      throw new Error(st.note || "Screening failed");
    }
  }
  throw new Error("Screening timeout");
}

export const getScreening = (jobId: string, topK?: number) =>
  req<{ results: ScreeningResult[] }>(
    `/screening/${jobId}${topK ? `?top_k=${topK}` : ""}`);

// ---- Ranker Config (Hotswap Matching Model) ----
export const getRankerConfig = () => req<RankerConfig>(`/ranker/config`);

export const setRankerConfig = (body: {
  ranker: string;
  neural_ce_path?: string;
  fsegnn_model_path?: string;
}) =>
  req<RankerConfig>(`/ranker/config`, {
    method: "POST",
    body: JSON.stringify(body),
  });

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

export const getQuestionSpeechUrl = (sessionId: string, question: number) =>
  `${BASE}/interview/${encodeURIComponent(sessionId)}/question/${question}/speech`;

export const getAudioUrl = (audioId: string) =>
  `${BASE}/interview/audio/${encodeURIComponent(audioId)}`;

function _audioExt(blob: Blob): string {
  return blob.type.includes("ogg")
    ? "ogg"
    : blob.type.includes("mp4")
    ? "mp4"
    : blob.type.includes("wav")
    ? "wav"
    : "webm";
}

export async function transcribeAudio(
  sessionId: string,
  blob: Blob,
  language?: string
): Promise<{ text: string }> {
  const fd = new FormData();
  fd.append("file", blob, `voice.${_audioExt(blob)}`);
  if (language && language !== "auto") fd.append("language", language);
  const res = await fetch(`${BASE}/interview/${sessionId}/transcribe`, {
    method: "POST",
    body: fd,
  });
  if (res.status === 501) throw new Error("STT offline");
  if (!res.ok) throw new Error((await res.json()).detail || `transcribe ${res.status}`);
  return res.json();
}

export async function submitAudio(
  sessionId: string,
  blob: Blob,
  durationMs?: number,
  language?: string,
  text?: string
): Promise<{
  text: string;
  audio_id?: string | null;
  transcript_id?: string | null;
  answer_result: AnswerResult | null;
  note?: string;
}> {
  const fd = new FormData();
  fd.append("file", blob, `answer.${_audioExt(blob)}`);
  if (text && text.trim()) fd.append("text", text.trim());
  if (durationMs != null) fd.append("duration_ms", String(Math.round(durationMs)));
  if (language && language !== "auto") fd.append("language", language);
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

// ---- R1 Bulk upload (batched để tránh giới hạn body / timeout của Next.js proxy) ----
export async function bulkUploadResumes(
  files: File[],
  jobId?: string,
  onProgress?: (done: number, total: number) => void,
  batchSize = 15
) {
  let uploaded = 0;
  let failed = 0;
  const results: any[] = [];

  for (let i = 0; i < files.length; i += batchSize) {
    const chunk = files.slice(i, i + batchSize);
    const fd = new FormData();
    chunk.forEach((f) => fd.append("files", f));
    if (jobId) fd.append("job_id", jobId);

    const res = await fetch(`${BASE}/resumes/bulk`, { method: "POST", body: fd });
    if (!res.ok) {
      let detail = `bulk ${res.status}`;
      try {
        const j = await res.json();
        detail = j.detail || detail;
      } catch {
        const txt = await res.text().catch(() => "");
        if (txt) detail = `${res.status}: ${txt.slice(0, 120)}`;
      }
      throw new Error(detail);
    }
    const data = (await res.json()) as {
      uploaded: number;
      failed: number;
      results: any[];
    };
    uploaded += data.uploaded || 0;
    failed += data.failed || 0;
    if (Array.isArray(data.results)) results.push(...data.results);
    onProgress?.(Math.min(i + chunk.length, files.length), files.length);
  }

  return { uploaded, failed, results };
}

// ---- R4 Export ----
export const getExportJson = (sessionId: string) =>
  req<any>(`/evaluations/${sessionId}/export?fmt=json`);

export const getExportMd = (sessionId: string) =>
  fetch(`${BASE}/evaluations/${sessionId}/export?fmt=md`).then((r) => r.text());

export interface VideoScore {
  transcript_id: string;
  status: "pending" | "ready" | "unavailable";
  score: number | null;
}

export const getConfidence = (session: string) =>
  req<VideoScore[]>(`/interview/${session}/confidence`);

export const submitVideo = (session: string, clip: Blob, language: string, question: number) =>
  req<{text: string; answer_result: AnswerResult | null}>(
    `/interview/${session}/video?question=${question}${language === "auto" ? "" : "&language=" + language}`,
    {method: "POST", headers: {"Content-Type": "video/webm"}, body: clip}
  );
