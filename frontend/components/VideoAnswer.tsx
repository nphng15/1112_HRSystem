"use client";
import { useEffect, useRef, useState } from "react";
import { candidatePath, openQuestion, skipQuestion, startQuestion, submitVideo } from "@/lib/api";
import { answerAudio, answerVideo } from "@/lib/media";
import { useQuestionVoice } from "@/lib/useQuestionVoice";
import { Spinner } from "@/components/ui";
import type { CandidateAnswer } from "@/lib/types";

type Phase = "idle" | "request" | "read" | "start" | "record" | "send" | "failed";
type Props = {
  token: string;
  question: number;
  opened: boolean; // đã mở câu này trước đó, ví dụ vừa tải lại trang
  onCheckDevice: () => void;
  onOpen: (content: string) => void;
  onAnswer: (answer: CandidateAnswer) => void;
  onStale: () => void;
};

const limit = 50 * 1024 * 1024;
const statusOf = (e: unknown) => (e as {status?: number}).status;

/** Bấm một lần cho mỗi câu: AI đọc, camera tự ghi, hết giờ tự gửi. Đồng hồ do máy chủ giữ. */
export default function VideoAnswer({token, question, opened, onCheckDevice, onOpen, onAnswer, onStale}: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [left, setLeft] = useState(0);
  const preview = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const generation = useRef(0);
  const clock = useRef<number>();
  const clip = useRef<Blob>();
  const away = useRef(0);
  const live = phase === "read" || phase === "start" || phase === "record";
  const voice = useQuestionVoice(candidatePath(token), question, phase === "read", record);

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
    clip.current = undefined;
  }

  function reset(message = "") {
    dispose();
    setPhase("idle");
    setError(message);
  }

  /** Link hết hạn, bị thu hồi, hoặc câu này đã lưu: tải lại phòng để hiện đúng trạng thái. */
  function stale(e: unknown) {
    if (![404, 409, 410].includes(statusOf(e) ?? 0)) return false;
    reset("Đã tải lại phiên phỏng vấn.");
    onStale();
    return true;
  }

  useEffect(() => {
    const leave = () => reset("Camera đã tắt khi rời trang.");
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      dispose();
    };
  }, []);

  useEffect(() => { away.current = 0; }, [question]);
  useEffect(() => {
    if (!live) return;
    const count = () => { away.current++; };
    window.addEventListener("blur", count);
    return () => window.removeEventListener("blur", count);
  }, [live]);

  // Mở camera trước rồi mới mở câu hỏi, để lỗi thiết bị không lấy mất thời gian trả lời.
  async function begin() {
    const id = ++generation.current;
    setPhase("request");
    setError("");
    if (!window.MediaRecorder || !MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")) {
      return reset("Trình duyệt chưa hỗ trợ ghi WebM. Hãy dùng Chrome hoặc Edge bản mới.");
    }
    try {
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
    } catch {
      if (generation.current === id) reset("Không thể bật camera và micro. Kiểm tra quyền truy cập của trình duyệt.");
      return;
    }
    try {
      const opening = await openQuestion(token, question);
      if (generation.current !== id) return;
      onOpen(opening.content);
      if (opening.expired) {
        release();
        await send();
      } else setPhase("read");
    } catch (e) {
      if (generation.current === id && !stale(e)) reset("Không mở được câu hỏi. Kiểm tra kết nối mạng rồi thử lại.");
    }
  }

  async function record() {
    const id = generation.current;
    if (!stream.current) return;
    setPhase("start"); // bấm hai lần không được tính là ghi lại
    try {
      const { remaining } = await startQuestion(token, question);
      if (generation.current !== id || !stream.current) return;
      if (remaining < 3) {
        release();
        return void send();
      }
      const rec = new MediaRecorder(stream.current, {
        mimeType: "video/webm;codecs=vp8,opus", videoBitsPerSecond: 1200000,
      });
      recorder.current = rec;
      const chunks: Blob[] = [];
      let size = 0;
      rec.ondataavailable = e => {
        if (generation.current !== id) return;
        size += e.data.size;
        chunks.push(e.data);
      };
      rec.onerror = () => {
        if (generation.current === id) reset("Lỗi ghi hình.");
      };
      rec.onstop = () => {
        if (generation.current !== id) return;
        release();
        if (!size) return reset("Không ghi được hình.");
        clip.current = new Blob(chunks, {type: "video/webm"});
        send();
      };
      rec.start(500);
      const end = Date.now() + remaining * 1000;
      setLeft(Math.ceil(remaining));
      setPhase("record");
      clock.current = window.setInterval(() => {
        const rest = (end - Date.now()) / 1000;
        setLeft(Math.max(0, Math.ceil(rest)));
        if (rest <= 0 || size > limit - 1024 * 1024) release();
      }, 250);
    } catch (e) {
      if (generation.current === id && !stale(e)) reset("Không bắt đầu ghi được.");
    }
  }

  /** Gửi video vừa ghi. Không có video nghĩa là đã hết giờ, câu này được tính là không trả lời. */
  async function send() {
    const id = generation.current;
    setPhase("send");
    setError("");
    try {
      const answer = clip.current
        ? await submitVideo(token, clip.current, question, away.current)
        : await skipQuestion(token, question, away.current);
      if (id !== generation.current) return;
      reset();
      onAnswer(answer);
    } catch (e) {
      if (id !== generation.current || stale(e)) return;
      // Máy chủ không đọc được video này, gửi lại cũng vô ích.
      if ([413, 415, 422].includes(statusOf(e) ?? 0)) return reset("Video bị lỗi, hệ thống không đọc được.");
      setError(`Không gửi được (${e instanceof Error ? e.message : "lỗi mạng"}). Vui lòng giữ trang này mở và gửi lại.`);
      setPhase("failed");
    }
  }

  return (
    <section className={`text-sm text-slate-300 ${live ? "grid items-center gap-3 sm:grid-cols-2" : "space-y-3"}`}>
      {phase === "idle" && !error && (
        <div>
          <p className="text-base font-semibold text-strong">
            {opened ? `Câu ${question} chưa hoàn tất` : question > 1 ? "Câu hỏi tiếp theo đã sẵn sàng" : "Câu hỏi đầu tiên đã sẵn sàng"}
          </p>
          <p>{opened
            ? "Nếu có sự cố, mỗi câu được ghi lại từ đầu tối đa một lần."
            : question > 1 ? "Hệ thống bắt đầu ghi hình sau khi đọc xong câu hỏi."
            : "Sau khi AI đọc xong, hệ thống tự ghi hình và gửi câu trả lời khi hết giờ. Không thể xem lại trước khi gửi."}</p>
        </div>
      )}
      <video ref={preview} className={live ? "mx-auto max-h-[22vh] sm:max-h-56 w-full max-w-sm rounded-2xl bg-black sm:row-span-2" : "hidden"} muted autoPlay playsInline />
      {error && <p role="alert" className="text-danger-light">{error}</p>}
      {phase === "idle" && error && opened && <p>Nếu có sự cố, mỗi câu được ghi lại từ đầu tối đa một lần.</p>}
      <div className="flex gap-3 items-center flex-wrap" aria-live="polite">
        {phase === "idle" && <>
          <button className="btn-primary" onClick={begin}>
            {opened ? "Tiếp tục câu này" : question > 1 ? "Câu hỏi tiếp theo" : "Bắt đầu câu 1"}
          </button>
          <button className="link" onClick={onCheckDevice}>Thử lại thiết bị</button>
        </>}
        {phase === "request" && "Đang mở camera và micro…"}
        {phase === "read" && <>
          <span className="text-accent-light">{voice.state === "playing" ? "AI đang đọc câu hỏi" : "Đang chuẩn bị giọng đọc…"}</span>
          <button className="link" onClick={voice.stop}>Trả lời ngay</button>
        </>}
        {phase === "record" && <button className="btn-primary" onClick={release}>Gửi câu trả lời</button>}
        {phase === "send" && <Waiting />}
        {phase === "failed" && <button className="btn-primary" onClick={send}>Gửi lại</button>}
      </div>
      {phase === "record" && (
        <p className={left <= 15 ? "text-danger-light" : ""}>
          <span role="timer" className="inline-block rounded-xl bg-panelLight px-3 py-2 text-base sm:text-lg font-semibold tabular-nums">● Đang ghi, còn {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</span>
          {voice.state === "failed" && ". Không thể phát âm thanh. Vui lòng đọc câu hỏi trên màn hình."}
        </p>
      )}
    </section>
  );
}

/** Chép lời, chấm và soạn câu mới mất 15-30 giây. Xong thì nút sang câu mới hiện ra. */
function Waiting() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = Date.now();
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <div className="flex w-full items-start gap-4 rounded-lg bg-accent-muted p-5">
      <span className="mt-1 flex text-accent-light"><Spinner /></span>
      <div className="space-y-1">
        <p className="text-base font-semibold text-strong">Đang xử lý câu trả lời</p>
        <p>{seconds < 30
          ? "Thời gian dự kiến: 15 đến 30 giây. Vui lòng giữ trang này mở."
          : "Thời gian xử lý lâu hơn dự kiến. Vui lòng giữ trang này mở."}</p>
        <p aria-hidden="true" className="tabular-nums text-slate-400">Đã chờ {seconds} giây</p>
      </div>
    </div>
  );
}
