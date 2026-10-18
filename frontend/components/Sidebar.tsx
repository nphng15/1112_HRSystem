"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";
import type { Health } from "@/lib/types";

const NAV = [
  { href: "/", label: "Dashboard" },
  { href: "/jobs", label: "Jobs & Screening" },
  { href: "/interviews", label: "Interviews" },
  { href: "/test", label: "Test Mode" },
  { href: "/status", label: "Status" },
  { href: "/settings", label: "Settings" },
];

export default function Sidebar() {
  const path = usePathname();
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  const backendUp = health?.ok === true;

  return (
    <aside className="w-56 shrink-0 border-r border-edge bg-panel flex flex-col">
      <div className="px-4 py-5 border-b border-edge">
        <div className="text-lg font-bold text-white">HR System</div>
        <div className="text-xs text-slate-400 mt-0.5">Smart Recruitment</div>
      </div>

      <nav className="flex-1 p-2 space-y-1">
        {NAV.map((n) => {
          const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
          return (
            <Link key={n.href} href={n.href}
              className={`block rounded-md px-3 py-2 text-sm transition-colors ${
                active ? "bg-accent/15 text-accent font-medium"
                       : "text-slate-300 hover:bg-edge/60"}`}>
              {n.label}
            </Link>
          );
        })}
      </nav>

      <div className="p-3 border-t border-edge text-[11px] space-y-1">
        <div className="flex items-center gap-1.5">
          <span className={`h-2 w-2 rounded-full ${backendUp ? "bg-emerald-400" : "bg-danger"}`} />
          <span className="text-slate-400">API {backendUp ? "online" : "offline"}</span>
        </div>
        {health && (
          <div className="text-slate-500 space-y-0.5">
            <div>emb: <span className="text-slate-400">{health.embedder}</span></div>
            <div>llm: <span className="text-slate-400">{health.llm}</span></div>
            <div>stt: <span className="text-slate-400">{health.stt}</span></div>
          </div>
        )}
      </div>
    </aside>
  );
}
