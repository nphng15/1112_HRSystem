import type { QuestionVoice } from "@/lib/useQuestionVoice";

export default function QuestionVoiceControl({voice}: {voice: QuestionVoice}) {
  if (voice.busy) return (
    <span className="flex items-center gap-2" role="status">
      <span className="text-accent-light">{voice.state === "loading" ? "Đang chuẩn bị giọng đọc…" : "AI đang đọc câu hỏi"}</span>
      <button type="button" className="underline" onClick={voice.stop}>Dừng đọc</button>
    </span>
  );
  return (
    <span className="flex items-center gap-2">
      {voice.state === "failed" && <span role="status">Không phát được giọng đọc, bạn hãy đọc câu hỏi trên màn hình.</span>}
      <button type="button" className="underline" onClick={voice.play}>Nghe lại câu hỏi</button>
    </span>
  );
}