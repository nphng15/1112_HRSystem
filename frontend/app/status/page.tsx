"use client";
import { useEffect, useState } from "react";
import { getStatus } from "@/lib/api";
import { Loading, Notice, PageHeader } from "@/components/ui";

const SERVICES: Record<string, string> = {
  database: "Cơ sở dữ liệu",
  embedder: "Mã hóa văn bản (embedder)",
  llm: "Mô hình ngôn ngữ (LLM)",
  vector_store: "Kho vector",
  stt: "Nhận dạng giọng nói (Whisper)",
};
// Thiếu các dịch vụ này hệ thống vẫn chạy bằng cách thay thế có sẵn.
const OPTIONAL = ["llm", "vector_store"];
const TABLES: Record<string, string> = {
  jobs: "Vị trí", candidates: "Ứng viên", resumes: "CV", screening_results: "Kết quả xếp hạng",
  interview_sessions: "Phiên phỏng vấn", transcripts: "Lượt hội thoại", evaluations: "Lượt chấm điểm",
  fusion_results: "Điểm tổng", audit_logs: "Dòng nhật ký", audio_recordings: "Bản ghi âm",
};

export default function StatusPage() {
  const [s, setS] = useState<any>(null);
  const [err, setErr] = useState("");
  const [at, setAt] = useState("");

  useEffect(() => {
    const update = () => getStatus().then((data) => {
      setS(data);
      setErr("");
      setAt(new Date().toLocaleTimeString("vi-VN"));
    }).catch((e) => setErr(e.message));
    update();
    const t = setInterval(update, 5000);
    return () => clearInterval(t);
  }, []);

  if (!s) return err ? <div className="page"><Notice error>Không kết nối được máy chủ: {err}</Notice></div> : <Loading>Đang kiểm tra các dịch vụ…</Loading>;

  return (
    <div className="page">
      <PageHeader title="Trạng thái hệ thống" note={`Phiên bản ${s.version}. Cập nhật mỗi 5 giây. Lần gần nhất: ${at}.`} />
      {err ? <Notice error>Mất kết nối máy chủ: {err}</Notice>
        : <Notice error={!s.ok}>{s.ok ? "Các dịch vụ chính đang chạy." : "Một số dịch vụ không hoạt động."}</Notice>}

      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-edge px-5 py-4">
          <h2 className="text-base font-semibold text-strong">Dịch vụ</h2>
          <p className="text-slate-300">Phiên phỏng vấn trong RAM: <strong className="tabular-nums">{s.sessions_ram}</strong></p>
        </div>
        <ul className="divide-y divide-edge">
          {s.services.map((sv: any) => (
            <li key={sv.name} className="flex flex-wrap items-center gap-x-5 gap-y-1 px-5 py-3.5">
              <div className="min-w-[12rem] flex-1">
                <p className="font-medium text-strong">{SERVICES[sv.name] || sv.name}</p>
                <p className="break-all text-xs text-slate-400">{[sv.backend || sv.provider, sv.model].filter(Boolean).join(", ")}</p>
              </div>
              <span className={`badge ${sv.ok ? "bg-teal-muted text-teal-light" : OPTIONAL.includes(sv.name) ? "bg-panelLight text-slate-400" : "bg-danger-muted text-danger-light"}`}>
                {sv.ok ? "Đang chạy" : OPTIONAL.includes(sv.name) ? "Không dùng" : "Không hoạt động"}
              </span>
              <span className="w-20 text-right tabular-nums text-slate-400">{sv.ms} ms</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card p-5">
        <h2 className="text-base font-semibold text-strong">Dữ liệu đang lưu</h2>
        <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
          {Object.entries(s.counts).map(([table, count]) => (
            <div key={table} className="flex flex-col-reverse justify-end">
              <dt className="text-xs text-slate-400">{TABLES[table] || table.replace(/_/g, " ")}</dt>
              <dd className="text-xl font-semibold tabular-nums text-strong">{String(count)}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
