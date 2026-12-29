"use client";
import { useEffect, useRef, useState } from "react";
import { submitVideo } from "@/lib/api";
import { answerAudio, answerVideo } from "@/lib/media";
import type { AnswerResult } from "@/lib/types";

type Phase = "idle" | "request" | "preview" | "record" | "review" | "send";
type Props = {
  sessionId: string;
  language: string;
  question: number;
  onBusy: (active: boolean) => void;
  onAnswer: (text: string, result: AnswerResult) => void;
  onStale: () => void;
};

const limit = 50 * 1024 * 1024;

export default function VideoAnswer({sessionId, language, question, onBusy, onAnswer, onStale}: Props) {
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
    onBusy(false);
  }

  useEffect(() => {
    const leave = () => reset();
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      dispose();
    };
  }, []);

  async function open() {
    const id = ++generation.current;
    onBusy(true);
    setPhase("request");
    setError("");
    try {
      if (!window.MediaRecorder || !MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")) {
        reset("Trình duyệt chưa hỗ trợ WebM. Bạn có thể dùng Chrome hoặc chỉ thu âm.");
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
      if (generation.current === id) reset("Không thể bật camera và micro. Kiểm tra quyền hoặc chỉ thu âm.");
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
      reset("Không thể ghi hình. Bạn có thể chỉ thu âm.");
    }
  }

  async function send() {
    if (!clip.current || phase !== "review") return;
    const id = generation.current;
    setPhase("send");
    setError("");
    try {
      const result = await submitVideo(sessionId, clip.current, language, target.current);
      if (id !== generation.current) return;
      if (!result.answer_result) return reset("Không nhận diện được lời nói. Vui lòng ghi lại.");
      reset();
      onAnswer(result.text, result.answer_result);
    } catch (e) {
      if (id !== generation.current) return;
      if ((e as {status?: number}).status === 409) {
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
    <section className="space-y-2 text-xs text-slate-300">
      {phase === "idle" && (
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn-primary text-xs" onClick={open}>Bật camera và micro</button>
          <p className="flex-1 min-w-[200px]">Tùy chọn để thử nghiệm đánh giá độ tự tin. Khi gửi, hệ thống lưu bản chép lời, giữ tạm video đến khi phỏng vấn xong để chấm rồi xóa. Phiên bỏ dở thì video bị xóa sau 24 giờ. Bạn có thể chỉ thu âm.</p>
        </div>
      )}
      <video ref={preview} className={phase === "preview" || phase === "record" ? "h-40 rounded" : "hidden"} muted autoPlay playsInline />
      {phase === "review" && <video src={url.current} className="h-40 rounded" controls playsInline />}
      <div className="flex gap-3 items-center flex-wrap" aria-live="polite">
        {phase === "request" && "Đang xin quyền camera và micro…"}
        {phase === "preview" && <><span>Xem trước · tối đa 3 phút, 50 MiB</span><button className="btn-primary" onClick={record}>Bắt đầu ghi</button></>}
        {phase === "record" && <><span className="text-red-300">Đang ghi: {seconds} s / 180 s</span><button className="btn-primary" onClick={release}>Dừng ghi hình</button></>}
        {phase === "review" && <button className="btn-primary" onClick={send}>Gửi video</button>}
        {phase === "send" && "Đang gửi và chuyển lời nói thành văn bản…"}
        {phase !== "idle" && phase !== "send" && <button className="underline" onClick={() => reset()}>Hủy video</button>}
        {error && <span role="alert" className="text-red-300">{error}</span>}
      </div>
    </section>
  );
}
