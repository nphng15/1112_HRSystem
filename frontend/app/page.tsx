"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { listJobs, listInterviews, runFusion, getEvaluation } from "@/lib/api";
import type { Job, InterviewSession } from "@/lib/types";
import ScoreBar from "@/components/ScoreBar";

export default function DashboardPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([listJobs(), listInterviews()])
      .then(([j, s]) => { setJobs(j); setSessions(s); })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false));
  }, []);

  const flagged = sessions.filter((s) => s.is_discrepancy_flag);
  const completed = sessions.filter((s) => s.status === "completed");

  if (loading) return <div className="p-8 text-slate-400">Đang tải…</div>;

  return (
    <div className="p-6 space-y-6"><header className="flex items-center justify-between"><div><h1 className="text-2xl font-bold text-white">HR Dashboard</h1><p className="text-sm text-slate-400">Top-K, fusion scores & discrepancy alerts</p></div><Link href="/jobs"className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/85">+ New Screening
        </Link></header>{err && <div className="rounded-md bg-danger/15 text-danger px-4 py-3 text-sm">{err}</div>}

      {/* KPI cards */}
      <div className="grid grid-cols-4 gap-4"><Stat label="Jobs"value={jobs.length} /><Stat label="Interviews"value={sessions.length} /><Stat label="Completed"value={completed.length} /><Stat label="Discrepancy"value={flagged.length} accent={flagged.length > 0} /></div>{/* Bảng phiên phỏng vấn + fusion */}
      <section className="rounded-lg border border-edge bg-panel"><div className="px-4 py-3 border-b border-edge flex items-center justify-between"><h2 className="font-semibold text-white">Interview Sessions</h2><span className="text-xs text-slate-400">{sessions.length} phiên</span></div><div className="divide-y divide-edge">{sessions.length === 0 && (
            <div className="p-8 text-center text-slate-500 text-sm">Chưa có phiên nào — vào <Link className="text-accent"href="/jobs">Jobs</Link> để chạy screening + start interview.
            </div>)}
          {sessions.map((s) => <SessionRow key={s.session_id} s={s} />)}
        </div></section></div>);
}

function Stat({ label, value, accent }: { label: string; value: number | string; accent?: boolean }) {
  return (
    <div className={`rounded-lg border p-4 ${accent ? "border-danger/50 bg-danger/10": "border-edge bg-panel"}`}><div className="text-xs text-slate-400">{label}</div><div className={`text-2xl font-bold mt-1 ${accent ? "text-danger": "text-white"}`}>{value}</div></div>);
}

function SessionRow({ s }: { s: InterviewSession }) {
  const [open, setOpen] = useState(false);
  const [fusion, setFusion] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  async function toggle() {
    setOpen((o) => !o);
    if (!open && fusion == null) {
      setLoading(true);
      try {
        const f = await getEvaluation(s.session_id);
        setFusion(f.fusion);
      } catch { setFusion(null); }
      setLoading(false);
    }
  }

  return (
    <div><button onClick={toggle}
        className="w-full text-left px-4 py-3 flex items-center gap-4 hover:bg-edge/40 transition-colors"><div className="flex-1 min-w-0"><div className="font-medium text-white truncate">{s.full_name || s.candidate_id.slice(0, 8)}</div><div className="text-xs text-slate-400 truncate">{s.job_title} · {s.mode}</div></div><StatusBadge status={s.status} />{s.is_discrepancy_flag && (
          <span className="rounded bg-danger/15 text-danger text-[11px] px-2 py-0.5 font-semibold">Δ ALERT
          </span>)}
        <div className="w-20 text-right font-mono text-sm">{s.s_final != null ? s.s_final.toFixed(3) : "—"}
        </div></button>{open && (
        <div className="px-4 pb-4 pl-8 bg-ink/40 border-t border-edge/50">{loading && <div className="py-3 text-xs text-slate-500">Đang tải fusion…</div>}
          {fusion ? (
            <div className="pt-3 space-y-2"><ScoreBar label="S_CV"value={fusion.s_cv} /><ScoreBar label="S_Interview"value={fusion.s_interview} /><ScoreBar label="S_Final"value={fusion.hr_override_score ?? fusion.s_final} bold /><div className="text-xs text-slate-400">α={fusion.alpha} β={fusion.beta} · Δ={fusion.delta_pct}%
                {fusion.is_discrepancy_flag && <span className="text-danger ml-2 font-semibold">DISCREPANCY ≥35%</span>}
                {fusion.hr_override_score != null && <span className="text-amber-400 ml-2">HR override={fusion.hr_override_score}</span>}
              </div><Link href={`/interviews/${s.session_id}`}
                className="inline-block text-xs text-accent hover:underline mt-1">Mở transcript + explainability 
              </Link></div>) : !loading && (
            <div className="py-3 text-xs text-slate-500">Chưa có fusion — <Link href={`/interviews/${s.session_id}`} className="text-accent">chạy fusion</Link></div>)}
        </div>)}
    </div>);
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    completed: "bg-emerald-500/15 text-emerald-400",
    active: "bg-cyan/15 text-cyan",
    flagged: "bg-danger/15 text-danger",
    pending: "bg-slate-500/15 text-slate-400",
    aborted: "bg-slate-600/15 text-slate-500",
  };
  return <span className={`rounded px-2 py-0.5 text-[11px] font-medium ${map[status] || map.pending}`}>{status}</span>;
}
