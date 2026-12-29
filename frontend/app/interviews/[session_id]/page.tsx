"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  getTranscript,
  submitAnswer,
  submitAudio,
  transcribeAudio,
  getAudioUrl,
  runFusion,
  staffPath,
} from "@/lib/api";
import type { InterviewSession, AnswerResult } from "@/lib/types";

import { Loading, Notice, Spinner, StatusBadge, flagReason, score } from "@/components/ui";
import DeviceCheck from "@/components/DeviceCheck";
import QuestionVoiceControl from "@/components/QuestionVoiceControl";
import { useQuestionVoice } from "@/lib/useQuestionVoice";

interface ChatMsg {
  speaker: "agent" | "candidate";
  content: string;
  flag?: boolean;
  reason?: string;
  s_interview?: number;
  audio_id?: string | null;
}

export default function InterviewRoomPage() {
  const { session_id } = useParams<{ session_id: string }>();

  const [sess, setSess] = useState<InterviewSession | null>(null);
  const [msgs, setMsgs] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState(false);
  const [done, setDone] = useState(false);
  const [sInt, setSInt] = useState(0);
  const [err, setErr] = useState("");
  const [fused, setFused] = useState<any>(null);

  // Anti-cheat metadata
  const [typingStart, setTypingStart] = useState<number | null>(null);
  const [pasted, setPasted] = useState(false);

  const bottomRef = useRef<HTMLDivElement>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const recStartRef = useRef<number>(0);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const [waveAmps, setWaveAmps] = useState<number[]>([]);
  const [recSeconds, setRecSeconds] = useState<number>(0);
  const [transcribing, setTranscribing] = useState(false);
  const [pendingAudio, setPendingAudio] = useState<{
    blob: Blob;
    url: string;
    durationMs: number;
  } | null>(null);

  const isVoiceMode = sess?.mode === "voice";
  // Phiên Video do ứng viên trả lời qua link riêng; HR chỉ xem ở đây.
  const isVideoMode = sess?.mode === "video";
  const [micRequest, setMicRequest] = useState(false);
  // null: chỉ thử khi chưa có câu trả lời nào
  const [deviceCheck, setDeviceCheck] = useState<boolean | null>(null);
  const checkingDevice = deviceCheck ?? !msgs.some((m) => m.speaker === "candidate");

  const clearPendingAudio = useCallback(() => {
    setPendingAudio((prev) => {
      if (prev?.url) URL.revokeObjectURL(prev.url);
      return null;
    });
    if (sess?.mode === "voice") {
      setInput("");
    }
  }, [sess?.mode]);

  // Tải transcript và thông tin phiên
  const loadSession = useCallback(() => {
    if (!session_id) return;
    getTranscript(session_id)
      .then((r) => {
        setSess(r.session);
        const list: ChatMsg[] = r.transcript.map((t) => ({
          speaker: t.speaker,
          content: t.content,
          flag: t.injection_flag,
          reason: t.injection_reason,
          s_interview: t.scores?.s_interview,
          audio_id: t.audio_id,
        }));
        setMsgs(list);
        setDone(r.session.status === "completed");

        const evals = r.evaluations.filter((e) => e.s_interview != null);
        if (evals.length > 0) {
          setSInt(evals[evals.length - 1].s_interview || 0);
        }
      })
      .catch((e) => setErr(e.message));
  }, [session_id]);

  useEffect(loadSession, [loadSession]);

  useEffect(() => {
    if (!recording) {
      setRecSeconds(0);
      return;
    }
    const id = setInterval(() => {
      setRecSeconds(Math.floor((Date.now() - recStartRef.current) / 1000));
    }, 500);
    return () => clearInterval(id);
  }, [recording]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, sending]);

  // Gửi câu trả lời (văn bản thuần HOẶC transcript đã sửa kèm bản ghi âm gốc)
  const sendText = useCallback(async () => {
    const text = input.trim();
    if (!text || sending || transcribing || done) return;

    setSending(true);
    setErr("");
    setMsgs((m) => [...m, { speaker: "candidate", content: text }]);

    const audioToSend = pendingAudio;
    const meta = {
      duration_ms: typingStart ? Date.now() - typingStart : undefined,
      paste_used: pasted || undefined,
      word_count: text.split(/\s+/).length,
    };

    setInput("");
    setTypingStart(null);
    setPasted(false);
    clearPendingAudio();

    try {
      if (audioToSend) {
        const r = await submitAudio(
          session_id,
          audioToSend.blob,
          audioToSend.durationMs,
          text
        );
        if (r.audio_id) {
          setMsgs((m) => {
            const c = [...m];
            const i = c
              .map((x, j) => ({ ...x, j }))
              .filter((x) => x.speaker === "candidate")
              .pop()?.j;
            if (i != null) {
              c[i] = { ...c[i], audio_id: r.audio_id };
            }
            return c;
          });
        }
        if (r.answer_result) handleResult(r.answer_result);
      } else {
        const r = await submitAnswer(session_id, text, meta);
        handleResult(r);
      }
    } catch (e: any) {
      setErr(e.message);
    }
    setSending(false);
  }, [input, sending, transcribing, done, session_id, typingStart, pasted, pendingAudio, clearPendingAudio]);

  // Xử lý phản hồi từ Agent Engine
  function handleResult(r: AnswerResult & { anti_cheat?: any }) {
    if (r.anti_cheat?.flags?.length) {
      setErr(
        `Câu trả lời được đánh dấu để HR xem lại: ${r.anti_cheat.flags.map((f: string) => f === "paste" ? "có dán văn bản" : "gõ nhanh bất thường").join(", ")} (${r.anti_cheat.wpm} từ/phút).`
      );
    }

    if (r.flagged) {
      setMsgs((m) => {
        const c = [...m];
        const i = c
          .map((x, j) => ({ ...x, j }))
          .filter((x) => x.speaker === "candidate")
          .pop()?.j;
        if (i != null) {
          c[i] = { ...c[i], flag: true, reason: r.flag_type };
        }
        return c;
      });
    }

    if (r.next_question) {
      setMsgs((m) => [...m, { speaker: "agent", content: r.next_question! }]);
    }

    if (r.s_interview != null) {
      setSInt(r.s_interview);
    }

    if (r.done) {
      setDone(true);
      runFusion(session_id)
        .then(setFused)
        .catch(() => setFused(null));
    }
  }

  // Thu âm Voice Answer qua STT
  async function toggleMic() {
    if (recording) {
      recRef.current?.stop();
      setRecording(false);
      audioCtxRef.current?.close();
      audioCtxRef.current = null;
      return;
    }

    try {
      setMicRequest(true);
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredMime =
        typeof MediaRecorder !== "undefined" &&
        MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : typeof MediaRecorder !== "undefined" &&
            MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";
      const rec = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);
      chunksRef.current = [];
      recStartRef.current = Date.now();
      setWaveAmps([]);

      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const durationMs = Math.max(0, Date.now() - recStartRef.current);
        const mime = rec.mimeType || preferredMime || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: mime });
        if (blob.size === 0) {
          setErr("Bản ghi không có tiếng. Bạn kiểm tra micro rồi ghi lại.");
          return;
        }

        // Lưu bản ghi tạm để nghe thử và đính kèm khi bấm Gửi
        const localUrl = URL.createObjectURL(blob);
        setPendingAudio((prev) => {
          if (prev?.url) URL.revokeObjectURL(prev.url);
          return { blob, url: localUrl, durationMs };
        });

        setTranscribing(true);
        setErr("");
        setInput("");
        try {
          const r = await transcribeAudio(session_id, blob);
          const transcript = (r.text || "").trim();
          if (!transcript) {
            setErr("Không nghe ra lời nói. Bạn bấm Nói lại.");
          } else {
            setInput(transcript);
          }
        } catch (e: any) {
          setErr(e.message === "STT offline" ? "Máy chủ chưa bật nhận dạng giọng nói (Whisper)." : e.message);
        }
        setTranscribing(false);
      };

      rec.start(250);
      recRef.current = rec;
      setRecording(true);

      // Web Audio AnalyserNode live waveform
      try {
        const ctx = new AudioContext();
        const src = ctx.createMediaStreamSource(stream);
        const an = ctx.createAnalyser();
        an.fftSize = 256;
        src.connect(an);
        audioCtxRef.current = ctx;
        analyserRef.current = an;

        const buf = new Uint8Array(an.frequencyBinCount);
        const tick = () => {
          if (!analyserRef.current) return;
          analyserRef.current.getByteTimeDomainData(buf);
          const amp = Math.max(...Array.from(buf).map((v) => Math.abs(v - 128))) / 128;
          setWaveAmps((prev) => [...prev.slice(-25), amp]);
          requestAnimationFrame(tick);
        };
        tick();
      } catch {
        /* Optional Waveform */
      }
    } catch {
      setErr("Không mở được micro. Kiểm tra quyền truy cập của trình duyệt.");
    } finally {
      setMicRequest(false);
    }
  }

  const qCount = msgs.filter((m) => m.speaker === "agent").length;
  const voice = useQuestionVoice(
    staffPath(session_id), qCount, isVoiceMode && !checkingDevice && !done);
  const maxQ = (sess as any)?.max_questions || 6;

  return (
    <div className="flex h-full flex-col">
      <header className="shrink-0 border-b border-edge bg-panel">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-4 sm:px-6">
          <div className="min-w-[12rem] flex-1">
            <Link href="/interviews" className="text-xs link">Về danh sách phỏng vấn</Link>
            <h1 className="break-words text-xl font-semibold text-strong">{sess?.full_name || "Ứng viên"}</h1>
            <p className="text-slate-400">{sess?.job_title}</p>
          </div>
          {sess && <StatusBadge session={done ? { ...sess, status: "completed" } : sess} />}
          <dl className="flex gap-6">
            <div><dt className="text-xs text-slate-400">Câu hỏi</dt><dd className="font-semibold tabular-nums text-strong">{isVideoMode ? qCount : `${qCount}/${maxQ}`}</dd></div>
            <div><dt className="text-xs text-slate-400">Điểm phỏng vấn</dt><dd className="font-semibold tabular-nums text-strong">{score(sInt)}</dd></div>
          </dl>
          {done && <Link href={`/interviews/${session_id}/report`} className="btn-primary">Xem báo cáo</Link>}
        </div>
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-4xl space-y-4 p-4 sm:p-6">
          {msgs.length === 0 ? <Loading>Đang mở phiên phỏng vấn…</Loading> : msgs.map((m, i) => <MessageBubble key={i} m={m} />)}
          {sending && <p role="status" className="flex items-center gap-2 text-slate-400"><Spinner /> Đang chấm và soạn câu hỏi tiếp theo…</p>}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="shrink-0 border-t border-edge bg-panel">
        <div className="mx-auto max-w-4xl space-y-3 p-4 sm:px-6">
          {err && <Notice error onClose={() => setErr("")}>{err}</Notice>}
          {fused?.fusion?.is_discrepancy_flag && (
            <Notice error>Điểm CV và điểm phỏng vấn lệch {fused.fusion.delta_pct}%, vượt ngưỡng 35%. Hãy đọc lại các câu trả lời trong báo cáo.</Notice>
          )}
          {done ? (
            <p>Ứng viên đã trả lời xong và có điểm tổng.</p>
          ) : isVideoMode ? (
            <p>
              Ứng viên trả lời phiên này qua link riêng. Lấy link ở{" "}
              <Link href="/interviews" className="link">danh sách phỏng vấn</Link>.
            </p>
          ) : isVoiceMode && checkingDevice ? (
            <DeviceCheck camera={false} required={false} onDone={() => setDeviceCheck(false)} />
          ) : isVoiceMode ? (
            <div className="space-y-3">
              {(pendingAudio || transcribing) && (
                <div className="space-y-3 rounded-md bg-panelLight p-4">
                  {transcribing ? (
                    <p role="status" className="flex items-center gap-2"><Spinner /> Đang chép lời…</p>
                  ) : <>
                    <p className="whitespace-pre-wrap text-strong">{input || "Không nghe ra lời nói. Bạn bấm Nói lại."}</p>
                    {pendingAudio && <audio controls src={pendingAudio.url} className="h-9 w-full max-w-sm" />}
                    <p className="text-xs text-slate-400">Bạn không sửa được bản chép lời. Nếu sai, bấm Nói lại.</p>
                    <div className="flex gap-2">
                      <button type="button" onClick={sendText} disabled={sending || !pendingAudio || !input.trim()} className="btn-primary">
                        {sending ? "Đang gửi…" : "Gửi câu trả lời"}
                      </button>
                      <button type="button" onClick={() => { clearPendingAudio(); setInput(""); setErr(""); }} disabled={sending} className="btn-ghost">Nói lại</button>
                    </div>
                  </>}
                </div>
              )}
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={toggleMic}
                  disabled={(voice.busy && !recording) || micRequest || sending || transcribing}
                  className={`shrink-0 ${recording ? "btn-danger" : "btn-primary"}`}
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
                  </svg>
                  {recording
                    ? "Dừng ghi âm"
                    : pendingAudio
                    ? "Ghi âm lại"
                    : "Bấm để nói"}
                </button>

                {recording ? (
                  <div className="flex items-center gap-2 h-10 px-3 flex-1 overflow-hidden rounded-md bg-danger-muted">
                    <span className="text-xs tabular-nums text-danger-light shrink-0">
                      ● {String(Math.floor(recSeconds / 60)).padStart(2, "0")}:
                      {String(recSeconds % 60).padStart(2, "0")}
                    </span>
                    <div className="flex items-end gap-0.5 h-7">
                      {waveAmps.map((v, idx) => (
                        <div
                          key={idx}
                          className="w-1 rounded-t bg-danger"
                          style={{ height: `${Math.max(4, v * 26)}px` }}
                        />
                      ))}
                    </div>
                  </div>
                ) : (
                  <span className="text-xs text-slate-400 flex flex-wrap items-center gap-x-3">
                    <QuestionVoiceControl voice={voice} />
                    Trả lời bằng giọng nói.
                    <button
                      type="button"
                      className="link"
                      disabled={micRequest || sending || transcribing || !!pendingAudio}
                      onClick={() => setDeviceCheck(true)}
                    >
                      Thử lại thiết bị
                    </button>
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div className="flex items-end gap-2.5">
              <textarea
                className="inp max-h-28 min-h-[2.5rem] flex-1 resize-none"
                rows={1}
                placeholder="Nhập câu trả lời. Enter để gửi, Shift+Enter để xuống dòng."
                value={input}
                onChange={(e) => {
                  if (typingStart == null && e.target.value) {
                    setTypingStart(Date.now());
                  }
                  setInput(e.target.value);
                }}
                onPaste={() => setPasted(true)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendText();
                  }
                }}
                disabled={sending}
              />

              <button
                type="button"
                onClick={sendText}
                disabled={sending || !input.trim()}
                className="btn-primary shrink-0"
              >
                {sending ? "Đang gửi…" : "Gửi trả lời"}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function MessageBubble({ m }: { m: ChatMsg }) {
  const isAgent = m.speaker === "agent";
  return (
    <div className={`rounded-lg p-4 ${isAgent ? "border border-edge bg-panel sm:mr-16" : `ml-6 sm:ml-16 ${m.flag ? "bg-danger-muted" : "bg-accent-muted"}`}`}>
      <div className="mb-1 flex flex-wrap justify-between gap-x-4 text-xs text-slate-400">
        <span>{isAgent ? "Người phỏng vấn AI" : "Ứng viên"}</span>
        {!isAgent && m.s_interview != null && !m.flag && <span>Điểm nội dung <b className="tabular-nums text-strong">{score(m.s_interview)}</b></span>}
      </div>
      {m.flag && <p className="mb-2 font-medium text-danger-light">Bị gắn cờ: {flagReason(m.reason)}</p>}
      <p className={`whitespace-pre-wrap break-words leading-relaxed ${isAgent ? "text-strong" : ""}`}>{m.content}</p>
      {!isAgent && m.audio_id && <audio controls preload="metadata" src={getAudioUrl(m.audio_id)} className="mt-3 h-9 w-full max-w-sm" />}
    </div>
  );
}
