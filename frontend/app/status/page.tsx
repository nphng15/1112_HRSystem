"use client";
import { useEffect, useState } from "react";
import { getStatus } from "@/lib/api";

export default function StatusPage() {
  const [s, setS] = useState<any>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    getStatus().then(setS).catch((e) => setErr(e.message));
    const t = setInterval(() => getStatus().then(setS).catch(() => {}), 5000);
    return () => clearInterval(t);
  }, []);

  if (err) return <div className="p-8 text-danger">{err}</div>;
  if (!s) return <div className="p-8 text-slate-400">Đang tải…</div>;

  return (
    <div className="p-6 space-y-6 max-w-4xl"><header><h1 className="text-2xl font-bold text-white"> System Status</h1><p className="text-sm text-slate-400">B6 — latency & sức khỏe từng service (auto-refresh 5s)</p></header><div className="flex items-center gap-3"><span className={`h-3 w-3 rounded-full ${s.ok ? "bg-emerald-400": "bg-danger"}`} /><span className="text-sm text-slate-300">{s.ok ? "Hệ thống khỏe": "Có service lỗi"} · v{s.version}
        </span></div>{/* services + latency */}
      <section className="rounded-lg border border-edge bg-panel divide-y divide-edge"><div className="px-4 py-3 font-semibold text-white text-sm">Services</div>{s.services.map((sv: any) => (
          <div key={sv.name} className="px-4 py-3 flex items-center gap-4"><span className={`h-2.5 w-2.5 rounded-full ${sv.ok ? "bg-emerald-400": "bg-danger"}`} /><div className="flex-1"><div className="text-sm text-white capitalize">{sv.name}</div><div className="text-[11px] text-slate-500">{sv.backend || sv.provider || ""}
                {sv.model ? ` · ${sv.model}` : ""}
              </div></div><div className="text-xs font-mono text-slate-400 w-20 text-right">{sv.ms} ms</div></div>))}
      </section>{/* db counts */}
      <section className="rounded-lg border border-edge bg-panel p-4"><div className="font-semibold text-white text-sm mb-3">Database</div><div className="grid grid-cols-4 gap-3">{Object.entries(s.counts).map(([t, n]) => (
            <div key={t} className="rounded bg-ink p-3"><div className="text-[10px] text-slate-500 truncate">{t}</div><div className="text-lg font-bold text-white">{String(n)}</div></div>))}
        </div><div className="text-xs text-slate-500 mt-3">sessions in RAM: {s.sessions_ram}</div></section></div>);
}
