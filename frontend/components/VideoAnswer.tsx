"use client";
import { useEffect, useRef, useState } from "react";
import { submitVideo } from "@/lib/api";
import { answerAudio, answerVideo } from "@/lib/media";
import type { QuestionVoice } from "@/lib/useQuestionVoice";
import QuestionVoiceControl from "@/components/QuestionVoiceControl";
import type { CandidateAnswer } from "@/lib/types";

type Phase = "idle" | "request" | "preview" | "record" | "review" | "send";
type Props = {
  token: string;
  question: number;
  voice: QuestionVoice;
  onCheckDevice: () => void;
  onAnswer: (text: string, result: CandidateAnswer) => void;
  onStale: () => void;
};

const limit = 50 * 1024 * 1024;

export default function VideoAnswer({token, question, voice, onCheckDevice, onAnswer, onStale}: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [seconds, setSeconds] = useState(0);
  const preview = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const generation = useRef(0);
  const clock = useRef<number>();
  const clip = useRef<Blob>();
  const url = useRef<string>();
  const target = useRef(question);

  function release() {
    window.clearInterval(clock.current);
    const rec = recorder.current;
    recorder.current = null;
    if (rec?.state === "recording") rec.stop();
    stream.current?.getTracks().forEach(t => t.stop());
    stream.current = null;
    if (preview.current) preview.current.srcObject = null;
  }

  function dispose() {
    generation.current++;
    release();
    if (url.current) URL.revokeObjectURL(url.current);
    url.current = undefined;
    clip.current = undefined;
  }

  function reset(message = "") {
    dispose();
    setPhase("idle");
    setError(message);
  }

  useEffect(() => {
    const leave = () => reset("Camera đã tắt khi bạn rời trang.");
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      dispose();
    };
  }, []);

  // Mỗi câu hỏi mới tự mở camera. Sau lỗi thì chờ ứng viên bấm, tránh xin quyền liên tục.
  useEffect(() => {
    if (phase === "idle" && !error) open();
  }, [phase, error]);

  async function open() {
    const id = ++generation.current;
    setPhase("request");
    setError("");
    try {
      if (!window.MediaRecorder || !MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")) {
        reset("Trình duyệt chưa hỗ trợ ghi WebM. Hãy dùng Chrome hoặc Edge bản mới.");
        return;
      }
      const media = await navigator.mediaDevices.getUserMedia({audio: answerAudio, video: answerVideo});
      if (generation.current !== id) {
        media.getTracks().forEach(t => t.stop());
        return;
      }
      stream.current = media;
      media.getTracks().forEach(t => {
        t.onended = () => {
          if (id === generation.current) reset("Camera hoặc micro đã ngắt kết nối.");
        };
      });
      if (preview.current) preview.current.srcObject = media;
      setPhase("preview");
    } catch {
      if (generation.current === id) reset("Không thể bật camera và micro. Kiểm tra quyền truy cập của trình duyệt.");
    }
  }

  function record() {
    if (!stream.current) return;
    target.current = question;
    const id = generation.current;
    try {
      const rec = new MediaRecorder(stream.current, {
        mimeType: "video/webm;codecs=vp8,opus", videoBitsPerSecond: 1200000,
      });
      recorder.current = rec;
      const chunks: Blob[] = [];
      let size = 0;
      rec.ondataavailable = e => {
        if (generation.current !== id) return;
        size += e.data.size;
        if (size > limit) return reset("Video vượt quá 50 MiB. Vui lòng ghi lại.");
        chunks.push(e.data);
      };
      rec.onerror = () => {
        if (generation.current === id) reset("Lỗi ghi hình. Vui lòng thử lại.");
      };
      rec.onstop = () => {
        if (generation.current !== id) return;
        release();
        if (!size) return reset("Không có dữ liệu. Vui lòng ghi lại.");
        clip.current = new Blob(chunks, {type: "video/webm"});
        url.current = URL.createObjectURL(clip.current);
        setPhase("review");
      };
      rec.start(500);
      const start = Date.now();
      setSeconds(0);
      setPhase("record");
      clock.current = window.setInterval(() => {
        const elapsed = (Date.now() - start) / 1000;
        setSeconds(Math.floor(elapsed));
        // Leave room for the last encoded packet before the server's hard limit.
        if (elapsed >= 179.5 || size > limit - 1024 * 1024) release();
      }, 250);
    } catch {
      reset("Không thể ghi hình. Vui lòng thử lại.");
    }
  }

  async function send() {
    if (!clip.current || phase !== "review") return;
    const id = generation.current;
    setPhase("send");
    setError("");
    try {
      const result = await submitVideo(token, clip.current, target.current);
      if (id !== generation.current) return;
      if (!result.answer_result) return reset("Không nhận diện được lời nói. Vui lòng ghi lại.");
      reset();
      onAnswer(result.text, result.answer_result);
    } catch (e) {
      if (id !== generation.current) return;
      const status = (e as {status?: number}).status;
      // 404, 410: link bị thu hồi, hết hạn hoặc phỏng vấn đã xong. Tải lại phòng để hiện lý do.
      if (status === 409 || status === 404 || status === 410) {
        reset("Câu hỏi này đã được lưu trước đó. Đã tải lại phiên.");
        onStale();
        return;
      }
      // Keep the clip: the server rejects a duplicate if the first upload was saved.
      setError(`Không gửi được (${e instanceof Error ? e.message : "lỗi mạng"}). Video vẫn được giữ, bạn có thể gửi lại.`);
      setPhase("review");
    }
  }

  return (
    <section className="space-y-2 text-sm text-slate-300">
      <video ref={preview} className={phase === "preview" || phase === "record" ? "max-h-56 w-full max-w-sm rounded-lg bg-black" : "hidden"} muted autoPlay playsInline />
      {phase === "review" && <video src={url.current} className="max-h-56 w-full max-w-sm rounded-lg bg-black" controls playsInline />}
      <div className="flex gap-3 items-center flex-wrap" aria-live="polite">
        {phase === "idle" && error && <button className="btn-primary" onClick={open}>Mở lại camera</button>}
        {phase === "request" && "Đang mở camera và micro…"}
        {phase === "preview" && <>
          <button className="btn-primary" onClick={record} disabled={voice.busy}>Bắt đầu ghi hình</button>
          <QuestionVoiceControl voice={voice} />
          <span>Câu {question} · tối đa 3 phút</span>
          <button className="link" onClick={onCheckDevice}>Thử lại thiết bị</button>
        </>}
        {phase === "record" && <>
          <button className="btn-primary" onClick={release}>Dừng ghi hình</button>
          <span className="text-danger-light">● Đang ghi: {seconds} s / 180 s</span>
        </>}
        {phase === "review" && <>
          <button className="btn-primary" onClick={send}>Gửi câu trả lời</button>
          <button className="link" onClick={() => reset()}>Quay lại câu này</button>
          <span>Xem lại trước khi gửi. Sau khi gửi không sửa được.</span>
        </>}
        {phase === "send" && "Đang gửi câu trả lời và soạn câu hỏi tiếp theo…"}
        {error && <span role="alert" className="text-danger-light">{error}</span>}
      </div>
    </section>
  );
}
