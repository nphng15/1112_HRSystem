"use client";
import { useEffect, useRef } from "react";
import type { InterviewSession } from "@/lib/types";

export function PageHeader({ title, note, children }: { title: string; note?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-2xl sm:text-3xl tracking-tight font-semibold text-strong">{title}</h1>
        {note && <p className="mt-1 max-w-2xl text-slate-400">{note}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  );
}

export function Notice({ error, onClose, children }: { error?: boolean; onClose?: () => void; children: React.ReactNode }) {
  return (
    <div role={error ? "alert" : "status"}
      className={`flex items-start justify-between gap-3 rounded-lg px-4 py-3 ${error ? "bg-danger-muted text-danger-light" : "bg-teal-muted text-teal-light"}`}>
      <span className="min-w-0 break-words">{children}</span>
      {onClose && <button type="button" onClick={onClose} aria-label="Đóng thông báo" className="shrink-0 leading-none text-lg">×</button>}
    </div>
  );
}

export function Loading({ children }: { children: React.ReactNode }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 p-10 text-slate-400">
      <Spinner /> {children}
    </div>
  );
}

export function Spinner() {
  return <span aria-hidden="true" className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-current border-r-transparent" />;
}

export const personName = (s: { full_name?: string; candidate_id: string }) =>
  s.full_name || `Ứng viên ${s.candidate_id?.slice(0, 8) ?? ""}`;

export const score = (x?: number | null) => (x == null ? "–" : x.toFixed(3));

export function StatusBadge({ session }: { session: Pick<InterviewSession, "status" | "mode"> }) {
  const [style, label] = ({
    completed: ["bg-teal-muted text-teal-light", "Đã phỏng vấn"],
    active: ["bg-accent-muted text-accent-light", session.mode === "video" ? "Chờ ứng viên" : "Đang diễn ra"],
    flagged: ["bg-danger-muted text-danger-light", "Cần xem xét"],
    aborted: ["bg-panelLight text-slate-400", "Đã hủy"],
    pending: ["bg-panelLight text-slate-400", "Chưa bắt đầu"],
  } as Record<string, [string, string]>)[session.status] || ["bg-panelLight text-slate-400", session.status];
  return <span className={`badge ${style}`}><i aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-current" />{label}</span>;
}

/** Chỉ LLM nghi ngờ: câu vẫn được chấm bình thường, HR tự quyết định. */
export const isSuspected = (reason?: string | null) => !!reason?.startsWith("suspected injection");

/** Dòng cảnh báo dưới câu trả lời bị bộ lọc đánh dấu. */
export function AnswerFlag({ reason }: { reason?: string | null }) {
  return isSuspected(reason)
    ? <p className="text-amber-light">Cần HR xem lại: {flagReason(reason)}. Câu này vẫn được chấm bình thường.</p>
    : <p className="font-medium text-danger-light">Bị gắn cờ: {flagReason(reason)}</p>;
}

/** Lý do gắn cờ do bộ lọc ghi bằng tiếng Anh; phần sau dấu hai chấm là câu khớp trong lời ứng viên. */
export function flagReason(reason?: string | null) {
  if (!reason) return "câu trả lời bất thường";
  if (reason === "empty answer") return "bỏ trống câu trả lời";
  if (reason === "matched evasion pattern") return "né tránh câu hỏi";
  if (reason === "llm verdict") return "LLM đánh giá là bất thường";
  return reason.replace(/^suspected injection:?\s*/, "AI nghi có lệnh dành cho AI. ").replace(/\.$/, "")
    .replace(/^matched injection pattern:?\s*/, "chèn lệnh cho AI ")
    .replace(/^matched gaming pattern:?\s*/, "xin điểm hoặc tìm cách lách chấm điểm ").trim();
}

type Mix = { s_cv?: number | null; s_interview?: number | null; alpha?: number | null; beta?: number | null };

/** Điểm tổng tách thành phần đóng góp của CV (xanh) và phỏng vấn (cam) trên thang 0–1. */
export function ScoreMix({ s_cv, s_interview, alpha, beta, tall }: Mix & { tall?: boolean }) {
  const cv = (s_cv ?? 0) * (alpha ?? 0), iv = (s_interview ?? 0) * (beta ?? 0);
  return (
    <div role="img" aria-label={`CV đóng góp ${cv.toFixed(3)}, phỏng vấn đóng góp ${iv.toFixed(3)}, thang 0 đến 1`}
      className={`flex w-full overflow-hidden rounded-full bg-edge ${tall ? "h-4" : "h-2"}`}>
      <span className="bg-accent" style={{ width: `${cv * 100}%` }} />
      <span className="bg-amber" style={{ width: `${iv * 100}%` }} />
    </div>
  );
}

export function MixLegend() {
  return (
    <span className="flex items-center gap-4 text-xs text-slate-400">
      <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-accent" />CV</span>
      <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-amber" />Phỏng vấn</span>
    </span>
  );
}

export function Field({ label, hint, className = "", children }: { label: string; hint?: string; className?: string; children: React.ReactNode }) {
  return (
    <label className={`block space-y-1 ${className}`}>
      <span className="font-medium text-slate-300">{label}</span>
      {hint && <span className="block text-xs text-slate-400">{hint}</span>}
      {children}
    </label>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (!ref.current?.open) ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} aria-label={title} onClose={onClose} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
      className="m-auto max-h-[90vh] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-lg border border-edge bg-panel p-0 text-slate-200 backdrop:bg-black/50">
      <div className="space-y-5 p-6">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-lg font-semibold text-strong">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Đóng" className="text-2xl leading-none text-slate-400 hover:text-strong">×</button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
