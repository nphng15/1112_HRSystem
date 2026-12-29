"use client";
import { Brand } from "@/components/Brand";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { changePassword, getHealth, logout } from "@/lib/api";
import { ADMIN_PAGES, useUser } from "@/components/AppShell";
import ThemeToggle from "@/components/ThemeToggle";

const NAV = [
  { href: "/", label: "Tổng quan", d: "M4 5h6v6H4zM14 5h6v6h-6zM4 15h6v4H4zM14 15h6v4h-6z" },
  { href: "/jobs", label: "Xếp hạng CV", d: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h4" },
  { href: "/interviews", label: "Phỏng vấn", d: "M3 7h12v10H3zM15 11l6-3v8l-6-3" },
  { href: "/users", label: "Tài khoản", d: "M12 11a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0" },
  { href: "/settings", label: "Cấu hình mô hình", d: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4" },
  { href: "/status", label: "Trạng thái hệ thống", d: "M3 12h4l3-7 4 14 3-7h4" },
  { href: "/test", label: "Chạy thử từng bước", d: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3" },
];

export default function Sidebar() {
  const path = usePathname();
  const isAdmin = useUser()?.role === "admin";
  const [offline, setOffline] = useState(false);
  const [open, setOpen] = useState(false); // chỉ dùng trên màn hình nhỏ

  useEffect(() => { getHealth().then((h) => setOffline(!h.ok)).catch(() => setOffline(true)); }, []);
  useEffect(() => { setOpen(false); }, [path]);

  const item = ({ href, label, d }: (typeof NAV)[number]) => {
    const active = href === "/" ? path === "/" : path.startsWith(href);
    return (
      <Link key={href} href={href} aria-current={active ? "page" : undefined}
        className={`flex items-center gap-3 rounded-lg px-3 py-3 transition-colors ${
          active ? "bg-accent font-medium text-white" : "text-white/75 hover:bg-white/10 hover:text-white"}`}>
        <svg aria-hidden="true" width="18" height="18" className="shrink-0" fill="none" viewBox="0 0 24 24"
          stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
        {label}
      </Link>
    );
  };

  return (
    <aside className="workspace-nav shrink-0 bg-side text-white md:flex md:w-60 md:flex-col md:overflow-y-auto">
      <div className="flex items-center justify-between px-5 py-3 md:py-6">
        <Link href="/" className="flex"><Brand /></Link>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="rounded-md border border-white/30 px-3 py-1 md:hidden">Menu</button>
      </div>
      <div className={`${open ? "block" : "hidden"} pb-3 md:flex md:flex-1 md:flex-col`}>
        <nav aria-label="Trang chính" className="space-y-1 px-3">
          <p className="nav-caption">Tuyển dụng</p>
          {NAV.filter((n) => !ADMIN_PAGES.includes(n.href)).map(item)}
          {isAdmin && <>
            <p className="nav-caption pt-6">Quản trị</p>
            {NAV.filter((n) => ADMIN_PAGES.includes(n.href)).map(item)}
          </>}
        </nav>
        <div className="mt-5 space-y-3 border-t border-white/15 px-5 pt-4 md:mt-auto md:pb-2">
          {offline && <p role="status" className="text-xs text-white">Máy chủ không phản hồi. Vui lòng tải lại trang.</p>}
          <Account />
        </div>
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

  const action = "block py-1 text-left text-xs text-white/75 hover:text-white hover:underline";
  return (
    <div className="space-y-1.5">
      <div className="truncate font-medium" title={user?.username}>
        {user?.username} · {user?.role === "admin" ? "Quản trị viên" : "HR"}
      </div>
      <ThemeToggle className={action} />
      <button className={action} onClick={() => { setOpen(!open); setMsg(""); }}>Đổi mật khẩu</button>
      {open && (
        <form onSubmit={save} className="space-y-2 py-1">
          <input className="inp" type="password" placeholder="Mật khẩu hiện tại" aria-label="Mật khẩu hiện tại"
            autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
          <input className="inp" type="password" placeholder="Mật khẩu mới (từ 8 ký tự)" aria-label="Mật khẩu mới"
            autoComplete="new-password" required minLength={8} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
          <button className="btn-primary w-full">Lưu mật khẩu</button>
        </form>
      )}
      {msg && <p role="status" className="text-xs">{msg}</p>}
      <button className={action} onClick={() => logout().finally(() => { window.location.href = "/login"; })}>Đăng xuất</button>
    </div>
  );
}
