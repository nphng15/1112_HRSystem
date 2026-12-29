"use client";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { getDemo, switchDemoRole, type DemoRole } from "@/lib/api";

const ROLES: Array<[DemoRole, string]> = [["admin", "Admin"], ["hr", "HR"], ["candidate", "Ứng viên"]];

/** Thanh đổi vai trò khi trình bày; chỉ hiện nếu backend chạy với HR_DEMO=1. */
export default function DemoBar({ role }: { role?: "admin" | "hr" }) {
  const path = usePathname();
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { getDemo().then((d) => setEnabled(d.enabled)).catch(() => {}); }, []);
  if (!enabled) return null;

  const inRoom = path.startsWith("/phong-van/");
  const active: DemoRole | undefined = inRoom ? "candidate" : role;

  async function choose(next: DemoRole) {
    setBusy(true);
    setError("");
    try {
      const { path: room } = await switchDemoRole(next);
      // Admin <-> HR giữ nguyên trang để thấy ngay khác biệt về quyền.
      window.location.href = room || (inRoom || path === "/login" ? "/interviews" : path);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không đổi được vai trò.");
      setBusy(false);
    }
  }

  return (
    <div role="group" aria-label="Chế độ demo"
      className="shrink-0 flex flex-wrap items-center justify-center gap-2 border-b border-edge bg-panel px-4 py-1.5 text-xs text-slate-300">
      <span className="hidden sm:inline">Bản demo, xem với vai trò</span>
      {ROLES.map(([id, label]) => (
        <button key={id} disabled={busy} aria-pressed={active === id} onClick={() => active !== id && choose(id)}
          className={`rounded px-3 py-1 font-medium ${active === id ? "bg-accent text-white" : "hover:bg-panelLight"}`}>
          {label}
        </button>
      ))}
      {error && <span role="alert" className="text-danger-light">{error}</span>}
    </div>
  );
}
