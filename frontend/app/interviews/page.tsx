"use client";
import { Avatar } from "@/components/Brand";
import InterviewContact from "@/components/InterviewContact";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { listInterviews, listJobs, listCandidates, startInterview, renewLink, revokeLink } from "@/lib/api";
import { Field, Loading, Modal, Notice, PageHeader, StatusBadge, personName, score } from "@/components/ui";
import type { InterviewSession, Job, Candidate } from "@/lib/types";

const rankerNames: Record<string, string> = {
  greedy: "Greedy + SBERT",
  neural: "Neural Ranker",
  "fsegnn-pjf": "FSE-GNN-PJF",
  "confit-v2": "ConFit v2",
};

export default function InterviewsPage() {
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [cands, setCands] = useState<Candidate[]>([]);
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(() =>
    Promise.all([listInterviews(), listJobs("open"), listCandidates()])
      .then(([s, j, c]) => {
        setSessions(s);
        setJobs(j);
        setCands(c);
      })
      .catch((e) => setMsg(e.message))
      .finally(() => setLoading(false)), []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="page">
      <PageHeader title="Phỏng vấn">
        <button disabled={!jobs.length} onClick={() => setOpen(true)} className="btn-primary">Tạo phiên phỏng vấn</button>
      </PageHeader>

      {msg && <Notice error onClose={() => setMsg("")}>{msg}</Notice>}
      {!loading && !msg && !jobs.length && (
        <Notice>Để tạo phiên phỏng vấn, hãy <Link className="link" href="/jobs">tạo hoặc mở lại một vị trí</Link>.</Notice>
      )}

      {loading ? <Loading>Đang tải các phiên phỏng vấn…</Loading> : sessions.length === 0 ? (
        <p className="card p-10 text-center text-slate-400">
          Chưa có phiên phỏng vấn.
        </p>
      ) : (
        <ul className="space-y-4">
          {sessions.map((s) => (
            <li key={s.session_id} className="card space-y-4 p-5">
              <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
                <Avatar name={personName(s)} />
                <div className="min-w-0 basis-44 flex-1">
                  <h2 className="break-words text-base font-semibold text-strong">{personName(s)}</h2>
                  <p className="break-words text-slate-400">{s.job_title}</p>
                </div>
                <StatusBadge session={s} />
                {s.s_final != null && (
                  <p className="text-slate-400">
                    Điểm tổng <b className="ml-1 text-base font-semibold tabular-nums text-strong">{score(s.hr_override_score ?? s.s_final)}</b>
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <Link href={`/interviews/${s.session_id}`} className="btn-ghost">
                    {s.mode === "video" || s.status === "completed" ? "Xem hội thoại" : "Vào phòng phỏng vấn"}
                  </Link>
                  {s.status === "completed" && <Link href={`/interviews/${s.session_id}/report`} className="btn-primary">Báo cáo</Link>}
                </div>
              </div>
              <InterviewContact session={s} onChange={load} />
              {s.is_discrepancy_flag && <p className="text-danger-light">Chênh lệch giữa điểm CV và điểm phỏng vấn từ 35% trở lên.</p>}
              {s.mode === "video" && s.status !== "completed" && <CandidateLink session={s} onChange={load} onError={setMsg} />}
            </li>
          ))}
        </ul>
      )}

      {open && <StartModal jobs={jobs} cands={cands} onClose={() => setOpen(false)} onStarted={() => { setOpen(false); load(); }} />}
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
      onError(e instanceof Error ? e.message : "Không thể cập nhật liên kết.");
    }
    setBusy(false);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      onError("Không thể sao chép tự động. Chọn liên kết và sao chép thủ công.");
    }
  }

  if (!url) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-panelLight px-4 py-3">
        <span>Chưa có liên kết hợp lệ.</span>
        <button className="btn-ghost" disabled={busy} onClick={() => run(() => renewLink(session.session_id))}>Tạo liên kết</button>
      </div>
    );
  }
  const expires = new Date(session.link_expires_at!.replace(" ", "T") + "Z").toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
  return (
    <div className="space-y-2 rounded-md bg-panelLight p-4">
      <div className="flex flex-wrap gap-2">
        <input className="inp min-w-0 flex-1 basis-48" readOnly aria-label="Liên kết phỏng vấn" value={url} onFocus={(e) => e.target.select()} />
        <button className="btn-primary" onClick={copy}>{copied ? "Đã sao chép" : "Sao chép liên kết"}</button>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
        <span>Liên kết riêng cho ứng viên. Hết hạn: {expires}.</span>
        <button className="link" disabled={busy} onClick={() => {
          if (window.confirm("Tạo liên kết mới? Liên kết cũ sẽ hết hiệu lực ngay.")) run(() => renewLink(session.session_id));
        }}>Tạo liên kết mới</button>
        <button className="link" disabled={busy} onClick={() => {
          if (window.confirm("Thu hồi liên kết? Ứng viên sẽ không thể truy cập bằng liên kết này.")) run(() => revokeLink(session.session_id));
        }}>Thu hồi</button>
      </div>
    </div>
  );
}

function StartModal({ jobs, cands, onClose, onStarted }: {
  jobs: Job[];
  cands: Candidate[];
  onClose: () => void;
  onStarted: () => void;
}) {
  const [jobId, setJobId] = useState(jobs[0]?.job_id || "");
  const [sortedCands, setSortedCands] = useState<Candidate[]>(cands);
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
    listCandidates(jobId)
      .then((list) => {
        if (!alive) return;
        setSortedCands(list);
        if (list.length > 0) setCandId(list[0].candidate_id);
      })
      .catch(() => { if (alive) setSortedCands(cands); });
    return () => { alive = false; };
  }, [jobId, cands]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      await startInterview({ candidate_id: candId, job_id: jobId, mode: "video", max_questions: maxQ, seniority });
      onStarted();
    } catch (e: any) {
      setErr(e.message);
      setBusy(false);
    }
  }

  return (
    <Modal title="Tạo phiên phỏng vấn" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {err && <Notice error>{err}</Notice>}
        <Field label="Vị trí">
          <select className="inp" value={jobId} onChange={(e) => setJobId(e.target.value)} required>
            <option value="">Chọn vị trí</option>
            {jobs.map((j) => <option key={j.job_id} value={j.job_id}>{j.title}</option>)}
          </select>
        </Field>
        <Field label="Ứng viên" hint="Xếp theo điểm CV của vị trí đã chọn">
          <select className="inp" value={candId} onChange={(e) => setCandId(e.target.value)} required>
            <option value="">Chọn ứng viên</option>
            {sortedCands.map((c, i) => (
              <option key={c.candidate_id} value={c.candidate_id}>
                {c.s_cv_final != null ? `${c.rank ?? i + 1}. ` : ""}{c.full_name || c.email || `Ứng viên ${c.candidate_id.slice(0, 8)}`}
                {c.s_cv_final != null ? ` (${score(+c.s_cv_final)})` : " (chưa chấm CV)"}
                {c.s_cv_final != null && c.ranker_name && ` · ${rankerNames[c.ranker_name] ?? c.ranker_name}`}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-[8rem_1fr]">
          <Field label="Số câu hỏi">
            <input type="number" className="inp" min={1} max={20} value={maxQ} onChange={(e) => setMaxQ(+e.target.value)} />
          </Field>
          <Field label="Cấp bậc">
            <select className="inp" value={seniority} onChange={(e) => setSeniority(e.target.value)}>
              <option value="entry">Entry</option>
              <option value="mid">Mid</option>
              <option value="senior">Senior</option>
              <option value="lead">Lead</option>
            </select>
          </Field>
        </div>
        <p className="text-slate-400">Phỏng vấn bằng tiếng Anh qua camera và micro. Liên kết có hiệu lực 7 ngày.</p>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="btn-ghost">Hủy</button>
          <button type="submit" disabled={busy} className="btn-primary">{busy ? "Đang soạn câu hỏi đầu tiên…" : "Tạo phiên và liên kết"}</button>
        </div>
      </form>
    </Modal>
  );
}
