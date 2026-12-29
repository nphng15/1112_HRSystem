"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  listInterviews,
  listJobs,
  listCandidates,
  startInterview,
  renewLink,
  revokeLink,
} from "@/lib/api";
import type { InterviewSession, Job, Candidate } from "@/lib/types";

export default function InterviewsPage() {
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [cands, setCands] = useState<Candidate[]>([]);
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(() =>
    Promise.all([listInterviews(), listJobs(), listCandidates()])
      .then(([s, j, c]) => {
        setSessions(s);
        setJobs(j);
        setCands(c);
      })
      .catch((e) => setMsg(e.message))
      .finally(() => setLoading(false)), []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="p-8 w-full space-y-7">
      {/* Header */}
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-edge">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
            Interview Management
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Các phiên phỏng vấn tương tác thông minh qua bộ ba Tác tử: Interviewer, Inspector & Evaluator
          </p>
        </div>
        <button onClick={() => setOpen(true)} className="btn-primary">
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Khởi tạo Phiên Phỏng vấn
        </button>
      </header>

      {msg && (
        <div className="rounded-md border border-danger/40 bg-danger/10 px-4 py-3 text-xs text-danger-light flex items-center justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg("")} className="text-slate-400 hover:text-white">
            ✕
          </button>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-20 text-slate-500 text-xs gap-2">
          <svg className="w-4 h-4 animate-spin text-accent-light" viewBox="0 0 24 24" fill="none">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
          </svg>
          Đang tải danh sách phiên phỏng vấn…
        </div>
      ) : sessions.length === 0 ? (
        <div className="rounded-lg border border-dashed border-edge p-12 text-center text-xs text-slate-500 space-y-2">
          <p>Chưa có phiên phỏng vấn nào được tạo.</p>
          <button onClick={() => setOpen(true)} className="btn-ghost text-xs">
            Bấm vào đây để bắt đầu phiên đầu tiên
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {sessions.map((s) => (
            <div
              key={s.session_id}
              className="rounded-lg border border-edge bg-panel p-5 hover:border-edgeStrong transition-all duration-150 flex flex-col justify-between space-y-4 shadow-sm"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-full bg-ink border border-edge flex items-center justify-center text-xs font-bold font-mono text-slate-200">
                      {(s.full_name || s.candidate_id || "C")[0].toUpperCase()}
                    </div>
                    <div>
                      <h3 className="text-xs font-semibold text-white truncate max-w-[170px]">
                        {s.full_name || `Ứng viên #${s.candidate_id.slice(0, 8)}`}
                      </h3>
                      <div className="text-[11px] text-slate-400 truncate max-w-[170px]">
                        {s.job_title || "Vị trí chưa gán"}
                      </div>
                    </div>
                  </div>
                  <StatusBadge status={s.status} />
                </div>

                <div className="mt-4 pt-3 border-t border-edge/60 grid grid-cols-2 gap-2 text-[11px] font-mono">
                  <div className="text-slate-400">
                    Chế độ:{" "}
                    <span className="text-slate-200 capitalize font-sans">{s.mode}</span>
                  </div>
                  <div className="text-right text-slate-400">
                    S_Final:{" "}
                    <b className="text-teal-light">
                      {s.s_final != null ? s.s_final.toFixed(3) : "—"}
                    </b>
                  </div>
                </div>

                {s.is_discrepancy_flag && (
                  <div className="mt-2.5 rounded bg-danger-muted border border-danger/30 px-2 py-1 text-[10px] text-danger-light font-medium flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 rounded-full bg-danger animate-pulse" />
                    Cảnh báo Bẫy Lệch Pha (Δ ≥ 35%)
                  </div>
                )}
              </div>

              {s.mode === "video" && s.status !== "completed" && (
                <CandidateLink session={s} onChange={load} onError={setMsg} />
              )}

              <div className="flex items-center gap-2 pt-2 border-t border-edge/60">
                <Link
                  href={`/interviews/${s.session_id}`}
                  className="btn-ghost flex-1 text-center text-xs py-1.5"
                >
                  {s.mode === "video" ? "Xem diễn biến" : "Vào phòng vấn đáp"}
                </Link>
                {s.status === "completed" && (
                  <Link
                    href={`/interviews/${s.session_id}/report`}
                    className="btn-primary text-xs py-1.5 px-3"
                    title="Báo cáo đánh giá chi tiết"
                  >
                    Báo cáo
                  </Link>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal tạo phiên phỏng vấn mới */}
      {open && (
        <StartModal
          jobs={jobs}
          cands={cands}
          onClose={() => setOpen(false)}
          onStarted={() => {
            setOpen(false);
            load();
          }}
        />
      )}
    </div>
  );
}

/** Link riêng của ứng viên. HR sao chép rồi tự gửi; tạo link mới thì link cũ hết tác dụng. */
function CandidateLink({ session, onChange, onError }: {
  session: InterviewSession;
  onChange: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const url = session.link_token ? `${window.location.origin}/phong-van/${session.link_token}` : "";

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    try {
      await action();
      await onChange();
      setCopied(false);
    } catch (e) {
      onError(e instanceof Error ? e.message : "Không cập nhật được link.");
    }
    setBusy(false);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      onError("Trình duyệt chặn sao chép. Hãy bấm vào ô link rồi sao chép bằng tay.");
    }
  }

  if (!url) {
    return (
      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-400">
        <span>Chưa có link dùng được</span>
        <button className="btn-ghost text-xs py-1" disabled={busy} onClick={() => run(() => renewLink(session.session_id))}>Tạo link</button>
      </div>
    );
  }
  const expires = new Date(session.link_expires_at!.replace(" ", "T") + "Z").toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
  return (
    <div className="space-y-2 text-[11px] text-slate-400">
      <input className="inp text-[11px] font-mono" readOnly aria-label="Link phỏng vấn" value={url} onFocus={(e) => e.target.select()} />
      <div>Link của ứng viên · hết hạn {expires}</div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button className="btn-primary text-xs py-1" onClick={copy}>{copied ? "Đã sao chép" : "Sao chép link"}</button>
        <button className="underline" disabled={busy} onClick={() => {
          if (window.confirm("Link cũ sẽ hết tác dụng ngay. Tạo link mới?")) run(() => renewLink(session.session_id));
        }}>Tạo link mới</button>
        <button className="underline" disabled={busy} onClick={() => {
          if (window.confirm("Ứng viên sẽ không vào được phiên này nữa. Thu hồi link?")) run(() => revokeLink(session.session_id));
        }}>Thu hồi</button>
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { bg: string; text: string; border: string; label: string }> = {
    completed: {
      bg: "bg-teal-muted",
      text: "text-teal-light",
      border: "border-teal/30",
      label: "Hoàn tất",
    },
    active: {
      bg: "bg-accent-muted",
      text: "text-accent-light",
      border: "border-accent/30",
      label: "Đang diễn ra",
    },
    flagged: {
      bg: "bg-danger-muted",
      text: "text-danger-light",
      border: "border-danger/30",
      label: "Đã đánh cờ",
    },
    pending: {
      bg: "bg-slate-500/10",
      text: "text-slate-400",
      border: "border-slate-500/30",
      label: "Chờ xử lý",
    },
  };

  const style = map[status] || map.pending;

  return (
    <span className={`badge border ${style.bg} ${style.text} ${style.border}`}>
      {style.label}
    </span>
  );
}

function StartModal({
  jobs,
  cands,
  onClose,
  onStarted,
}: {
  jobs: Job[];
  cands: Candidate[];
  onClose: () => void;
  onStarted: () => void;
}) {
  const [jobId, setJobId] = useState(jobs[0]?.job_id || "");
  const [sortedCands, setSortedCands] = useState<Candidate[]>(cands);
  const [loadingCands, setLoadingCands] = useState(false);
  const [candId, setCandId] = useState(cands[0]?.candidate_id || "");
  const [maxQ, setMaxQ] = useState(6);
  const [seniority, setSeniority] = useState("mid");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!jobId) {
      setSortedCands(cands);
      return;
    }
    let alive = true;
    setLoadingCands(true);
    listCandidates(jobId)
      .then((list) => {
        if (!alive) return;
        setSortedCands(list);
        if (list.length > 0) {
          setCandId(list[0].candidate_id);
        }
      })
      .catch(() => {
        if (alive) setSortedCands(cands);
      })
      .finally(() => {
        if (alive) setLoadingCands(false);
      });
    return () => {
      alive = false;
    };
  }, [jobId, cands]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!jobId || !candId) {
      setErr("Vui lòng chọn đầy đủ Vị trí tuyển dụng và Ứng viên");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      await startInterview({
        candidate_id: candId,
        job_id: jobId,
        mode: "video",
        max_questions: maxQ,
        seniority,
      });
      onStarted();
    } catch (e: any) {
      setErr(e.message);
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
      onClick={onClose}
    >
      <form
        onSubmit={submit}
        className="w-full max-w-md rounded-lg border border-edge bg-panel p-6 space-y-4 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between pb-2 border-b border-edge">
          <h2 className="text-sm font-semibold text-white">Khởi tạo Phiên Phỏng vấn Mới</h2>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white text-xs"
          >
            ✕
          </button>
        </div>

        {err && (
          <div className="rounded border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger-light">
            {err}
          </div>
        )}

        <div className="space-y-1">
          <label className="text-xs text-slate-300 font-medium">Vị trí Tuyển dụng (Job) *</label>
          <select
            className="inp text-xs"
            value={jobId}
            onChange={(e) => setJobId(e.target.value)}
            required
          >
            <option value="">— Chọn vị trí công việc —</option>
            {jobs.map((j) => (
              <option key={j.job_id} value={j.job_id}>
                {j.title}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <label className="text-xs text-slate-300 font-medium">
              Hồ sơ Ứng viên * (xếp theo điểm matching)
            </label>
            {loadingCands && (
              <span className="text-[10px] font-mono text-slate-400">Đang sắp xếp…</span>
            )}
          </div>
          <select
            className="inp text-xs"
            value={candId}
            onChange={(e) => setCandId(e.target.value)}
            required
          >
            <option value="">— Chọn ứng viên trong hệ thống —</option>
            {sortedCands.map((c, idx) => {
              const name = c.full_name || c.email || `Ứng viên #${c.candidate_id.slice(0, 8)}`;
              const hasScore = c.s_cv_final != null;
              const prefix = hasScore
                ? `#${c.rank ?? idx + 1} · ${Number(c.s_cv_final).toFixed(3)}${c.ranker_name ? ` (${c.ranker_name})` : ""} — `
                : "[Chưa chấm] ";
              return (
                <option key={c.candidate_id} value={c.candidate_id}>
                  {prefix}{name}
                </option>
              );
            })}
          </select>
        </div>

        <div className="space-y-1">
          <label className="text-xs text-slate-300 font-medium">Số câu hỏi tối đa</label>
          <input
            type="number"
            className="inp text-xs font-mono"
            min={1}
            max={20}
            value={maxQ}
            onChange={(e) => setMaxQ(+e.target.value)}
          />
        </div>

        <div className="space-y-1">
          <label className="text-xs text-slate-300 font-medium">
            Mức độ thâm niên (Seniority Level)
          </label>
          <select
            className="inp text-xs"
            value={seniority}
            onChange={(e) => setSeniority(e.target.value)}
          >
            <option value="entry">Entry Level — Trọng tâm kiến thức nền tảng</option>
            <option value="mid">Mid Level — Trọng tâm áp dụng thực tiễn & kinh nghiệm dự án</option>
            <option value="senior">Senior Level — Thiết kế hệ thống, đánh đổi công nghệ</option>
            <option value="lead">Lead / Architect — Kiến trúc tổng thể & chiến lược kỹ thuật</option>
          </select>
        </div>

        <div className="flex gap-2.5 pt-2">
          <button
            type="submit"
            disabled={busy}
            className="btn-primary flex-1"
          >
            {busy ? "Đang soạn câu hỏi đầu tiên…" : "Tạo phiên và link"}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="btn-ghost"
          >
            Hủy
          </button>
        </div>
      </form>
    </div>
  );
}
