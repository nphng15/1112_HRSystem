"use client";
import { useState } from "react";
import { submitContact } from "@/lib/api";
import type { CandidateRoom } from "@/lib/types";
import { Field, Notice } from "@/components/ui";

export default function ContactForm({room, token, onSaved}: {
  room: CandidateRoom; token: string; onSaved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const data = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await submitContact(token, String(data.get("email")).trim(), String(data.get("phone")).trim());
      onSaved();
    } catch (e) {
      setError(e instanceof Error && !/^\d+$/.test(e.message) ? e.message : "Vui lòng kiểm tra lại email và số điện thoại.");
      setBusy(false);
    }
  }

  return (
    <div className="login-page flex min-h-full items-center justify-center p-4">
      <form onSubmit={submit} className="card w-full max-w-lg space-y-5 p-5 sm:p-8">
        <header className="space-y-2">
          <p className="break-words font-medium text-accent-light">Phỏng vấn: {room.job_title}</p>
          <h1 className="text-2xl font-semibold text-strong">Thông tin liên hệ</h1>
          <p className="text-slate-300">Nhà tuyển dụng sẽ dùng thông tin này để liên hệ với bạn sau buổi phỏng vấn.</p>
        </header>
        {room.full_name && (
          <div className="rounded-lg bg-panelLight px-4 py-3">
            <p className="text-xs text-slate-400">Ứng viên</p>
            <p className="break-words font-semibold text-strong">{room.full_name}</p>
          </div>
        )}
        <Field label="Email">
          <input required className="inp" name="email" type="email" autoComplete="email"
            maxLength={254} placeholder="ban@example.com" />
        </Field>
        <Field label="Số điện thoại">
          <input required className="inp" name="phone" type="tel" autoComplete="tel"
            maxLength={32} placeholder="0912 345 678" />
        </Field>
        {error && <Notice error>{error}</Notice>}
        <p className="text-xs text-slate-400">Vui lòng kiểm tra thông tin trước khi gửi. Ở bước tiếp theo, bạn sẽ thử camera và micro.</p>
        <button type="submit" className="btn-primary w-full" disabled={busy}>{busy ? "Đang lưu…" : "Tiếp tục"}</button>
      </form>
    </div>
  );
}
