"use client";
import { useCallback, useEffect, useState } from "react";
import { createUser, listUsers, updateUser } from "@/lib/api";
import { useUser } from "@/components/AppShell";
import type { User } from "@/lib/types";

export default function UsersPage() {
  const me = useUser();
  const [users, setUsers] = useState<User[]>([]);
  const [msg, setMsg] = useState<{ text: string; error?: boolean } | null>(null);
  const [form, setForm] = useState({ username: "", password: "", role: "hr" as User["role"] });
  const [reset, setReset] = useState<{ id: string; password: string } | null>(null);

  const load = useCallback(() => listUsers().then(setUsers), []);
  useEffect(() => { load().catch((e) => setMsg({ text: e.message, error: true })); }, [load]);

  async function run(action: () => Promise<unknown>, text: string) {
    try {
      await action();
      await load();
      setMsg({ text });
      return true;
    } catch (e) {
      setMsg({ text: e instanceof Error ? e.message : "Có lỗi xảy ra.", error: true });
      return false;
    }
  }

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (await run(() => createUser(form), `Đã tạo tài khoản ${form.username}. Hãy gửi mật khẩu cho người dùng.`)) {
      setForm({ username: "", password: "", role: "hr" });
    }
  }

  return (
    <div className="p-8 max-w-4xl space-y-6">
      <header className="pb-2 border-b border-edge">
        <h1 className="text-xl font-bold text-white">Tài khoản</h1>
        <p className="text-xs text-slate-400 mt-1">
          HR làm tuyển dụng và phỏng vấn. Admin thêm quyền quản lý tài khoản, cấu hình model và xóa dữ liệu.
        </p>
      </header>

      {msg && (
        <p role="status" className={`text-xs ${msg.error ? "text-danger-light" : "text-teal-light"}`}>{msg.text}</p>
      )}

      <form onSubmit={add} className="rounded-lg border border-edge bg-panel p-4 flex flex-wrap items-end gap-3 text-xs text-slate-300">
        <label className="space-y-1 flex-1 min-w-[10rem]">
          <span>Tên đăng nhập mới</span>
          <input className="inp text-xs" autoComplete="off" required minLength={2} maxLength={64} value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </label>
        <label className="space-y-1 flex-1 min-w-[10rem]">
          <span>Mật khẩu (từ 8 ký tự)</span>
          <input className="inp text-xs" type="password" autoComplete="new-password" required minLength={8} maxLength={128}
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <label className="space-y-1">
          <span>Quyền</span>
          <select className="inp text-xs" value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value as User["role"] })}>
            <option value="hr">HR</option>
            <option value="admin">Admin</option>
          </select>
        </label>
        <button className="btn-primary text-xs">Tạo tài khoản</button>
      </form>

      <ul className="rounded-lg border border-edge bg-panel divide-y divide-edge text-xs">
        {users.map((u) => (
          <li key={u.user_id} className="p-4 flex flex-wrap items-center gap-3">
            <span className={`flex-1 min-w-[10rem] font-medium truncate ${u.active ? "text-white" : "text-slate-500 line-through"}`}>
              {u.username}
            </span>
            {u.user_id === me?.user_id ? (
              <span className="text-slate-400">{u.role === "admin" ? "Admin" : "HR"} · tài khoản của bạn</span>
            ) : reset?.id === u.user_id ? (
              <form className="flex items-center gap-2" onSubmit={async (e) => {
                e.preventDefault();
                if (await run(() => updateUser(u.user_id, { password: reset.password }), `Đã đặt lại mật khẩu của ${u.username}.`)) setReset(null);
              }}>
                <input className="inp text-xs" type="password" aria-label={`Mật khẩu mới của ${u.username}`} placeholder="Mật khẩu mới"
                  autoComplete="new-password" autoFocus required minLength={8} maxLength={128} value={reset.password}
                  onChange={(e) => setReset({ ...reset, password: e.target.value })} />
                <button className="btn-primary text-xs">Lưu</button>
                <button type="button" className="btn-ghost text-xs" onClick={() => setReset(null)}>Hủy</button>
              </form>
            ) : (
              <>
                <div className="w-28">
                  <select className="inp text-xs" aria-label={`Quyền của ${u.username}`} value={u.role}
                    onChange={(e) => run(() => updateUser(u.user_id, { role: e.target.value as User["role"] }), `Đã đổi quyền của ${u.username}.`)}>
                    <option value="hr">HR</option>
                    <option value="admin">Admin</option>
                  </select>
                </div>
                <button className="btn-ghost text-xs" onClick={() => setReset({ id: u.user_id, password: "" })}>Đặt lại mật khẩu</button>
                <button className="btn-ghost text-xs"
                  onClick={() => run(() => updateUser(u.user_id, { active: !u.active }), `Đã ${u.active ? "khóa" : "mở lại"} tài khoản ${u.username}.`)}>
                  {u.active ? "Khóa" : "Mở lại"}
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}