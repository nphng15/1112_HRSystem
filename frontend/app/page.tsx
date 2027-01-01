"use client";
import { Avatar } from "@/components/Brand";
import { useEffect, useState } from "react";
import Link from "next/link";
import { listJobs, listInterviews } from "@/lib/api";
import type { Job, InterviewSession } from "@/lib/types";
import { Loading, Notice, PageHeader, StatusBadge, personName, score } from "@/components/ui";

export default function DashboardPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([listJobs("open"), listInterviews()])
      .then(([j, s]) => { setJobs(j); setSessions(s); })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Loading>Đang tải dữ liệu tuyển dụng…</Loading>;

  const done = sessions.filter((s) => s.status === "completed");
  const mismatched = sessions.filter((s) => s.is_discrepancy_flag);
  const figures = [
    {label: "Vị trí đang tuyển", value: jobs.length, tone: "bg-accent-muted text-accent-light", icon: "M3 7h18v13H3zM8 7V4h8v3M3 12q9 4 18 0M12 12v4"},
    {label: "Chưa hoàn tất", value: sessions.length - done.length, tone: "bg-amber-muted text-amber-light", icon: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2"},
    {label: "Đã phỏng vấn", value: done.length, tone: "bg-teal-muted text-teal-light", icon: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6"},
    {label: "Chênh lệch từ 35%", value: mismatched.length, tone: "bg-danger-muted text-danger-light", icon: "M4 20V9m6 11V4m6 16v-6m4-9v4m0 3v.1"},
  ];

  return (
    <div className="page">
      <PageHeader title="Tổng quan">
        <Link href="/interviews" className="btn-ghost">Xem phỏng vấn</Link>
        <Link href="/jobs" className="btn-primary"><span aria-hidden="true" className="text-lg">+</span>Thêm CV</Link>
      </PageHeader>
      {err && <Notice error>{err}</Notice>}
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4 xl:gap-5">
        {figures.map(({label, value, tone, icon}) => (
          <div key={label} className="card flex flex-col justify-between gap-3 p-4 xl:p-5">
            <dt className="flex items-center justify-between gap-1 text-xs font-medium text-slate-300 xl:text-sm">
              {label}
              <span className={`hidden h-9 w-9 shrink-0 items-center justify-center rounded-xl sm:flex ${tone}`}>
                <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icon}/></svg>
              </span>
            </dt>
            <dd className="text-3xl font-semibold tabular-nums text-strong">{value}</dd>
          </div>
        ))}
      </dl>
      <section className="card overflow-hidden">
        <h2 className="flex items-center gap-3 p-5 text-base font-semibold text-strong">
          Kết quả theo ứng viên <span className="badge bg-accent-muted text-accent-light">{sessions.length}</span>
        </h2>
        {!sessions.length ? (
          <p className="border-t border-edge p-10 text-center text-slate-400">
            Chưa có phiên phỏng vấn. <Link href="/jobs" className="link">Thêm CV</Link>
          </p>
        ) : (
          <>
            <div className="result-grid hidden border-y border-edge bg-panelLight py-3 text-xs font-medium text-slate-400 lg:grid">
              <span>Ứng viên</span><span>Trạng thái</span><span>Điểm CV</span><span>Phỏng vấn</span><span className="text-right">Điểm tổng</span>
            </div>
            <ul className="divide-y divide-edge">
              {sessions.map(s => (
                <li key={s.session_id}>
                  <Link href={`/interviews/${s.session_id}${s.status === "completed" ? "/report" : ""}`}
                    className="result-grid grid items-center gap-y-4 py-5 transition-colors hover:bg-panelLight">
                    <span className="flex min-w-0 items-center gap-3">
                      <Avatar name={personName(s)} />
                      <span className="min-w-0">
                        <span className="block break-words font-semibold text-strong">{personName(s)}</span>
                        <span className="mt-0.5 block break-words text-xs text-slate-400">{s.job_title}</span>
                      </span>
                    </span>
                    <span className="justify-self-end lg:justify-self-start"><StatusBadge session={s} /></span>
                    <ScoreCell label="Điểm CV" value={s.hr_s_cv ?? s.s_cv} color="bg-accent" />
                    <ScoreCell label="Phỏng vấn" value={s.hr_s_interview ?? s.s_interview} color="bg-amber" />
                    <span className="text-right tabular-nums">
                      <span className="block text-xs text-slate-400 lg:hidden">Điểm tổng</span>
                      <strong className="text-lg font-semibold text-strong">{score(s.hr_override_score ?? s.s_final)}</strong>
                    </span>
                    {(s.is_discrepancy_flag || s.hr_override_score != null) && (
                      <span className="col-span-full flex flex-wrap gap-3 text-xs">
                        {!!s.is_discrepancy_flag && <span className="text-danger-light">Chênh lệch điểm từ 35%</span>}
                        {s.hr_override_score != null && <span className="text-slate-400">HR đã sửa điểm</span>}
                      </span>
                    )}
                  </Link>
                  {s.s_final != null && (
                    <details className="px-3 pb-3 text-xs sm:px-5">
                      <summary className="w-fit font-medium text-accent-light">
                        Chi tiết điểm<span className="sr-only"> của {personName(s)}</span>
                      </summary>
                      <div className="mt-2 flex flex-wrap gap-x-6 gap-y-2 rounded-lg bg-panelLight p-3 tabular-nums">
                        <span>Trọng số CV (α): {s.alpha ?? "–"}</span>
                        <span>Trọng số phỏng vấn (β): {s.beta ?? "–"}</span>
                        <span className={s.is_discrepancy_flag ? "text-danger-light" : ""}>
                          Chênh lệch: {s.delta_pct == null ? "–" : s.delta_pct + "%"}
                        </span>
                      </div>
                    </details>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}

function ScoreCell({label, value, color}: {label: string; value?: number | null; color: string}) {
  return (
    <span className="min-w-0">
      <span className="block text-xs text-slate-400 lg:sr-only">{label}</span>
      <span className="font-medium tabular-nums">{score(value)}</span>
      <span className="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-edge" aria-hidden="true">
        <span className={`block h-full rounded-full ${color}`} style={{width: `${(value ?? 0) * 100}%`}} />
      </span>
    </span>
  );
}
