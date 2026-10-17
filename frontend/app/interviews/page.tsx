"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { listInterviews, listJobs, listCandidates, startInterview } from "@/lib/api";
import type { InterviewSession, Job, Candidate } from "@/lib/types";

export default function InterviewsPage() {
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [cands, setCands] = useState<Candidate[]>([]);
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    Promise.all([listInterviews(), listJobs(), listCandidates()])
      .then(([s, j, c]) => { setSessions(s); setJobs(j); setCands(c); })
      .catch((e) => setMsg(e.message));
  }, []);

  return (
    <div className="p-6 space-y-6"><header className="flex items-center justify-between"><div><h1 className="text-2xl font-bold text-white">Interviews</h1><p className="text-sm text-slate-400">Phiên phỏng vấn multi-agent</p></div><button onClick={() => setOpen(true)}
          className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/85">+ Start Interview
        </button></header>{msg && <div className="rounded bg-danger/15 text-danger px-4 py-2 text-sm">{msg}</div>}

      <div className="grid grid-cols-2 gap-4">{sessions.map((s) => (
          <Link key={s.session_id} href={`/interviews/${s.session_id}`}
            className="rounded-lg border border-edge bg-panel p-4 hover:border-accent/50 transition-colors block"><div className="flex items-center justify-between"><div className="font-medium text-white">{s.full_name || s.candidate_id.slice(0, 8)}</div><StatusPill s={s} /></div><div className="text-xs text-slate-400 mt-1">{s.job_title}</div><div className="text-[11px] text-slate-500 mt-2 flex gap-3"><span>mode: {s.mode}</span>{s.s_final != null && <span>s_final: <b className="text-slate-300">{s.s_final.toFixed(3)}</b></span>}
              {s.is_discrepancy_flag && <span className="text-danger font-semibold">Δ ALERT</span>}
            </div></Link>))}
        {sessions.length === 0 && (
          <div className="col-span-2 rounded-lg border border-dashed border-edge py-12 text-center text-slate-500 text-sm">Chưa có phiên — start để bắt đầu phỏng vấn.
          </div>)}
      </div>{open && (
        <StartModal jobs={jobs} cands={cands}
          onClose={() => setOpen(false)}
          onStarted={(id) => { setOpen(false); location.href = `/interviews/${id}`; }} />)}
    </div>);
}

function StatusPill({ s }: { s: InterviewSession }) {
  const map: Record<string, string> = {
    completed: "bg-emerald-500/15 text-emerald-400",
    active: "bg-cyan/15 text-cyan",
    flagged: "bg-danger/15 text-danger",
    pending: "bg-slate-500/15 text-slate-400",
  };
  return <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${map[s.status] || map.pending}`}>{s.status}</span>;
}

function StartModal({ jobs, cands, onClose, onStarted }:
  { jobs: Job[]; cands: Candidate[]; onClose: () => void; onStarted: (id: string) => void }) {
  const [jobId, setJobId] = useState("");
  const [candId, setCandId] = useState("");
  const [mode, setMode] = useState<"text"| "voice">("text");
  const [maxQ, setMaxQ] = useState(6);
  const [seniority, setSeniority] = useState("mid");   // C2
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    if (!jobId || !candId) { setErr("Chọn job + candidate"); return; }
    setBusy(true); setErr("");
    try {
      const r = await startInterview({ candidate_id: candId, job_id: jobId, mode, max_questions: maxQ, seniority });
      onStarted(r.session_id);
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60"onClick={onClose}><div className="w-[26rem] rounded-lg border border-edge bg-panel p-5 space-y-4"onClick={(e) => e.stopPropagation()}><div className="font-semibold text-white">Start Interview</div><label className="block text-xs text-slate-400">Job *
          <select className="inp mt-1"value={jobId} onChange={(e) => setJobId(e.target.value)}><option value="">— chọn job —</option>{jobs.map((j) => <option key={j.job_id} value={j.job_id}>{j.title}</option>)}
          </select></label><label className="block text-xs text-slate-400">Candidate *
          <select className="inp mt-1"value={candId} onChange={(e) => setCandId(e.target.value)}><option value="">— chọn ứng viên —</option>{cands.map((c) => <option key={c.candidate_id} value={c.candidate_id}>{c.full_name || c.email || c.candidate_id.slice(0, 8)}</option>)}
          </select></label><div className="grid grid-cols-2 gap-3"><label className="text-xs text-slate-400">Mode
            <select className="inp mt-1"value={mode} onChange={(e) => setMode(e.target.value as any)}><option value="text">Text</option><option value="voice">Voice</option></select></label><label className="text-xs text-slate-400">Max questions
            <input type="number"className="inp mt-1"min={1} max={20} value={maxQ}
              onChange={(e) => setMaxQ(+e.target.value)} /></label><label className="col-span-2 text-xs text-slate-400">Seniority
            <select className="inp mt-1"value={seniority} onChange={(e) => setSeniority(e.target.value)}><option value="entry">entry — fundamentals</option><option value="mid">mid — applied</option><option value="senior">senior — design/tradeoffs</option><option value="lead">lead — architecture/strategy</option></select></label></div>{err && <div className="text-xs text-danger">{err}</div>}
        <div className="flex gap-2"><button onClick={submit} disabled={busy} className="flex-1 btn-primary disabled:opacity-50">{busy ? "Starting…": "Start"}
          </button><button onClick={onClose} className="btn-ghost">Cancel</button></div></div></div>);
}
