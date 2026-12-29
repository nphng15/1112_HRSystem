"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { getCandidateRoom } from "@/lib/api";
import type { CandidateRoom } from "@/lib/types";
import DeviceCheck from "@/components/DeviceCheck";
import ContactForm from "@/components/ContactForm";
import VideoAnswer from "@/components/VideoAnswer";

/** Phòng phỏng vấn mở bằng link riêng. Máy chủ không gửi điểm hay cảnh báo tới trang này. */
export default function CandidateRoomPage() {
  const { token } = useParams<{ token: string }>();
  const [room, setRoom] = useState<CandidateRoom | null>(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [checked, setChecked] = useState(false); // đã đồng ý và thử thiết bị ít nhất một lần
  const [checking, setChecking] = useState(true);
  const bottom = useRef<HTMLDivElement>(null);

  const load = useCallback(() => {
    getCandidateRoom(token).then(setRoom).catch((e) => {
      setRoom(null);
      setError(e.message);
    });
  }, [token]);
  useEffect(load, [load]);

  const turns = room?.transcript || [];

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [turns.length]);

  if (!room) {
    return (
      <div className="min-h-full flex items-center justify-center p-6 text-sm text-slate-300" role="status">
        {error || "Đang mở buổi phỏng vấn…"}
      </div>
    );
  }

  if (!room.contact_submitted) {
    return <ContactForm room={room} token={token} onSaved={() => setRoom({...room, contact_submitted: true})} />;
  }

  return (
    <div className="flex h-full flex-col">
      <header className="border-b border-edge bg-panel"><div className="mx-auto max-w-4xl px-4 py-4 sm:px-6">
        <h1 className="text-base sm:text-xl font-semibold text-strong">Phỏng vấn: {room.job_title}</h1>
        <p className="text-sm text-slate-400 mt-1">
          {room.full_name && `${room.full_name} · `}Tiếng Anh · 2 phút mỗi câu. Nếu mất kết nối, mở lại liên kết phỏng vấn để tiếp tục.
        </p>
      </div></header>

      <div className="flex-1 overflow-y-auto flex flex-col"><div className="mx-auto mt-auto w-full max-w-4xl space-y-4 p-4 sm:p-6">
        {turns.map((t, i) => (
          <div key={i} className={`rounded-2xl border p-4 whitespace-pre-wrap break-words ${
            t.speaker === "agent" ? "border-edge border-l-4 border-l-accent bg-panel text-base sm:text-lg leading-relaxed text-strong sm:mr-12" : "border-transparent bg-accent-muted text-slate-200 ml-6 sm:ml-12"}`}>
            <div className="text-xs font-medium text-accent-light mb-2">{t.speaker === "agent" ? "Người phỏng vấn AI" : "Bạn"}</div>
            {t.content || "(Không có câu trả lời)"}
          </div>
        ))}
        <div ref={bottom} />
      </div></div>

      <div className="max-h-[65%] shrink-0 overflow-y-auto border-t border-edge bg-panel"><div className="mx-auto max-w-4xl p-4 sm:px-6">
        {done ? (
          <p className="p-2 text-sm text-teal-light">
            Phỏng vấn hoàn tất. Cảm ơn bạn đã tham gia.
          </p>
        ) : checking ? (
          <DeviceCheck camera required={!checked} onDone={() => { setChecked(true); setChecking(false); }} />
        ) : (
          <VideoAnswer
            token={token}
            question={room.question}
            opened={room.opened}
            onStale={load}
            onCheckDevice={() => setChecking(true)}
            onOpen={(content) => setRoom((r) => !r || r.opened ? r
              : {...r, opened: true, transcript: [...r.transcript, { speaker: "agent", content }]})}
            onAnswer={({ text, done }) => {
              setRoom((r) => r && {...r, question: r.question + 1, opened: false,
                transcript: [...r.transcript, { speaker: "candidate", content: text }]});
              setDone(done);
            }}
          />
        )}
      </div></div>
    </div>
  );
}
