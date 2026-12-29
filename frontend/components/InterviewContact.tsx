"use client";
import { useState } from "react";
import { reviewContact } from "@/lib/api";
import type { InterviewSession } from "@/lib/types";
import { Notice } from "@/components/ui";

export default function InterviewContact({session, onChange}: {
  session: InterviewSession; onChange: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function decide(field: "email" | "phone", accept: boolean) {
    setBusy(true);
    setError("");
    try {
      await reviewContact(session.session_id, field, accept, session[field] || "");
      await onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật thông tin liên hệ.");
    } finally {
      setBusy(false);
    }
  }

  const email = session.email?.toLowerCase().endsWith("@cv.local") ? null : session.email;
  if (!email && !session.phone && !session.review_email && !session.review_phone) return null;
  return (
    <div className="space-y-3 border-t border-edge pt-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <span className="text-slate-400">Liên hệ</span>
        {email && <a className="link break-all" href={`mailto:${encodeURIComponent(email).replace("%40", "@")}`}>{email}</a>}
        {session.phone && <a className="link" href={`tel:${session.phone.replace(/[^+0-9]/g, "")}`}>{session.phone}</a>}
      </div>
      {(["email", "phone"] as const).map(field => {
        if (!session[`review_${field}`]) return null;
        const label = field === "email" ? "Email" : "Số điện thoại";
        return (
          <section key={field} className="space-y-2 rounded-lg bg-amber-muted p-4">
            <h3 className="font-medium text-amber-light">{label} cần đối chiếu</h3>
            <p className="break-all">Trong hồ sơ: {(field === "email" ? email : session.phone) || "Chưa có"}</p>
            <p className="break-all">Ứng viên cung cấp: <strong>{session[`submitted_${field}`]}</strong></p>
            <div className="flex flex-wrap gap-2">
              <button className="btn-ghost" disabled={busy} onClick={() => decide(field, false)}>Giữ thông tin cũ</button>
              <button className="btn-primary" disabled={busy} onClick={() => decide(field, true)}>Dùng {label.toLowerCase()} mới</button>
            </div>
          </section>
        );
      })}
      {error && <Notice error>{error}</Notice>}
    </div>
  );
}
