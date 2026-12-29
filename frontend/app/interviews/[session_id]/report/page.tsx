"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  getConfidence,
  type VideoScore,
  getEvaluation,
  getFusion,
  overrideScore,
  getExportMd,
  getAudioUrl,
} from "@/lib/api";
import type {
  Transcript,
  Evaluation,
  FusionResult,
  Explainability,
} from "@/lib/types";
import ScoreBar from "@/components/ScoreBar";

export default function ReportPage() {
  const { session_id } = useParams<{ session_id: string }>();
  const [data, setData] = useState<{
    session: any;
    transcript: Transcript[];
    evaluations: Evaluation[];
    fusion: FusionResult | null;
    audit: any[];
  } | null>(null);
  const [explain, setExplain] = useState<Explainability | null>(null);
  const [err, setErr] = useState("");
  const [oScore, setOScore] = useState("");
  const [oReason, setOReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [confidence, setConfidence] = useState<Record<string, VideoScore>>({});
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
    Promise.all([
      getEvaluation(session_id),
      getFusion(session_id).catch(() => null),
    ])
      .then(([ev, fu]) => {
        setData(ev);
        if (fu) setExplain(fu.explain);
      })
      .catch((e) => setErr(e.message));
  }, [session_id]);

  async function doOverride(e: React.FormEvent) {
    e.preventDefault();
    const s = parseFloat(oScore);
    if (isNaN(s) || s < 0 || s > 1) {
      setErr("Điểm số ghi đè phải là số thực trong khoảng [0.0, 1.0]");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      const f = await overrideScore(
        session_id,
        s,
        oReason || "HR can thiệp đánh giá trực tiếp",
        "hr:evaluator"
      );
      setData((d) => (d ? { ...d, fusion: f } : d));
      setOScore("");
      setOReason("");
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleExport() {
    setExporting(true);
    try {
      const md = await getExportMd(session_id);
      const b = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const u = URL.createObjectURL(b);
      const a = document.createElement("a");
      a.href = u;
      a.download = `report-session-${session_id.slice(0, 8)}.md`;
      a.click();
      URL.revokeObjectURL(u);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setExporting(false);
    }
  }

  if (err && !data) {
    return (
      <div className="p-8 text-center text-xs text-danger-light">
        Đã xảy ra lỗi: {err}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="flex items-center justify-center h-full p-8 text-xs text-slate-500 gap-2">
        <svg className="w-4 h-4 animate-spin text-accent-light" viewBox="0 0 24 24" fill="none">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
        </svg>
        Đang tổng hợp báo cáo đánh giá và bằng chứng giải trình…
      </div>
    );
  }

  const f = data.fusion;
  const effective = f ? f.hr_override_score ?? f.s_final : null;
  const transcriptById = new Map(
    (data.transcript || []).map((t) => [t.transcript_id, t])
  );
  let turnEvalCounter = 0;

  return (
    <div className="p-8 w-full space-y-7">
      {/* Header */}
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-edge">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
              Evaluation & Explainability Report
            </h1>
            <span className="badge bg-teal-muted text-teal-light border border-teal/30 font-mono text-[10px]">
              AUDITED
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            {data.session.full_name || "Ứng viên"} · {data.session.job_title || "Vị trí tuyển dụng"} · Phiên #{session_id.slice(0, 8)}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={handleExport}
            disabled={exporting}
            className="btn-ghost text-xs"
          >
            <svg className="w-3.5 h-3.5 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            {exporting ? "Đang xuất…" : "Xuất Báo cáo (.md)"}
          </button>
          <Link href={`/interviews/${session_id}`} className="btn-primary text-xs">
            Trở lại phòng vấn đáp
          </Link>
        </div>
      </header>

      {err && (
        <div className="rounded-md border border-danger/40 bg-danger/10 px-4 py-3 text-xs text-danger-light flex items-center justify-between">
          <span>{err}</span>
          <button onClick={() => setErr("")} className="text-slate-400 hover:text-white">
            ✕
          </button>
        </div>
      )}

      {/* Grid: 2 Cột Fusion Scores & HR Override */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Fusion Score Card */}
        <section className="rounded-lg border border-edge bg-panel p-5 space-y-3.5 shadow-sm">
          <div className="flex items-center justify-between pb-2 border-b border-edge">
            <span className="text-xs font-semibold text-white">Kết quả Dung hợp Điểm số Tuyển dụng</span>
            <span className="font-mono text-[10px] text-slate-400">
              S_Final = α·S_CV + β·S_Int
            </span>
          </div>

          {f ? (
            <div className="space-y-2.5">
              <ScoreBar label="S_CV (Điểm Hồ sơ)" value={f.s_cv} />
              <ScoreBar label="S_Interview (Vấn đáp)" value={f.s_interview} />
              <ScoreBar
                label="S_Final (Tổng kết)"
                value={effective ?? f.s_final}
                bold
                variant={f.hr_override_score != null ? "amber" : "teal"}
              />

              <div className="pt-2 border-t border-edge/60 flex items-center justify-between text-[11px] font-mono text-slate-400">
                <span>Trọng số: α={f.alpha} / β={f.beta}</span>
                <span>
                  Độ lệch:{" "}
                  <b className={f.is_discrepancy_flag ? "text-danger-light" : "text-slate-300"}>
                    Δ={f.delta_pct}%
                  </b>
                </span>
              </div>

              {f.is_discrepancy_flag && (
                <div className="rounded bg-danger-muted border border-danger/40 p-2.5 text-[11px] text-danger-light flex items-start gap-2">
                  <span className="h-2 w-2 rounded-full bg-danger animate-pulse shrink-0 mt-0.5" />
                  <div>
                    <b>CẢNH BÁO BẪY LỆCH PHA (DISCREPANCY TRAP):</b> Độ lệch giữa năng lực hồ sơ và kết quả vấn đáp đạt {f.delta_pct}% (vượt ngưỡng an toàn 35%). Đề xuất HR kiểm định lại transcript bên dưới.
                  </div>
                </div>
              )}

              {f.hr_override_score != null && (
                <div className="rounded bg-amber-muted border border-amber/40 p-2 text-[11px] text-amber-light">
                  Điểm đã được can thiệp ghi đè bởi <b>{f.hr_overridden_by || "HR"}</b>:{" "}
                  <b>{f.hr_override_score}</b> (Lý do: {f.hr_override_reason || "Không ghi chú"})
                </div>
              )}
            </div>
          ) : (
            <div className="p-6 text-center text-xs text-slate-500">
              Chưa có dữ liệu dung hợp điểm. Hãy quay lại phòng phỏng vấn để hoàn tất phiên.
            </div>
          )}
        </section>

        {/* HR Override Box */}
        <section className="rounded-lg border border-edge bg-panel p-5 space-y-3.5 shadow-sm">
          <div className="flex items-center justify-between pb-2 border-b border-edge">
            <span className="text-xs font-semibold text-white">HR Can thiệp Ghi đè Điểm (Override)</span>
            <span className="badge bg-amber-muted text-amber-light border border-amber/30 text-[10px]">
              AUDITED ACTION
            </span>
          </div>

          <p className="text-[11px] text-slate-400">
            Khi phát hiện ứng viên có bất thường hoặc AI đánh giá chưa bao quát hết bối cảnh, HR có toàn quyền ghi đè điểm số cuối cùng. Mọi thay đổi sẽ được lưu vết công khai.
          </p>

          <form onSubmit={doOverride} className="space-y-3 pt-1">
            <div className="flex gap-3">
              <div className="w-28 space-y-1">
                <label className="text-[10px] text-slate-400 font-medium">Điểm mới [0..1]</label>
                <input
                  className="inp text-xs font-mono"
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  placeholder="0.85"
                  value={oScore}
                  onChange={(e) => setOScore(e.target.value)}
                  required
                />
              </div>

              <div className="flex-1 space-y-1">
                <label className="text-[10px] text-slate-400 font-medium">Lý do điều chỉnh</label>
                <input
                  className="inp text-xs"
                  placeholder="Ví dụ: Ứng viên giải thích xuất sắc câu hỏi tình huống…"
                  value={oReason}
                  onChange={(e) => setOReason(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-1">
              <span className="text-[10px] text-slate-500">
                Ghi vào `fusion_results` & `audit_logs`
              </span>
              <button
                type="submit"
                disabled={busy || !f || !oScore}
                className="btn-primary text-xs"
              >
                {busy ? "Đang lưu…" : "Xác nhận Ghi đè Điểm"}
              </button>
            </div>
          </form>
        </section>
      </div>

      {/* Thẻ Bằng chứng Giải trình (Explainability Evidence) */}
      {explain && (
        <section className="rounded-lg border border-edge bg-panel p-5 space-y-4 shadow-sm">
          <div className="flex items-center justify-between pb-2 border-b border-edge">
            <div>
              <span className="text-xs font-semibold text-white">Bằng chứng Giải trình (Explainable AI)</span>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Minh bạch hóa cơ sở ra quyết định, triệt tiêu hộp đen
              </p>
            </div>
            <span className="font-mono text-[10px] text-teal-light">JSON EXPLAINABILITY</span>
          </div>

          <div className="bg-ink/50 p-3.5 rounded-md border border-edge/60 text-xs text-slate-300 leading-relaxed">
            {explain.rationale}
          </div>

          {/* Kỹ năng khớp CV <-> JD */}
          {explain.evidence.cv_skills && explain.evidence.cv_skills.length > 0 && (
            <div className="space-y-2 pt-1">
              <span className="text-xs font-medium text-slate-300">
                Cặp Kỹ năng đã đối sánh (CV ↔ JD Skills Matched):
              </span>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2">
                {explain.evidence.cv_skills.slice(0, 12).map((s, idx) => (
                  <div
                    key={idx}
                    className="rounded bg-ink/70 border border-edge/60 p-2 text-[11px] flex items-center justify-between"
                  >
                    <span className="text-slate-300 truncate font-mono">
                      {s.jd_skill} ↔ {s.cv_skill}
                    </span>
                    <span className="font-mono text-teal-light ml-1.5 shrink-0 font-medium">
                      {(s.similarity * 100).toFixed(0)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Phân tách chi tiết bước sàng lọc */}
          {explain.screening_breakdown && (
            <div className="pt-2 border-t border-edge/60 text-[11px] font-mono text-slate-400 flex flex-wrap gap-4">
              <span>Hạng sàng lọc: #{explain.screening_breakdown.rank ?? "—"}</span>
              <span>SBERT Doc: {formatNum(explain.screening_breakdown.s_cv_sbert)}</span>
              <span>Greedy Match: {formatNum(explain.screening_breakdown.s_cv_greedy)}</span>
              <span>TF-IDF Baseline: {formatNum(explain.screening_breakdown.s_cv_tfidf)}</span>
              <span>Keyword ATS: {formatNum(explain.screening_breakdown.s_cv_keyword)}</span>
            </div>
          )}
        </section>
      )}

      {/* Grid: Transcript & Turn-by-Turn Evaluations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Transcript turns */}
        <section className="rounded-lg border border-edge bg-panel overflow-hidden shadow-sm flex flex-col">
          <div className="px-5 py-3 border-b border-edge flex items-center justify-between bg-ink/30">
            <span className="text-xs font-semibold text-white">
              Biên bản Vấn đáp (Transcript — {data.transcript.length} lượt)
            </span>
            <span className="text-[10px] font-mono text-slate-400">CHRONOLOGICAL</span>
          </div>

          <div className="divide-y divide-edge max-h-96 overflow-y-auto">
            {data.transcript.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">Chưa có lượt vấn đáp nào.</div>
            ) : (
              data.transcript.map((t) => (
                <div key={t.transcript_id} className="p-3.5 space-y-1 hover:bg-panelLight/20 transition-colors">
                  <div className="flex items-center justify-between text-[10px] font-mono">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`font-semibold ${
                          t.speaker === "agent" ? "text-accent-light" : "text-teal-light"
                        }`}
                      >
                        {t.speaker === "agent" ? "INTERVIEWER" : "CANDIDATE"}
                      </span>
                      <span className="text-slate-500">#{t.turn_index}</span>
                      {t.audio_id && (
                        <span className="badge bg-teal-muted border border-teal/30 text-teal-light text-[9px]">
                          VOICE
                        </span>
                      )}
                    </div>

                    {t.injection_flag && (
                      <span className="badge bg-danger-muted border border-danger/40 text-danger-light">
                        FLAGGED: {t.injection_reason || "INJECTION"}
                      </span>
                    )}
                  </div>

                  <div
                    className={`text-xs whitespace-pre-wrap leading-relaxed ${
                      t.injection_flag ? "text-danger-light/90" : "text-slate-200"
                    }`}
                  >
                    {t.content}
                  </div>

                  {confidence[t.transcript_id] && (
                    <div className="text-xs text-slate-300">
                      Độ tự tin trong video (thử nghiệm): {confidenceLabel(confidence[t.transcript_id])}
                      <p className="text-slate-400">Chỉ phản ánh biểu hiện trong lượt này. Không tính vào điểm tuyển dụng. Câu trả lời dài thường bị chấm thấp hơn.</p>
                    </div>
                  )}
                  {t.audio_id && (
                    <div className="pt-1.5">
                      <audio
                        controls
                        preload="metadata"
                        src={getAudioUrl(t.audio_id)}
                        className="w-full h-8 max-w-sm"
                      />
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </section>

        {/* Evaluations per turn */}
        <section className="rounded-lg border border-edge bg-panel overflow-hidden shadow-sm flex flex-col">
          <div className="px-5 py-3 border-b border-edge flex items-center justify-between bg-ink/30">
            <span className="text-xs font-semibold text-white">
              Đánh giá Tiêu chí Tác tử (Evaluations — {data.evaluations.length} lượt)
            </span>
            <span className="text-[10px] font-mono text-slate-400">4 CRITERIA</span>
          </div>

          <div className="divide-y divide-edge max-h-96 overflow-y-auto">
            {data.evaluations.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">Chưa có lượt đánh giá nào.</div>
            ) : (
              data.evaluations.map((e) => {
                const matchedTurn = e.transcript_id
                  ? transcriptById.get(e.transcript_id)
                  : undefined;
                if (e.transcript_id) turnEvalCounter += 1;
                const evalOrder = turnEvalCounter;
                return (
                <div key={e.evaluation_id} className="p-3.5 space-y-2 hover:bg-panelLight/20 transition-colors">
                  <div className="flex items-center justify-between gap-2 text-xs font-mono">
                    <div className="flex items-center gap-2 min-w-0">
                      {e.transcript_id ? (
                        <>
                          <span className="badge bg-accent/20 border border-accent/40 text-accent-light text-[10px] font-mono shrink-0">
                            Câu #{evalOrder}
                            {matchedTurn ? ` · Lượt #${matchedTurn.turn_index}` : ""}
                          </span>
                          <span className="text-slate-400 text-[11px] font-sans truncate">
                            Đánh giá theo lượt
                          </span>
                        </>
                      ) : (
                        <span className="badge bg-teal-muted border border-teal/30 text-teal-light text-[10px] font-mono">
                          Tổng kết phiên
                        </span>
                      )}
                    </div>
                    <span className="text-teal-light font-bold shrink-0">
                      S_Int: {e.s_interview != null ? e.s_interview.toFixed(3) : "—"}
                    </span>
                  </div>

                  {matchedTurn?.content && (
                    <div className="text-[11px] text-slate-300 bg-ink/50 border border-edge/40 rounded px-2.5 py-1.5 truncate" title={matchedTurn.content}>
                      <span className="text-slate-500 font-mono mr-1.5">Trả lời:</span>
                      {matchedTurn.content}
                    </div>
                  )}

                  {e.relevance != null && (
                    <div className="grid grid-cols-4 gap-1.5 text-[10px] font-mono text-center">
                      <div className="bg-ink/60 p-1 rounded border border-edge/40">
                        <span className="text-slate-500 block text-[9px]">Liên quan</span>
                        <span className="text-slate-200">{e.relevance.toFixed(2)}</span>
                      </div>
                      <div className="bg-ink/60 p-1 rounded border border-edge/40">
                        <span className="text-slate-500 block text-[9px]">Đầy đủ</span>
                        <span className="text-slate-200">{e.completeness?.toFixed(2) ?? "—"}</span>
                      </div>
                      <div className="bg-ink/60 p-1 rounded border border-edge/40">
                        <span className="text-slate-500 block text-[9px]">Mạch lạc</span>
                        <span className="text-slate-200">{e.coherence?.toFixed(2) ?? "—"}</span>
                      </div>
                      <div className="bg-ink/60 p-1 rounded border border-edge/40">
                        <span className="text-slate-500 block text-[9px]">Chính xác</span>
                        <span className="text-slate-200">{e.accuracy?.toFixed(2) ?? "—"}</span>
                      </div>
                    </div>
                  )}

                  {e.rationale && (
                    <div className="text-[11px] text-slate-400 italic bg-ink/30 p-2 rounded">
                      "{String(e.rationale)}"
                    </div>
                  )}
                </div>
                );
              })
            )}
          </div>
        </section>
      </div>

      {/* Audit Log Card */}
      {data.audit && data.audit.length > 0 && (
        <section className="rounded-lg border border-edge bg-panel overflow-hidden shadow-sm">
          <div className="px-5 py-3 border-b border-edge flex items-center justify-between bg-ink/30">
            <span className="text-xs font-semibold text-white">
              Nhật ký Kiểm định Hệ thống (System Audit Log — {data.audit.length} bản ghi)
            </span>
            <span className="font-mono text-[10px] text-slate-400">IMMUTABLE LOG</span>
          </div>

          <div className="divide-y divide-edge max-h-48 overflow-y-auto">
            {data.audit.map((a, i) => (
              <div
                key={i}
                className="px-5 py-2.5 text-[11px] font-mono text-slate-400 flex items-center justify-between gap-4"
              >
                <div className="flex items-center gap-3">
                  <span className="text-slate-500 text-[10px]">{a.created_at}</span>
                  <span className="badge bg-panelLight border border-edge text-slate-300">
                    {a.actor}
                  </span>
                  <span className="text-slate-200 font-medium">{a.action}</span>
                </div>
                {a.payload && (
                  <span className="text-[10px] text-slate-500 truncate max-w-sm">
                    {JSON.stringify(a.payload)}
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function formatNum(x: any) {
  return x == null ? "—" : Number(x).toFixed(3);
}

function confidenceLabel(row: VideoScore) {
  if (row.status === "pending") return "Đang chờ chấm sau phỏng vấn…";
  if (row.status !== "ready" || row.score == null) return "Không có kết quả";
  const level = row.score >= 1.5 ? "Cao tương đối" : "Thấp tương đối";
  return `${level} (${row.score.toLocaleString("vi-VN")}/3) · chưa xác minh chiều nhãn`;
}
