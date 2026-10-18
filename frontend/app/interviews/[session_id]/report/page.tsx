"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { getEvaluation, getFusion, overrideScore, getExportMd } from "@/lib/api";
import type { Transcript, Evaluation, FusionResult, Explainability } from "@/lib/types";
import ScoreBar from "@/components/ScoreBar";

export default function ReportPage() {
  const { session_id } = useParams<{ session_id: string }>();
  const [data, setData] = useState<{
    session: any; transcript: Transcript[];
    evaluations: Evaluation[]; fusion: FusionResult | null;
    audit: any[];
  } | null>(null);
  const [explain, setExplain] = useState<Explainability | null>(null);
  const [err, setErr] = useState("");
  const [oScore, setOScore] = useState("");
  const [oReason, setOReason] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!session_id) return;
    Promise.all([getEvaluation(session_id), getFusion(session_id).catch(() => null)])
      .then(([ev, fu]) => {
        setData(ev);
        if (fu) setExplain(fu.explain);
      })
      .catch((e) => setErr(e.message));
  }, [session_id]);

  async function doOverride() {
    const s = parseFloat(oScore);
    if (isNaN(s) || s < 0 || s > 1) { setErr("Score phải trong [0,1]"); return; }
    setBusy(true);
    try {
      const f = await overrideScore(session_id, s, oReason, "hr:dashboard");
      setData((d) => d ? { ...d, fusion: f } : d);
      setOScore(""); setOReason("");
    } catch (e: any) { setErr(e.message); }
    setBusy(false);
  }

  if (err && !data) return <div className="p-8 text-danger">{err}</div>;
  if (!data) return <div className="p-8 text-slate-400">Đang tải…</div>;

  const f = data.fusion;
  const effective = f ? (f.hr_override_score ?? f.s_final) : null;

  return (
    <div className="p-6 space-y-6"><header className="flex items-center justify-between"><div><h1 className="text-2xl font-bold text-white">Interview Report</h1><p className="text-sm text-slate-400">{data.session.full_name || "Candidate"} · {data.session.job_title}
          </p></div><div className="flex gap-2"><button onClick={async () => {
            const md = await getExportMd(session_id);
            const b = new Blob([md], { type: "text/markdown"});
            const u = URL.createObjectURL(b);
            const a = Object.assign(document.createElement("a"),
              { href: u, download: `report-${session_id.slice(0, 8)}.md` });
            a.click(); URL.revokeObjectURL(u);
          }} className="btn-ghost text-xs"> Export .md</button><Link href={`/interviews/${session_id}`} className="btn-ghost text-xs"> Back to room</Link></div></header>{err && <div className="rounded bg-danger/15 text-danger px-4 py-2 text-sm">{err}</div>}

      {/* fusion + scores */}
      <div className="grid grid-cols-2 gap-4"><section className="rounded-lg border border-edge bg-panel p-4 space-y-3"><div className="font-semibold text-white text-sm">Fusion Score</div>{f ? (
            <><ScoreBar label="S_CV"value={f.s_cv} /><ScoreBar label="S_Interview"value={f.s_interview} /><ScoreBar label="S_Final"value={effective ?? f.s_final} bold /><div className="text-xs text-slate-400 pt-1">α={f.alpha} · β={f.beta} · Δ={f.delta_pct}%
                {f.is_discrepancy_flag && <span className="text-danger font-semibold ml-2">DISCREPANCY ≥35%</span>}
              </div>{f.hr_override_score != null && (
                <div className="text-xs text-amber-400">HR override: {f.hr_override_score} — {f.hr_override_reason}
                </div>)}
            </>) : <div className="text-sm text-slate-500">Chưa fusion — <Link className="text-accent"href={`/interviews/${session_id}`}>về room chạy</Link></div>}
        </section>{/* override */}
        <section className="rounded-lg border border-edge bg-panel p-4 space-y-3"><div className="font-semibold text-white text-sm">HR Score Override</div><div className="flex gap-2"><input className="inp w-24"placeholder="0.0-1.0"value={oScore}
              onChange={(e) => setOScore(e.target.value)} /><input className="inp flex-1"placeholder="Lý do ghi đè"value={oReason}
              onChange={(e) => setOReason(e.target.value)} /></div><button onClick={doOverride} disabled={busy || !f}
            className="btn-primary text-xs disabled:opacity-50">{busy ? "…": "Apply Override"}
          </button><p className="text-[10px] text-slate-500">Ghi vào fusion_results + audit_logs (minh bạch).</p></section></div>{/* explainability */}
      {explain && (
        <section className="rounded-lg border border-edge bg-panel p-4 space-y-3"><div className="font-semibold text-white text-sm">Explainability (JSON)</div><p className="text-xs text-slate-300">{explain.rationale}</p>{explain.evidence.cv_skills.length > 0 && (
            <div><div className="text-xs font-medium text-slate-300 mb-1">CV ↔ JD skills matched</div><div className="grid grid-cols-3 gap-1.5">{explain.evidence.cv_skills.slice(0, 9).map((s, i) => (
                  <div key={i} className="rounded bg-ink px-2 py-1 text-[11px] flex justify-between"><span className="text-slate-300 truncate">{s.jd_skill} ↔ {s.cv_skill}</span><span className="font-mono text-cyan ml-1">{s.similarity.toFixed(2)}</span></div>))}
              </div></div>)}

          {explain.screening_breakdown && (
            <div className="text-xs text-slate-400">Screening: tfidf={num(explain.screening_breakdown.s_cv_tfidf)}
              { ""}keyword={num(explain.screening_breakdown.s_cv_keyword)}
              { ""}sbert={num(explain.screening_breakdown.s_cv_sbert)}
              { ""}greedy={num(explain.screening_breakdown.s_cv_greedy)}
              { ""}rank=#{explain.screening_breakdown.rank}
            </div>)}
        </section>)}

      {/* transcript + evaluations */}
      <div className="grid grid-cols-2 gap-4"><section className="rounded-lg border border-edge bg-panel"><div className="px-4 py-3 border-b border-edge font-semibold text-white text-sm">Transcript ({data.transcript.length} turns)
          </div><div className="max-h-96 overflow-y-auto divide-y divide-edge">{data.transcript.map((t) => (
              <div key={t.transcript_id} className="px-4 py-2.5"><div className="flex items-center gap-2"><span className={`text-[10px] font-semibold ${t.speaker === "agent"? "text-cyan": "text-accent"}`}>{t.speaker === "agent"? "AGENT": "CAND"}
                  </span><span className="text-[10px] text-slate-500">#{t.turn_index}</span>{t.injection_flag && <span className="text-[10px] text-danger font-bold"> {t.injection_reason}</span>}
                </div><div className={`text-xs mt-1 ${t.injection_flag ? "text-danger/80": "text-slate-300"}`}>{t.content}
                </div></div>))}
          </div></section><section className="rounded-lg border border-edge bg-panel"><div className="px-4 py-3 border-b border-edge font-semibold text-white text-sm">Evaluations ({data.evaluations.length})
          </div><div className="max-h-96 overflow-y-auto divide-y divide-edge">{data.evaluations.map((e) => (
              <div key={e.evaluation_id} className="px-4 py-2.5 text-xs"><div className="flex justify-between text-slate-300"><span>{e.transcript_id ? "turn": "session"} · s_int</span><span className="font-mono text-cyan">{e.s_interview?.toFixed(3)}</span></div>{e.relevance != null && (
                  <div className="mt-1 grid grid-cols-4 gap-1 text-[10px] text-slate-500"><span>rel {e.relevance}</span><span>comp {e.completeness}</span><span>coh {e.coherence}</span><span>acc {e.accuracy}</span></div>)}
                {e.rationale && <div className="mt-1 text-[10px] text-slate-500 italic">{String(e.rationale).slice(0, 120)}</div>}
              </div>))}
          </div></section></div>{/* audit log */}
      {data.audit.length > 0 && (
        <section className="rounded-lg border border-edge bg-panel"><div className="px-4 py-3 border-b border-edge font-semibold text-white text-sm">Audit Log ({data.audit.length})
          </div><div className="divide-y divide-edge max-h-40 overflow-y-auto">{data.audit.map((a, i) => (
              <div key={i} className="px-4 py-2 text-[11px] text-slate-400 flex gap-3"><span className="text-slate-500">{a.created_at}</span><span className="text-cyan">{a.actor}</span><span className="text-slate-300">{a.action}</span></div>))}
          </div></section>)}
    </div>);
}

function num(x: any) { return x == null ? "—": Number(x).toFixed(3); }
