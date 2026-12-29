"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { candidatePath, getCandidateRoom } from "@/lib/api";
import type { CandidateRoom } from "@/lib/types";
import DeviceCheck from "@/components/DeviceCheck";
import VideoAnswer from "@/components/VideoAnswer";
import { useQuestionVoice } from "@/lib/useQuestionVoice";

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
  const question = turns.filter((t) => t.speaker === "agent").length;
  const voice = useQuestionVoice(candidatePath(token), question, !checking && !done);

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [turns.length]);

  if (!room) {
    return (
      <div className="min-h-full flex items-center justify-center p-6 text-sm text-slate-300" role="status">
        {error || "Đang mở buổi phỏng vấn…"}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl h-full flex flex-col">
      <header className="px-6 py-4 border-b border-edge">
        <h1 className="text-base font-semibold text-white">Phỏng vấn: {room.job_title}</h1>
        <p className="text-xs text-slate-400 mt-1">
          {room.full_name && `Xin chào ${room.full_name}. `}Buổi phỏng vấn bằng tiếng Anh. Mỗi câu ghi một video riêng, tối đa 3 phút,
          xem lại và quay lại được trước khi gửi. Nếu mất kết nối, hãy mở lại đúng link này để làm tiếp.
        </p>
      </header>

      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {turns.map((t, i) => (
          <div key={i} className={`rounded-lg border p-4 text-sm whitespace-pre-wrap ${
            t.speaker === "agent" ? "border-edge bg-panel text-white mr-12" : "border-accent/30 bg-accent-muted text-slate-200 ml-12"}`}>
            <div className="text-[11px] text-slate-400 mb-1">{t.speaker === "agent" ? "Người phỏng vấn AI" : "Bạn"}</div>
            {t.content}
          </div>
        ))}
        <div ref={bottom} />
      </div>

      <div className="p-4 border-t border-edge bg-panel">
        {done ? (
          <p className="p-2 text-xs text-teal-light">
            Buổi phỏng vấn đã hoàn tất. Cảm ơn bạn, câu trả lời đã được gửi đến nhà tuyển dụng. Bạn có thể đóng trang này.
          </p>
        ) : checking ? (
          <DeviceCheck camera required={!checked} onDone={() => { setChecked(true); setChecking(false); }} />
        ) : (
          <VideoAnswer
            token={token}
            question={question}
            voice={voice}
            onStale={load}
            onCheckDevice={() => setChecking(true)}
            onAnswer={(text, result) => {
              const next = result.next_question;
              setRoom((r) => r && {...r, transcript: [...r.transcript, { speaker: "candidate", content: text },
                ...(next ? [{ speaker: "agent" as const, content: next }] : [])]});
              if (result.done) setDone(true);
            }}
          />
        )}
      </div>
    </div>
  );
}