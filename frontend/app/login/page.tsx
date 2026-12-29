"use client";
import { useState } from "react";
import { login } from "@/lib/api";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(username, password);
      const next = new URLSearchParams(window.location.search).get("next") || "/";
      // Chỉ nhận đường dẫn trong trang, không cho chuyển sang web khác.
      const url = new URL(next, window.location.origin);
      window.location.href = url.origin === window.location.origin ? url.pathname + url.search : "/";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không đăng nhập được.");
      setBusy(false);
    }
  }

  return (
    <div className="min-h-full flex items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm rounded-lg border border-edge bg-panel p-6 space-y-4">
        <div>
          <h1 className="text-lg font-bold text-white">Đăng nhập</h1>
          <p className="text-xs text-slate-400 mt-1">Dành cho HR và Admin. Ứng viên dùng link phỏng vấn được gửi riêng.</p>
        </div>
        <label className="block space-y-1 text-xs text-slate-300">
          <span>Tên đăng nhập</span>
          <input className="inp text-xs" autoComplete="username" autoFocus required maxLength={64}
            value={username} onChange={(e) => setUsername(e.target.value)} />
        </label>
        <label className="block space-y-1 text-xs text-slate-300">
          <span>Mật khẩu</span>
          <input className="inp text-xs" type="password" autoComplete="current-password" required maxLength={128}
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p role="alert" className="text-xs text-danger-light">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
      </form>
    </div>
  );
}