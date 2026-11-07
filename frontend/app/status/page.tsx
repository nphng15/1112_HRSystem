"use client";
import { useEffect, useState } from "react";
import { getStatus } from "@/lib/api";

export default function StatusPage() {
  const [s, setS] = useState<any>(null);
  const [err, setErr] = useState("");
  const [lastCheck, setLastCheck] = useState<string>("");

  useEffect(() => {
    function fetchStatus() {
      getStatus()
        .then((data) => {
          setS(data);
          setLastCheck(new Date().toLocaleTimeString());
        })
        .catch((e) => setErr(e.message));
    }

    fetchStatus();
    const t = setInterval(fetchStatus, 5000);
    return () => clearInterval(t);
  }, []);

  if (err) {
    return (
      <div className="p-8 text-center text-xs text-danger-light">
        Lỗi kết nối API Gateway: {err}
      </div>
    );
  }

  if (!s) {
    return (
      <div className="flex items-center justify-center h-full p-8 text-xs text-slate-500 gap-2">
        <svg className="w-4 h-4 animate-spin text-accent-light" viewBox="0 0 24 24" fill="none">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
        </svg>
        Đang thăm dò sức khỏe hệ thống…
      </div>
    );
  }

  return (
    <div className="p-8 w-full space-y-7">
      {/* Header */}
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-edge">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
            System Telemetry & Health
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Giám sát thời gian thực độ trễ mạng, các dịch vụ AI và số lượng bản ghi cơ sở dữ liệu
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="badge bg-ink border border-edge text-slate-400 font-mono text-[10px]">
            Cập nhật tự động 5s
          </span>
          {lastCheck && (
            <span className="text-[11px] font-mono text-slate-500">
              {lastCheck}
            </span>
          )}
        </div>
      </header>

      {/* Trạng thái tổng thể Banner */}
      <div
        className={`rounded-lg border p-4 flex items-center justify-between transition-colors ${
          s.ok
            ? "border-teal/30 bg-teal-muted text-teal-light"
            : "border-danger/30 bg-danger-muted text-danger-light"
        }`}
      >
        <div className="flex items-center gap-3">
          <span
            className={`h-3 w-3 rounded-full ${
              s.ok ? "bg-teal-light animate-pulse" : "bg-danger"
            }`}
          />
          <div>
            <div className="text-xs font-semibold text-white">
              {s.ok
                ? "Hệ thống đang hoạt động tối ưu"
                : "Phát hiện dịch vụ gặp sự cố hoặc ngoại tuyến"}
            </div>
            <div className="text-[11px] opacity-80">
              Kiến trúc Microservices · Phiên bản v{s.version}
            </div>
          </div>
        </div>

        <span className="font-mono text-xs px-2.5 py-1 rounded bg-ink/40 border border-current">
          {s.sessions_ram} sessions in RAM
        </span>
      </div>

      {/* Danh sách Services & Latency */}
      <section className="rounded-lg border border-edge bg-panel overflow-hidden shadow-sm">
        <div className="px-5 py-3 border-b border-edge flex items-center justify-between bg-ink/30">
          <span className="text-xs font-semibold text-white">Trạng thái các Dịch vụ Cốt lõi</span>
          <span className="text-[10px] font-mono text-slate-400">LATENCY / STATUS</span>
        </div>

        <div className="divide-y divide-edge">
          {s.services.map((sv: any) => (
            <div
              key={sv.name}
              className="px-5 py-3.5 flex items-center justify-between hover:bg-panelLight/20 transition-colors"
            >
              <div className="flex items-center gap-3">
                <span
                  className={`h-2.5 w-2.5 rounded-full shrink-0 ${
                    sv.ok ? "bg-teal-light" : "bg-danger"
                  }`}
                />
                <div>
                  <div className="text-xs font-semibold text-white capitalize">
                    {sv.name === "database"
                      ? "Cơ sở dữ liệu SQLite / WAL"
                      : sv.name === "embedder"
                      ? "Sentence-BERT Embedder"
                      : sv.name === "llm"
                      ? "Large Language Model Engine"
                      : sv.name === "vector_store"
                      ? "ChromaDB / Vector Index"
                      : sv.name === "stt"
                      ? "Faster-Whisper Speech-to-Text"
                      : sv.name}
                  </div>
                  <div className="text-[11px] text-slate-400 font-mono mt-0.5">
                    {sv.backend || sv.provider || "Standard"}
                    {sv.model ? ` · ${sv.model}` : ""}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span
                  className={`badge font-mono text-[10px] border ${
                    sv.ok
                      ? "bg-teal/15 text-teal-light border-teal/30"
                      : "bg-danger/15 text-danger-light border-danger/30"
                  }`}
                >
                  {sv.ok ? "HEALTHY" : "DOWN"}
                </span>

                <span className="text-xs font-mono text-slate-300 w-16 text-right">
                  {sv.ms} ms
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Bảng tổng hợp số lượng bản ghi CSDL */}
      <section className="rounded-lg border border-edge bg-panel p-5 space-y-4 shadow-sm">
        <div className="flex items-center justify-between pb-2 border-b border-edge">
          <span className="text-xs font-semibold text-white">
            Thống kê Bản ghi Cơ sở Dữ liệu (Database Tables)
          </span>
          <span className="text-[10px] font-mono text-slate-400">SQLITE STORAGE</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {Object.entries(s.counts).map(([table, count]) => (
            <div
              key={table}
              className="rounded-md bg-ink/70 border border-edge/60 p-3 flex flex-col justify-between"
            >
              <span className="text-[10px] font-mono text-slate-400 uppercase truncate" title={table}>
                {table.replace(/_/g, " ")}
              </span>
              <span className="text-xl font-bold font-mono text-white mt-1">
                {String(count)}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
