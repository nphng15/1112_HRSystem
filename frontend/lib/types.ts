// Pydantic → TS types cho HR System API (mirror backend/app/main.py schemas)

export interface Job {
  job_id: string;
  title: string;
  description: string;
  required_skills?: string;
  must_have_skills?: string;   // B
  nice_to_have?: string;       // B
  company_context?: string;    // B
  alpha_weight: number;
  beta_weight: number;
  status: "open" | "closed" | "draft";
  created_at: string;
}

export interface Candidate {
  candidate_id: string;
  full_name?: string;
  email?: string;
  phone?: string;
  created_at: string;
  // Khi query theo job_id: điểm matching gần nhất
  s_cv_final?: number | null;
  rank?: number | null;
  ranker_name?: string | null;
}

export interface ResumeListItem {
  resume_id: string;
  candidate_id: string;
  job_id?: string;
  original_filename?: string;
  file_format?: string;
  raw_len: number;
  anonymized_len: number;
  cleaned_len: number;
  created_at: string;
}

export interface ScreeningResult {
  resume_id: string;
  category: string;
  doc_sim: number;
  skill_coverage: number;
  s_cv: number;
  rank: number;
  matched_skills: MatchedSkill[];
  n_matched: number;
  n_jd_skills: number;
  // khi đọc từ DB:
  s_cv_tfidf?: number | null;
  s_cv_keyword?: number | null;
  s_cv_sbert?: number;
  s_cv_greedy?: number;
  s_cv_final?: number;
  full_name?: string;
  email?: string;
  original_filename?: string;
  injection_excerpt?: string | null; // đoạn CV giống lệnh cho AI, không ảnh hưởng điểm
  ranker_name?: string;
  model_version?: string;
  ce_score?: number | null;
  stage?: string;
}

export interface MatchedSkill {
  jd_skill: string;
  cv_skill: string;
  similarity: number;
}

export interface Transcript {
  transcript_id: string;
  session_id: string;
  turn_index: number;
  speaker: "agent" | "candidate";
  content: string;
  raw_content?: string | null;
  injection_flag: boolean;
  injection_reason?: string;
  created_at: string;
  scores?: Record<string, number> | null;
  audio_id?: string | null;
  audio_mime?: string | null;
  audio_size_bytes?: number | null;
}

export interface Evaluation {
  evaluation_id: string;
  transcript_id?: string;
  session_id: string;
  relevance?: number;
  completeness?: number;
  coherence?: number;
  accuracy?: number;
  s_interview?: number;
  rationale?: string;
  created_at: string;
}

export interface FusionResult {
  fusion_id: string;
  session_id: string;
  s_cv: number;
  s_interview: number;
  alpha: number;
  beta: number;
  s_final: number;
  delta_pct: number;
  is_discrepancy_flag: boolean;
  hr_s_cv?: number | null; // điểm HR sửa; null: giữ điểm AI
  hr_s_interview?: number | null;
  hr_cv_reason?: string | null;
  hr_interview_reason?: string | null;
  hr_override_score?: number | null; // điểm tổng tính lại
  hr_override_reason?: string | null; // lý do chung của bản cũ
  hr_overridden_by?: string;
  created_at: string;
}

export interface InterviewSession {
  session_id: string;
  candidate_id: string;
  job_id: string;
  status: "pending" | "active" | "completed" | "flagged" | "aborted";
  mode: "video" | "voice" | "text";
  started_at?: string;
  ended_at?: string;
  created_at: string;
  // join fields:
  full_name?: string;
  email?: string | null;
  phone?: string | null;
  submitted_email?: string | null;
  submitted_phone?: string | null;
  review_email?: boolean;
  review_phone?: boolean;
  job_title?: string;
  s_cv?: number | null;
  s_interview?: number | null;
  alpha?: number | null;
  beta?: number | null;
  delta_pct?: number | null;
  s_final?: number | null;
  hr_s_cv?: number | null;
  hr_s_interview?: number | null;
  hr_override_score?: number | null;
  is_discrepancy_flag?: boolean;
  link_token?: string | null; // null: chưa có, đã thu hồi, hết hạn hoặc phỏng vấn xong
  link_expires_at?: string | null;
}

export interface Explainability {
  component_scores: {
    s_cv: number;
    s_interview: number;
    s_final: number;
    delta_pct: number;
    is_discrepancy_flag: boolean;
  };
  weights: { alpha: number; beta: number };
  screening_breakdown?: Record<string, number | null>;
  evidence: {
    cv_skills: MatchedSkill[];
    interview_turns: Array<{
      turn_index: number;
      answer_excerpt: string;
      injection_flag: boolean;
      injection_reason?: string;
      scores?: Record<string, number>;
      rationale?: string;
    }>;
  };
  rationale: string;
}

export interface Health {
  ok: boolean;
  embedder: string;
  ranker?: string;
  llm: string;
  stt: string;
  db: string;
}

export interface RankerInfo {
  id: "greedy" | "neural" | "fsegnn-pjf" | "confit-v2" | string;
  label: string;
  hint: string;
  available: boolean;
  model_version: string;
  model_path?: string;
  loaded?: boolean;
}

export interface RankerConfig {
  ranker: string;
  available: boolean;
  neural_ce_path: string;
  fsegnn_model_path: string;
  rankers: RankerInfo[];
}

export interface AnswerResult {
  flagged: boolean;
  flag_type: string;
  done: boolean;
  next_question?: string | null;
  s_interview: number;
}

export interface User {
  user_id: string;
  username: string;
  role: "admin" | "hr";
  active?: boolean;
}

export interface InterviewLink {
  token: string;
  expires_at: string; // UTC, "YYYY-MM-DD HH:MM:SS"
}

export interface CandidateRoom {
  contact_submitted: boolean;
  full_name: string;
  job_title: string;
  question: number; // câu đang chờ; nội dung chỉ có trong transcript khi đã mở
  opened: boolean;
  transcript: Array<{ speaker: "agent" | "candidate"; content: string }>;
}

export interface CandidateAnswer {
  text: string;
  done: boolean;
}

/** Dấu hiệu để HR tham khảo, không tính điểm. `silence_seconds` null: không nghe thấy tiếng nói. */
export interface AnswerSignal {
  transcript_id: string;
  silence_seconds: number | null;
  away: number;
  restarts: number;
}
