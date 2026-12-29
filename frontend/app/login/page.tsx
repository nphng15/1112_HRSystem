"use client";
import { Brand } from "@/components/Brand";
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
    <div className="login-page min-h-full flex items-center justify-center p-4">
      <form onSubmit={submit} className="card w-full max-w-md space-y-6 p-6 sm:p-10">
        <div>
          <p className="mb-6 text-lg font-semibold text-accent-light"><Brand /></p>
          <h1 className="text-2xl font-semibold text-strong">Đăng nhập</h1>
          <p className="text-sm text-slate-400 mt-1">Dành cho HR và quản trị viên. Ứng viên sử dụng liên kết phỏng vấn riêng.</p>
        </div>
        <label className="block space-y-1 text-sm text-slate-300">
          <span>Tên đăng nhập</span>
          <input className="inp" autoComplete="username" autoFocus required maxLength={64}
            value={username} onChange={(e) => setUsername(e.target.value)} />
        </label>
        <label className="block space-y-1 text-sm text-slate-300">
          <span>Mật khẩu</span>
          <input className="inp" type="password" autoComplete="current-password" required maxLength={128}
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p role="alert" className="text-sm text-danger-light">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
      </form>
    </div>
  );
}
