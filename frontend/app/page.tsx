"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { listJobs, listInterviews } from "@/lib/api";
import type { Job, InterviewSession } from "@/lib/types";
import { Loading, MixLegend, Notice, PageHeader, ScoreMix, StatusBadge, personName, score } from "@/components/ui";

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

  if (loading) return <Loading>Đang tải dữ liệu tuyển dụng…</Loading>;

  const done = sessions.filter((s) => s.status === "completed");
  const mismatched = sessions.filter((s) => s.is_discrepancy_flag);
  const figures: Array<[string, number, boolean?]> = [
    ["Vị trí đang tuyển", jobs.length],
    ["Chưa phỏng vấn xong", sessions.length - done.length],
    ["Đã phỏng vấn", done.length],
    ["Điểm CV và phỏng vấn lệch nhiều", mismatched.length, mismatched.length > 0],
  ];

  return (
    <div className="page">
      <PageHeader title="Tổng quan">
        <Link href="/interviews" className="btn-ghost">Xem phỏng vấn</Link>
        <Link href="/jobs" className="btn-primary">Thêm CV</Link>
      </PageHeader>

      {err && <Notice error>{err}</Notice>}

      <dl className="card grid grid-cols-2 lg:grid-cols-4 lg:divide-x divide-edge">
        {figures.map(([label, value, alert]) => (
          <div key={label} className="flex flex-col-reverse justify-end gap-1 p-5">
            <dt className={alert ? "text-danger-light" : "text-slate-400"}>{label}</dt>
            <dd className={`text-3xl font-semibold tabular-nums ${alert ? "text-danger-light" : "text-strong"}`}>{value}</dd>
          </div>
        ))}
      </dl>

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-edge">
          <h2 className="text-base font-semibold text-strong">Kết quả theo ứng viên</h2>
          <MixLegend />
        </div>
        {sessions.length === 0 ? (
          <p className="p-10 text-center text-slate-400">
            Chưa có phiên phỏng vấn nào. <Link href="/jobs" className="link">Thêm CV cho một vị trí</Link> để bắt đầu.
          </p>
        ) : (
          <ul className="divide-y divide-edge">
            {sessions.map((s) => {
              const final = s.hr_override_score ?? s.s_final;
              return (
                <li key={s.session_id}>
                  <Link href={`/interviews/${s.session_id}${s.status === "completed" ? "/report" : ""}`}
                    className="grid grid-cols-[1fr_auto] md:grid-cols-[minmax(0,1.4fr)_9rem_minmax(0,1fr)_4rem] items-center gap-x-5 gap-y-2 px-5 py-4 hover:bg-panelLight">
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-strong">{personName(s)}</span>
                      <span className="block truncate text-xs text-slate-400">{s.job_title}</span>
                    </span>
                    <span><StatusBadge session={s} /></span>
                    <span className="min-w-0">
                      {s.s_final == null ? <span className="text-xs text-slate-400">Chưa có điểm</span> : <ScoreMix {...s} />}
                      {s.is_discrepancy_flag && <span className="mt-1 block text-xs text-danger-light">Điểm CV và phỏng vấn lệch nhiều</span>}
                      {s.hr_override_score != null && <span className="mt-1 block text-xs text-slate-400">HR đã sửa điểm</span>}
                    </span>
                    <span className="text-right text-base font-semibold tabular-nums text-strong">{score(final)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
