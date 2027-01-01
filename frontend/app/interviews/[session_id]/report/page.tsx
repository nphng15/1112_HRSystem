"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  getConfidence, type VideoScore, getEvaluation, getFusion, overrideScore, getExportMd, getAudioUrl,
  getVideos, getVideoUrl, type SessionVideos,
} from "@/lib/api";
import type { Transcript, Evaluation, FusionResult, Explainability, InterviewSession, AnswerSignal } from "@/lib/types";
import { Field, Loading, Modal, Notice, PageHeader, ScoreMix, AnswerFlag, isSuspected, personName, score } from "@/components/ui";

const ACTIONS: Record<string, string> = {
  contact_submitted: "Ứng viên gửi thông tin liên hệ", contact_reviewed: "Đối chiếu thông tin liên hệ",
  start_interview: "Tạo phiên", create_link: "Tạo liên kết", revoke_link: "Thu hồi liên kết", anti_cheat: "Đánh dấu cách nhập bất thường",
  run_fusion: "Tính điểm tổng", override_score: "Sửa điểm",
};

/** Ghi chú do bộ chấm theo luật để lại; ghi chú của LLM giữ nguyên. */
function answerNote(text: string) {
  const rule = text.match(/^heuristic.*: (\d+) words, (\d+) jd-skill hits$/);
  if (rule) return `${rule[1]} từ · ${rule[2]} kỹ năng liên quan · Chấm theo quy tắc`;
  if (text === "empty answer") return "Câu trả lời trống: 0 điểm.";
  if (text.startsWith("evaluation_unavailable")) return "Chưa thể chấm điểm do phản hồi của mô hình không hợp lệ.";
  return text;
}

const percent = (x: number) => `${Math.round(x * 100)}%`;

export default function ReportPage() {
  const { session_id } = useParams<{ session_id: string }>();
  const [data, setData] = useState<{
    session: InterviewSession;
    transcript: Transcript[];
    evaluations: Evaluation[];
    fusion: FusionResult | null;
    audit: any[];
    signals?: AnswerSignal[];
  } | null>(null);
  const [explain, setExplain] = useState<Explainability | null>(null);
  const [err, setErr] = useState("");
  const [editing, setEditing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [confidence, setConfidence] = useState<Record<string, VideoScore>>({});
  const [videos, setVideos] = useState<SessionVideos | null>(null);

  useEffect(() => {
    let active = true;
    let timer: number;
    async function update() {
      try {
        const rows = await getConfidence(session_id);
        if (!active) return;
        setConfidence(Object.fromEntries(rows.map(row => [row.transcript_id, row])));
        if (rows.some(row => row.status === "pending")) timer = window.setTimeout(update, 3000);
      } catch {
        // Giữ kết quả đang có: chấm sau phỏng vấn mất vài phút, một lần lỗi mạng là bình thường.
        if (active) timer = window.setTimeout(update, 10000);
      }
    }
    update();
    return () => { active = false; window.clearTimeout(timer); };
  }, [session_id]);

  useEffect(() => {
    if (!session_id) return;
    Promise.all([getEvaluation(session_id), getFusion(session_id).catch(() => null)])
      .then(([ev, fu]) => {
        setData(ev);
        if (fu) setExplain(fu.explain);
      })
      .catch((e) => setErr(e.message));
    getVideos(session_id).then(setVideos).catch(() => {}); // thiếu video thì báo cáo vẫn dùng được
  }, [session_id]);

  async function handleExport() {
    setExporting(true);
    try {
      const url = URL.createObjectURL(new Blob([await getExportMd(session_id)], { type: "text/markdown;charset=utf-8" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `report-session-${session_id.slice(0, 8)}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setExporting(false);
    }
  }

  if (!data) return err ? <div className="page"><Notice error>{err}</Notice></div> : <Loading>Đang mở báo cáo…</Loading>;

  const f = data.fusion;
  const skills = explain?.evidence.cv_skills || [];
  const parts = explain?.screening_breakdown;
  const evaluations = new Map(data.evaluations.filter((e) => e.transcript_id).map((e) => [e.transcript_id!, e]));
  const signals = new Map((data.signals || []).map((s) => [s.transcript_id, s]));
  const deadlines = new Map((videos?.videos || []).map((v) => [v.transcript_id, v.expires_at]));
  const flagged = data.transcript.filter((t) => t.injection_flag).length;

  return (
    <div className="page">
      <PageHeader title={personName(data.session)} note={data.session.job_title}>
        <Link href="/interviews" className="btn-ghost">Về danh sách</Link>
        <button onClick={handleExport} disabled={exporting} className="btn-ghost">{exporting ? "Đang tải…" : "Tải báo cáo (.md)"}</button>
        {f && <button onClick={() => setEditing(true)} className="btn-primary">Sửa điểm</button>}
      </PageHeader>

      {err && <Notice error onClose={() => setErr("")}>{err}</Notice>}
      {f?.is_discrepancy_flag && (
        <Notice error>Điểm CV và điểm phỏng vấn lệch {f.delta_pct}%. Ngưỡng cảnh báo: 35%.</Notice>
      )}
      {flagged > 0 && <Notice error>{flagged} câu trả lời cần xem xét.</Notice>}

      {editing && (
        <Override sessionId={session_id} fusion={f!} onClose={() => setEditing(false)} onSaved={(fusion) => {
          setData((d) => d && { ...d, fusion });
          setEditing(false);
          getEvaluation(session_id).then(setData).catch(() => {}); // lấy lại nhật ký thao tác
        }} />
      )}

      <section className="card report-score p-6">
          {f ? <>
            <h2 className="text-slate-400">Điểm tổng</h2>
            <p className="mt-1 text-5xl font-semibold tabular-nums text-strong">{score(f.hr_override_score ?? f.s_final)}</p>
            {f.hr_override_score != null && (
              <p className="mt-2 text-amber-light">
                {f.hr_overridden_by || "HR"} đã sửa. Điểm tổng AI chấm: {score(f.s_final)}.{f.hr_override_reason && ` Lý do: ${f.hr_override_reason}`}
              </p>
            )}
            <div className="mt-6"><ScoreMix {...f} s_cv={f.hr_s_cv ?? f.s_cv} s_interview={f.hr_s_interview ?? f.s_interview} tall /></div>
            <dl className="mt-3 grid gap-3 sm:grid-cols-2">
              {([["CV", "bg-accent", f.hr_s_cv ?? f.s_cv, f.alpha, f.hr_s_cv != null && f.s_cv, f.hr_cv_reason],
                ["Phỏng vấn", "bg-amber", f.hr_s_interview ?? f.s_interview, f.beta, f.hr_s_interview != null && f.s_interview, f.hr_interview_reason]] as const).map(([label, color, value, weight, ai, why]) => (
                <div key={label}>
                  <dt className="flex items-center gap-2 text-slate-400"><i className={`h-2.5 w-2.5 rounded-sm ${color}`} />{label}</dt>
                  <dd className="tabular-nums"><b className="text-base font-semibold text-strong">{score(value)}</b> × {percent(weight)} = {score(value * weight)}</dd>
                  {ai !== false && <dd className="text-xs text-amber-light">HR sửa, AI chấm {score(ai)}.{why && ` Lý do: ${why}`}</dd>}
                </div>
              ))}
            </dl>
          </> : <p className="text-slate-400">Chưa có điểm tổng. Điểm được tính khi ứng viên trả lời xong câu cuối.</p>}
      </section>

      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-strong">Câu hỏi và trả lời</h2>
          {videos?.days && videos.videos.length === 0 && data.transcript.some((t) => t.speaker === "candidate") && (
            <p className="mt-1 text-slate-400">Video đã hết thời hạn lưu {videos.days} ngày.</p>
          )}
        </div>
        {data.transcript.length === 0 && <p className="card p-10 text-center text-slate-400">Ứng viên chưa trả lời câu nào.</p>}
        <ol className="card divide-y divide-edge overflow-hidden">
          {data.transcript.map((t) => t.speaker === "agent" ? (
            <li key={t.transcript_id} className="bg-panelLight border-l-4 border-l-accent px-5 py-4 font-medium text-strong">
              <span className="sr-only">Câu hỏi: </span><span className="whitespace-pre-wrap">{t.content}</span>
            </li>
          ) : (
            <li key={t.transcript_id} className="grid gap-x-8 gap-y-4 px-5 py-5 lg:grid-cols-[minmax(0,1fr)_17rem]">
              <div className="space-y-3">
                <p className="max-w-prose whitespace-pre-wrap break-words leading-relaxed">{t.content || <i className="text-slate-400">
                  {signals.get(t.transcript_id)?.silence_seconds != null ? "Có tiếng nhưng không chép được lời." : "Không có câu trả lời."}
                </i>}</p>
                {t.raw_content && (
                  <details className="max-w-prose text-slate-400">
                    <summary className="cursor-pointer text-xs">Bản chép lời gốc</summary>
                    <p className="mt-1 whitespace-pre-wrap break-words leading-relaxed">{t.raw_content}</p>
                  </details>
                )}
                {t.injection_flag && <AnswerFlag reason={t.injection_reason} />}
                {deadlines.has(t.transcript_id) && (
                  <figure className="max-w-sm">
                    <video controls playsInline preload="metadata" src={getVideoUrl(session_id, t.transcript_id)}
                      aria-label="Video câu trả lời" className="aspect-[4/3] w-full rounded-lg bg-black" />
                    <figcaption className="mt-1 text-xs text-slate-400">
                      Tự xóa ngày {new Date(deadlines.get(t.transcript_id)! * 1000).toLocaleDateString("vi-VN")}
                    </figcaption>
                  </figure>
                )}
                {t.audio_id && <audio controls preload="metadata" src={getAudioUrl(t.audio_id)} className="h-9 w-full max-w-sm" />}
              </div>
              <TurnScore flagged={t.injection_flag && !isSuspected(t.injection_reason)} evaluation={evaluations.get(t.transcript_id)} confidence={confidence[t.transcript_id]} signal={signals.get(t.transcript_id)} />
            </li>
          ))}
        </ol>
      </section>

      {explain && (
        <section className="card space-y-4 p-6">
          <h2 className="text-lg font-semibold text-strong">Cơ sở chấm CV</h2>
          {skills.length > 0 ? (
            <ul className="flex flex-wrap gap-2">
              {skills.slice(0, 20).map((s, i) => (
                <li key={i} className="badge bg-accent-muted text-accent-light">
                  {s.jd_skill}{s.cv_skill.toLowerCase() !== s.jd_skill.toLowerCase() && ` (CV ghi: ${s.cv_skill})`} {percent(s.similarity)}
                </li>
              ))}
            </ul>
          ) : <p className="text-slate-400">Chưa tìm thấy kỹ năng phù hợp trong kết quả đối chiếu CV.</p>}
          {parts && (
            <dl className="flex flex-wrap gap-x-8 gap-y-3 border-t border-edge pt-4">
              {([["Hạng CV", parts.rank ?? "–"], ["Nội dung (SBERT)", score(parts.s_cv_sbert)], ["Kỹ năng (Greedy)", score(parts.s_cv_greedy)],
                ["TF-IDF", score(parts.s_cv_tfidf)], ["Từ khóa", score(parts.s_cv_keyword)]] as const).map(([label, value]) => (
                <div key={label}><dt className="text-xs text-slate-400">{label}</dt><dd className="font-medium tabular-nums text-strong">{value}</dd></div>
              ))}
            </dl>
          )}
          <details className="text-slate-300">
            <summary className="link">Cách tính điểm</summary>
            <p className="mt-2 max-w-prose leading-relaxed">{explain.rationale}</p>
          </details>
        </section>
      )}

      {data.audit?.length > 0 && (
        <details className="card p-6">
          <summary className="font-medium text-strong">Nhật ký thao tác ({data.audit.length})</summary>
          <ul className="mt-4 space-y-2 text-xs">
            {data.audit.map((a, i) => (
              <li key={i} className="grid gap-x-4 sm:grid-cols-[10rem_7rem_minmax(0,1fr)]">
                <span className="tabular-nums text-slate-400">{a.created_at}</span>
                <span>{a.actor}</span>
                <span className="break-words"><b className="font-medium text-strong">{ACTIONS[a.action] ?? a.action}</b> {a.payload && JSON.stringify(a.payload)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function Override({ sessionId, fusion: f, onSaved, onClose }: {
  sessionId: string; fusion: FusionResult; onSaved: (f: FusionResult) => void; onClose: () => void;
}) {
  const [cv, setCv] = useState(f.hr_s_cv?.toString() ?? "");
  const [interview, setInterview] = useState(f.hr_s_interview?.toString() ?? "");
  const [cvReason, setCvReason] = useState(f.hr_cv_reason ?? "");
  const [interviewReason, setInterviewReason] = useState(f.hr_interview_reason ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const num = (v: string) => (v.trim() === "" ? null : parseFloat(v));
  const total = (num(cv) ?? f.s_cv) * f.alpha + (num(interview) ?? f.s_interview) * f.beta;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      onSaved(await overrideScore(sessionId, {
        s_cv: num(cv), s_interview: num(interview), cv_reason: cvReason, interview_reason: interviewReason,
      }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Không lưu được điểm.");
      setBusy(false);
    }
  }

  return (
    <Modal title="Sửa điểm" onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        {err && <Notice error>{err}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          {([["CV", cv, setCv, f.s_cv, cvReason, setCvReason],
            ["phỏng vấn", interview, setInterview, f.s_interview, interviewReason, setInterviewReason]] as const).map(([label, value, set, ai, why, setWhy]) => (
            <div key={label} className="space-y-3">
              <Field label={`Điểm ${label}`} hint={`AI chấm ${score(ai)}`}>
                <input className="inp" type="number" step="any" min="0" max="1" value={value} onChange={(e) => set(e.target.value)} />
              </Field>
              <Field label={`Lý do sửa điểm ${label}`}>
                <textarea className="inp" rows={4} required={num(value) != null} disabled={num(value) == null} value={why} onChange={(e) => setWhy(e.target.value)} />
              </Field>
            </div>
          ))}
        </div>
        <p>Điểm tổng tính lại: <b className="tabular-nums text-strong">{score(total)}</b></p>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="btn-ghost">Hủy</button>
          <button disabled={busy || (num(cv) == null && num(interview) == null)} className="btn-primary">{busy ? "Đang lưu…" : "Lưu điểm"}</button>
        </div>
      </form>
    </Modal>
  );
}

function TurnScore({ evaluation: e, confidence, flagged, signal }: {
  flagged: boolean; evaluation?: Evaluation; confidence?: VideoScore; signal?: AnswerSignal;
}) {
  return (
    <div className="space-y-3">
      {e && <>
        <p className="text-slate-400">Điểm nội dung <b className="ml-1 text-base font-semibold tabular-nums text-strong">{score(e.s_interview)}</b></p>
        {e.relevance != null && (
          <dl className="space-y-1.5 text-xs text-slate-400">
            {([["Liên quan", e.relevance], ["Đầy đủ", e.completeness], ["Mạch lạc", e.coherence], ["Chính xác", e.accuracy]] as const).map(([label, value]) => (
              <div key={label} className="grid grid-cols-[4.5rem_1fr_2rem] items-center gap-2">
                <dt>{label}</dt>
                <dd className="contents">
                  <span className="h-1.5 overflow-hidden rounded-full bg-edge" aria-hidden="true">
                    <span className="block h-full bg-amber" style={{ width: percent(value ?? 0) }} />
                  </span>
                  <span className="text-right tabular-nums text-strong">{value?.toFixed(2) ?? "–"}</span>
                </dd>
              </div>
            ))}
          </dl>
        )}
        {e.rationale && !flagged && <p className="break-words text-xs text-slate-400">{answerNote(String(e.rationale))}</p>}
      </>}
      {confidence && (
        <p className="border-t border-edge pt-3 text-xs text-slate-300">Độ tự tin: {confidenceLabel(confidence)}</p>
      )}
      {signal && (
        <p className="border-t border-edge pt-3 text-xs text-slate-300">
          {[signal.silence_seconds != null && `Thời gian trước khi nói: ${Math.round(signal.silence_seconds)} giây`,
            `Rời cửa sổ phỏng vấn: ${signal.away} lần`,
            signal.restarts > 0 && "Ghi lại: 1 lần"].filter(Boolean).join(" · ")}
        </p>
      )}
    </div>
  );
}

function confidenceLabel(row: VideoScore) {
  if (row.status === "pending") return "Đang chờ chấm sau phỏng vấn…";
  if (row.status !== "ready" || row.score == null) return "Không có kết quả";
  return row.score >= 1.5 ? "Cao" : "Thấp";
}
