"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { changePassword, getHealth, logout } from "@/lib/api";
import { ADMIN_PAGES, useUser } from "@/components/AppShell";
import type { Health } from "@/lib/types";
import ThemeToggle from "@/components/ThemeToggle";

const NAV = [
  {
    href: "/",
    label: "Dashboard",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" />
      </svg>
    ),
  },
  {
    href: "/jobs",
    label: "Jobs & Screening",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M21 13.255A23.931 23.931 0 0112 15c-3.183 0-6.22-.62-9-1.745M16 6V4a2 2 0 00-2-2h-4a2 2 0 00-2 2v2m4 6h.01M5 20h14a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
      </svg>
    ),
  },
  {
    href: "/interviews",
    label: "Interviews",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
      </svg>
    ),
  },
  {
    href: "/users",
    label: "Tài khoản",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M12 11a4 4 0 100-8 4 4 0 000 8zM4 21v-1a6 6 0 016-6h4a6 6 0 016 6v1" />
      </svg>
    ),
  },
  {
    href: "/test",
    label: "Test Studio",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" />
      </svg>
    ),
  },
  {
    href: "/status",
    label: "System Status",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
      </svg>
    ),
  },
  {
    href: "/settings",
    label: "Settings",
    icon: (
      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
      </svg>
    ),
  },
];

export default function Sidebar() {
  const path = usePathname();
  const isAdmin = useUser()?.role === "admin";
  const [health, setHealth] = useState<Health | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null)).finally(() => setChecking(false));
  }, []);

  const backendUp = health?.ok === true;

  return (
    <aside className="w-60 shrink-0 border-r border-edge bg-panel flex flex-col justify-between select-none overflow-y-auto">
      <div className="flex-1">
        {/* Brand Header */}
        <div className="px-5 py-5 border-b border-edge">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-lg bg-accent/20 border border-accent/40 flex items-center justify-center text-accent-light shadow-sm shrink-0">
                <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
              </div>
              <div className="min-w-0">
                <div className="text-sm font-semibold text-white tracking-tight truncate">HR Intelligence</div>
                <div className="text-[11px] text-slate-400 truncate">Semantic & Multi-Agent</div>
              </div>
            </div>
            {/* Nút ThemeToggle icon nhỏ gọn trên góc Header Sidebar */}
            <ThemeToggle className="w-8 h-8" />
          </div>
        </div>

        {/* Navigation */}
        <nav className="p-3 space-y-1">
          {NAV.filter((n) => isAdmin || !ADMIN_PAGES.includes(n.href)).map((n) => {
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
            return (
              <Link
                key={n.href}
                href={n.href}
                className={`flex items-center gap-3 rounded-md px-3 py-2 text-xs font-medium transition-all duration-150 ${
                  active
                    ? "bg-accent text-white shadow-sm shadow-accent/20"
                    : "text-slate-400 hover:text-slate-100 hover:bg-panelLight"
                }`}
              >
                <span className={active ? "text-white" : "text-slate-400"}>
                  {n.icon}
                </span>
                <span>{n.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <Account />

      {/* Footer: Backend Health Status */}
      <div className="p-3.5 border-t border-edge bg-ink/40 text-[11px] space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-slate-400 font-medium text-[11px]">Core Service</span>
          <div className="flex items-center gap-1.5">
            <span
              className={`h-2 w-2 rounded-full ${
                checking ? "bg-slate-400" : backendUp ? "bg-teal-light shadow-sm shadow-teal" : "bg-danger"
              }`}
            />
            <span className={`font-mono text-[10px] ${checking ? "text-slate-400" : backendUp ? "text-teal-light" : "text-danger"}`}>
              {checking ? "ĐANG KIỂM TRA" : backendUp ? "ACTIVE" : "OFFLINE"}
            </span>
          </div>
        </div>

        {health && (
          <div className="pt-2 border-t border-edge/60 text-[10px] space-y-1 font-mono text-slate-400">
            <div className="flex justify-between">
              <span className="text-slate-500">Embedder:</span>
              <span className="text-slate-300 truncate max-w-[110px]" title={health.embedder}>
                {health.embedder}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">LLM Engine:</span>
              <span className="text-slate-300 truncate max-w-[110px]" title={health.llm}>
                {health.llm}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Whisper STT:</span>
              <span className="text-slate-300 truncate max-w-[110px]" title={health.stt}>
                {health.stt}
              </span>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

function Account() {
  const user = useUser();
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState("");

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setOpen(false);
      setMsg("Đã đổi mật khẩu.");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Không đổi được mật khẩu.");
    }
  }

  return (
    <div className="p-3.5 border-t border-edge text-[11px] space-y-2 text-slate-400">
      <div className="truncate text-slate-200" title={user?.username}>
        {user?.username} · {user?.role === "admin" ? "Admin" : "HR"}
      </div>
      <div className="flex gap-3">
        <button className="underline" onClick={() => { setOpen(!open); setMsg(""); }}>Đổi mật khẩu</button>
        <button className="underline" onClick={() => logout().finally(() => { window.location.href = "/login"; })}>Đăng xuất</button>
      </div>
      {open && (
        <form onSubmit={save} className="space-y-2">
          <input className="inp text-xs" type="password" placeholder="Mật khẩu hiện tại" aria-label="Mật khẩu hiện tại"
            autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
          <input className="inp text-xs" type="password" placeholder="Mật khẩu mới (từ 8 ký tự)" aria-label="Mật khẩu mới"
            autoComplete="new-password" required minLength={8} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
          <button className="btn-primary text-xs w-full">Lưu mật khẩu</button>
        </form>
      )}
      {msg && <p role="status">{msg}</p>}
    </div>
  );
}
