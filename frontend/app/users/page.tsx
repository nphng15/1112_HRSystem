"use client";
import { useCallback, useEffect, useState } from "react";
import { createUser, listUsers, updateUser } from "@/lib/api";
import { Notice, PageHeader } from "@/components/ui";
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
      setMsg({ text: e instanceof Error ? e.message : "Không lưu được, hãy thử lại.", error: true });
      return false;
    }
  }

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (await run(() => createUser(form), `Đã tạo tài khoản ${form.username}.`)) {
      setForm({ username: "", password: "", role: "hr" });
    }
  }

  return (
    <div className="page max-w-4xl">
      <PageHeader title="Tài khoản" note="HR quản lý vị trí tuyển dụng, CV và phỏng vấn. Quản trị viên có thêm quyền quản lý tài khoản, cấu hình mô hình và xóa dữ liệu." />

      {msg && <Notice error={msg.error} onClose={() => setMsg(null)}>{msg.text}</Notice>}

      <form onSubmit={add} className="card p-5 flex flex-wrap items-end gap-3">
        <label className="space-y-1 flex-1 min-w-[10rem]">
          <span>Tên đăng nhập mới</span>
          <input className="inp" autoComplete="off" required minLength={2} maxLength={64} value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </label>
        <label className="space-y-1 flex-1 min-w-[10rem]">
          <span>Mật khẩu (từ 8 ký tự)</span>
          <input className="inp" type="password" autoComplete="new-password" required minLength={8} maxLength={128}
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <label className="space-y-1">
          <span>Quyền</span>
          <select className="inp" value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value as User["role"] })}>
            <option value="hr">HR</option>
            <option value="admin">Quản trị viên</option>
          </select>
        </label>
        <button className="btn-primary">Tạo tài khoản</button>
      </form>

      <ul className="card divide-y divide-edge text-sm">
        {users.map((u) => (
          <li key={u.user_id} className="px-5 py-4 flex flex-wrap items-center gap-3">
            <span className={`flex-1 min-w-[10rem] font-medium truncate ${u.active ? "text-strong" : "text-slate-500 line-through"}`}>
              {u.username}
            </span>
            {u.user_id === me?.user_id ? (
              <span className="text-slate-400">{u.role === "admin" ? "Quản trị viên" : "HR"} · tài khoản của bạn</span>
            ) : reset?.id === u.user_id ? (
              <form className="flex items-center gap-2" onSubmit={async (e) => {
                e.preventDefault();
                if (await run(() => updateUser(u.user_id, { password: reset.password }), `Đã đặt lại mật khẩu của ${u.username}.`)) setReset(null);
              }}>
                <input className="inp" type="password" aria-label={`Mật khẩu mới của ${u.username}`} placeholder="Mật khẩu mới"
                  autoComplete="new-password" autoFocus required minLength={8} maxLength={128} value={reset.password}
                  onChange={(e) => setReset({ ...reset, password: e.target.value })} />
                <button className="btn-primary">Lưu</button>
                <button type="button" className="btn-ghost" onClick={() => setReset(null)}>Hủy</button>
              </form>
            ) : (
              <>
                <div className="w-28">
                  <select className="inp" aria-label={`Quyền của ${u.username}`} value={u.role}
                    onChange={(e) => run(() => updateUser(u.user_id, { role: e.target.value as User["role"] }), `Đã đổi quyền của ${u.username}.`)}>
                    <option value="hr">HR</option>
                    <option value="admin">Quản trị viên</option>
                  </select>
                </div>
                <button className="btn-ghost" onClick={() => setReset({ id: u.user_id, password: "" })}>Đặt lại mật khẩu</button>
                <button className="btn-ghost"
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
