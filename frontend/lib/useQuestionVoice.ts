import { useCallback, useEffect, useRef, useState } from "react";
import { getQuestionSpeechUrl } from "@/lib/api";

export type QuestionVoice = {
  state: "loading" | "playing" | "ready" | "failed";
  busy: boolean; // đang đọc: chưa cho ghi, để giọng AI không lọt vào câu trả lời
  play: () => void;
  stop: () => void;
};

/** Đọc mỗi câu hỏi mới một lần. Lỗi giọng đọc không chặn ứng viên trả lời.
 *  `onEnd` chạy khi đọc xong, bị dừng hoặc lỗi, không chạy khi rời câu hỏi. */
export function useQuestionVoice(room: string, question: number, enabled: boolean, onEnd?: () => void): QuestionVoice {
  const [state, setState] = useState<QuestionVoice["state"]>("ready");
  const audio = useRef<HTMLAudioElement>();
  const timer = useRef<number>();
  const run = useRef(0);
  const ended = useRef(onEnd);
  ended.current = onEnd;

  const finish = useCallback((next: "ready" | "failed") => {
    run.current++;
    window.clearTimeout(timer.current);
    audio.current?.pause();
    audio.current = undefined;
    setState(next);
  }, []);

  const stop = useCallback(() => { finish("ready"); ended.current?.(); }, [finish]);

  const play = useCallback(() => {
    finish("ready");
    const id = run.current;
    const end = (next: "ready" | "failed") => { if (id === run.current) { finish(next); ended.current?.(); } };
    const sound = audio.current = new Audio(getQuestionSpeechUrl(room, question));
    sound.onplaying = () => {
      if (id !== run.current) return;
      window.clearTimeout(timer.current);
      setState("playing");
    };
    sound.onended = () => end("ready");
    sound.onerror = () => end("failed");
    timer.current = window.setTimeout(() => end("failed"), 15000);
    setState("loading");
    // Trình duyệt chặn tự phát tiếng khi chưa có thao tác nào: để ứng viên tự bấm nghe.
    sound.play().catch(e => end(e.name === "NotAllowedError" ? "ready" : "failed"));
  }, [room, question, finish]);

  useEffect(() => {
    if (!enabled || !question) return;
    play();
    return () => {
      run.current++;
      window.clearTimeout(timer.current);
      audio.current?.pause();
      audio.current = undefined;
      setState(s => s === "failed" ? s : "ready");
    };
  }, [enabled, question, play]);

  return {state, busy: state === "loading" || state === "playing", play, stop};
}
