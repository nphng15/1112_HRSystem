"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { listJobs, listInterviews, getEvaluation } from "@/lib/api";
import type { Job, InterviewSession } from "@/lib/types";
import ScoreBar from "@/components/ScoreBar";

export default function DashboardPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([listJobs(), listInterviews()])
      .then(([j, s]) => {
        setJobs(j);
        setSessions(s);
      })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false));
  }, []);

  const flagged = sessions.filter((s) => s.is_discrepancy_flag);
  const completed = sessions.filter((s) => s.status === "completed");

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center p-8">
        <div className="flex items-center gap-3 text-slate-400 text-sm">
          <svg className="w-5 h-5 animate-spin text-accent-light" viewBox="0 0 24 24" fill="none">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
          </svg>
          Đang nạp dữ liệu hệ thống tuyển dụng…
        </div>
      </div>
    );
  }

  return (
    <div className="p-8 w-full space-y-7">
      {/* Top Header */}
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-3 border-b border-edge w-full">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
            Recruitment Overview
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Giám sát xếp hạng Top-K, dung hợp điểm số đa tác tử & kiểm soát bẫy lệch pha
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link href="/jobs" className="btn-primary">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Tạo JD & Chạy Screening
          </Link>
        </div>
      </header>

      {err && (
        <div className="rounded-md border border-danger/40 bg-danger/10 px-4 py-3 text-xs text-danger-light flex items-center gap-2">
          <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          {err}
        </div>
      )}

      {/* Khối Chỉ số KPI Tổng quan — Đóng khung và căn chỉnh chuẩn mực theo Ảnh 3 */}
      <section className="rounded-lg border border-edge bg-panel p-5 space-y-4 shadow-sm w-full">
        <div className="flex items-center justify-between pb-2 border-b border-edge">
          <span className="text-xs font-semibold text-white">
            Chỉ số Tuyển dụng Tổng quan (Recruitment Metrics)
          </span>
          <span className="text-[10px] font-mono text-slate-400">KPI OVERVIEW</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <StatCard
            label="Vị trí tuyển dụng"
            subtitle="Job Postings hoạt động"
            value={jobs.length}
            icon={
              <svg className="w-4 h-4 shrink-0 text-accent-light" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M21 13.255A23.931 23.931 0 0112 15c-3.183 0-6.22-.62-9-1.745M16 6V4a2 2 0 00-2-2h-4a2 2 0 00-2 2v2m4 6h.01M5 20h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
              </svg>
            }
          />
          <StatCard
            label="Phiên phỏng vấn"
            subtitle="Tất cả các chế độ"
            value={sessions.length}
            icon={
              <svg className="w-4 h-4 shrink-0 text-teal-light" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
              </svg>
            }
          />
          <StatCard
            label="Đã hoàn thành"
            subtitle="Đủ dữ liệu dung hợp"
            value={completed.length}
            icon={
              <svg className="w-4 h-4 shrink-0 text-teal-light" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            }
          />
          <StatCard
            label="Bẫy lệch pha"
            subtitle="Δ = |S_CV - S_Int| ≥ 35%"
            value={flagged.length}
            alert={flagged.length > 0}
            icon={
              <svg className="w-4 h-4 shrink-0 text-danger-light" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            }
          />
        </div>
      </section>

      {/* Danh sách phiên phỏng vấn & Dung hợp điểm */}
      <section className="rounded-lg border border-edge bg-panel overflow-hidden shadow-sm w-full">
        <div className="px-5 py-3.5 border-b border-edge flex items-center justify-between bg-ink/30">
          <div>
            <h2 className="text-sm font-semibold text-white">Danh sách Phiên phỏng vấn & Kết quả</h2>
            <p className="text-[11px] text-slate-400">
              Nhấp vào phiên để mở rộng phân tích điểm chi tiết hoặc xem báo cáo giải trình
            </p>
          </div>
          <span className="font-mono text-xs px-2.5 py-1 rounded bg-panelLight border border-edge text-slate-300">
            {sessions.length} phiên
          </span>
        </div>

        <div className="divide-y divide-edge">
          {sessions.length === 0 ? (
            <div className="p-12 text-center text-slate-500 text-xs space-y-2">
              <p>Chưa có phiên phỏng vấn nào được khởi tạo.</p>
              <p>
                Hãy vào mục{" "}
                <Link href="/jobs" className="text-accent-light hover:underline font-medium">
                  Jobs & Screening
                </Link>{" "}
                để tải CV, xếp hạng và bắt đầu phiên phỏng vấn mới.
              </p>
            </div>
          ) : (
            sessions.map((s) => <SessionRow key={s.session_id} s={s} />)
          )}
        </div>
      </section>
    </div>
  );
}

function StatCard({
  label,
  subtitle,
  value,
  alert,
  icon,
}: {
  label: string;
  subtitle: string;
  value: number | string;
  alert?: boolean;
  icon?: React.ReactNode;
}) {
  return (
    <div
      className={`rounded-md p-3.5 flex flex-col justify-between ${
        alert
          ? "border border-danger/30 bg-danger-muted"
          : "bg-ink/70 border border-transparent"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-400">
          {label}
        </span>
        <div className="w-5 h-5 flex items-center justify-center shrink-0">
          {icon}
        </div>
      </div>
      <div
        className={`text-2xl font-bold font-mono mt-1.5 ${
          alert ? "text-danger-light" : "text-white"
        }`}
      >
        {value}
      </div>
      <div className="text-[11px] text-slate-500 mt-0.5">{subtitle}</div>
    </div>
  );
}

function SessionRow({ s }: { s: InterviewSession }) {
  const [open, setOpen] = useState(false);
  const [fusion, setFusion] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  async function toggle() {
    const nextState = !open;
    setOpen(nextState);
    if (nextState && fusion == null) {
      setLoading(true);
      try {
        const f = await getEvaluation(s.session_id);
        setFusion(f.fusion);
      } catch {
        setFusion(null);
      }
      setLoading(false);
    }
  }

  return (
    <div className="transition-colors w-full">
      <button
        onClick={toggle}
        className={`w-full text-left px-5 py-3.5 flex items-center gap-4 transition-colors ${
          open ? "bg-panelLight/60" : "hover:bg-panelLight/30"
        }`}
      >
        <div className="w-8 h-8 rounded bg-ink border border-edge flex items-center justify-center text-xs font-bold font-mono text-slate-300 shrink-0">
          {(s.full_name || s.candidate_id || "C")[0].toUpperCase()}
        </div>

        <div className="flex-1 min-w-0">
          <div className="text-xs font-semibold text-white truncate flex items-center gap-2">
            <span>{s.full_name || `Ứng viên #${s.candidate_id.slice(0, 8)}`}</span>
            {s.email && <span className="text-[11px] font-normal text-slate-400">({s.email})</span>}
          </div>
          <div className="text-[11px] text-slate-400 truncate mt-0.5">
            {s.job_title || "Vị trí chưa gắn"} · <span className="capitalize">{s.mode}</span>
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <StatusBadge status={s.status} />

          {s.is_discrepancy_flag && (
            <span className="badge bg-danger/20 text-danger-light border border-danger/40">
              <span className="h-1.5 w-1.5 rounded-full bg-danger animate-pulse" />
              BẪY LỆCH PHA
            </span>
          )}

          <div className="w-24 text-right font-mono text-xs">
            {s.s_final != null ? (
              <span className="text-white font-semibold">{s.s_final.toFixed(3)}</span>
            ) : (
              <span className="text-slate-500">—</span>
            )}
            <div className="text-[10px] text-slate-500 font-sans">S_Final</div>
          </div>

          <svg
            className={`w-4 h-4 text-slate-400 transition-transform duration-200 ${
              open ? "rotate-180 text-white" : ""
            }`}
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        </div>
      </button>

      {open && (
        <div className="px-5 pb-5 pt-3 bg-ink/40 border-t border-edge/60 space-y-3">
          {loading && (
            <div className="py-2 text-xs text-slate-400 flex items-center gap-2">
              <svg className="w-4 h-4 animate-spin text-accent-light" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
              </svg>
              Đang tính toán phân tích điểm dung hợp…
            </div>
          )}

          {fusion ? (
            <div className="space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 max-w-3xl">
                <div className="space-y-1.5 bg-panel p-3 rounded-md border border-edge">
                  <ScoreBar label="S_CV (Hồ sơ)" value={fusion.s_cv} />
                  <ScoreBar label="S_Interview (Vấn đáp)" value={fusion.s_interview} />
                  <ScoreBar
                    label="S_Final (Dung hợp)"
                    value={fusion.hr_override_score ?? fusion.s_final}
                    bold
                  />
                </div>

                <div className="bg-panel p-3 rounded-md border border-edge text-xs space-y-1.5">
                  <div className="text-slate-400 flex justify-between">
                    <span>Trọng số dung hợp:</span>
                    <span className="font-mono text-slate-200">
                      α={fusion.alpha} · β={fusion.beta}
                    </span>
                  </div>
                  <div className="text-slate-400 flex justify-between">
                    <span>Độ chênh lệch Δ:</span>
                    <span
                      className={`font-mono font-medium ${
                        fusion.is_discrepancy_flag ? "text-danger-light" : "text-slate-200"
                      }`}
                    >
                      {fusion.delta_pct}%
                    </span>
                  </div>
                  {fusion.is_discrepancy_flag && (
                    <div className="text-[11px] text-danger-light pt-1 border-t border-edge">
                      Cảnh báo: Δ ≥ 35%. Hồ sơ và phỏng vấn có dấu hiệu lệch pha mạnh.
                    </div>
                  )}
                  {fusion.hr_override_score != null && (
                    <div className="text-[11px] text-amber-light pt-1 border-t border-edge">
                      Điểm đã được HR ghi đè: <b>{fusion.hr_override_score}</b>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-3 pt-1">
                <Link
                  href={`/interviews/${s.session_id}`}
                  className="btn-ghost text-xs py-1.5"
                >
                  Vào phòng phỏng vấn
                </Link>
                <Link
                  href={`/interviews/${s.session_id}/report`}
                  className="btn-primary text-xs py-1.5"
                >
                  Xem Báo cáo Giải trình & Audit Log
                </Link>
              </div>
            </div>
          ) : (
            !loading && (
              <div className="py-2 text-xs text-slate-400 flex items-center justify-between">
                <span>Chưa hoàn tất bước dung hợp điểm cho phiên này.</span>
                <Link
                  href={`/interviews/${s.session_id}`}
                  className="btn-primary text-xs py-1"
                >
                  Tiếp tục phỏng vấn
                </Link>
              </div>
            )
          )}
        </div>
      )}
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
      label: "Bị đánh cờ",
    },
    pending: {
      bg: "bg-slate-500/10",
      text: "text-slate-400",
      border: "border-slate-500/30",
      label: "Chờ xử lý",
    },
    aborted: {
      bg: "bg-slate-700/20",
      text: "text-slate-500",
      border: "border-slate-700/40",
      label: "Đã hủy",
    },
  };

  const style = map[status] || map.pending;

  return (
    <span className={`badge border ${style.bg} ${style.text} ${style.border}`}>
      {style.label}
    </span>
  );
}
