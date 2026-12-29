"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { getCandidateRoom } from "@/lib/api";
import type { CandidateRoom } from "@/lib/types";
import DeviceCheck from "@/components/DeviceCheck";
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

  return (
    <div className="flex h-full flex-col">
      <header className="border-b border-edge bg-panel"><div className="mx-auto max-w-3xl px-4 py-4 sm:px-6">
        <h1 className="text-xl font-semibold text-strong">Phỏng vấn: {room.job_title}</h1>
        <p className="text-sm text-slate-400 mt-1">
          {room.full_name && `Xin chào ${room.full_name}. `}Buổi phỏng vấn bằng tiếng Anh. AI đọc từng câu hỏi, sau đó bạn có 2 phút
          để trả lời và không xem lại được. Nếu mất kết nối, hãy mở lại đúng link này để làm tiếp.
        </p>
      </div></header>

      <div className="flex-1 overflow-y-auto"><div className="mx-auto max-w-3xl space-y-4 p-4 sm:p-6">
        {turns.map((t, i) => (
          <div key={i} className={`rounded-lg border p-4 text-sm whitespace-pre-wrap ${
            t.speaker === "agent" ? "border-edge bg-panel text-base text-strong sm:mr-12" : "border-transparent bg-accent-muted text-slate-200 ml-6 sm:ml-12"}`}>
            <div className="text-xs text-slate-400 mb-1">{t.speaker === "agent" ? "Người phỏng vấn AI" : "Bạn"}</div>
            {t.content || "(Không có câu trả lời)"}
          </div>
        ))}
        <div ref={bottom} />
      </div></div>

      <div className="max-h-[65%] shrink-0 overflow-y-auto border-t border-edge bg-panel"><div className="mx-auto max-w-3xl p-4 sm:px-6">
        {done ? (
          <p className="p-2 text-sm text-teal-light">
            Buổi phỏng vấn đã hoàn tất. Cảm ơn bạn, câu trả lời đã được gửi đến nhà tuyển dụng. Bạn có thể đóng trang này.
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
