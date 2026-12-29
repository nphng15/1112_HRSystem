"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  getTranscript,
  submitAnswer,
  submitAudio,
  transcribeAudio,
  getAudioUrl,
  runFusion,
} from "@/lib/api";
import type { InterviewSession, AnswerResult } from "@/lib/types";

import DeviceCheck from "@/components/DeviceCheck";
import VideoAnswer from "@/components/VideoAnswer";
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
  const router = useRouter();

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
  const [sttLang, setSttLang] = useState<"en" | "vi" | "auto">("en");
  const [transcribing, setTranscribing] = useState(false);
  const [pendingAudio, setPendingAudio] = useState<{
    blob: Blob;
    url: string;
    durationMs: number;
  } | null>(null);

  const isVoiceMode = sess?.mode === "voice";
  // Phiên Video là màn hình của ứng viên: điểm và cảnh báo chỉ hiện trong báo cáo của HR.
  const isVideoMode = sess?.mode === "video";
  const [micRequest, setMicRequest] = useState(false);
  // null: Video luôn thử khi vào phòng, Voice chỉ thử khi chưa có câu trả lời nào
  const [deviceCheck, setDeviceCheck] = useState<boolean | null>(null);
  const checkingDevice = deviceCheck ?? (isVideoMode || !msgs.some((m) => m.speaker === "candidate"));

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
          sttLang,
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
  }, [input, sending, transcribing, done, session_id, typingStart, pasted, pendingAudio, sttLang, clearPendingAudio]);

  // Xử lý phản hồi từ Agent Engine
  function handleResult(r: AnswerResult & { anti_cheat?: any }) {
    if (r.anti_cheat?.flags?.length) {
      setErr(
        `Cảnh báo Anti-Cheat: Phát hiện hành vi ${r.anti_cheat.flags.join(", ")} (Tốc độ: ${r.anti_cheat.wpm} wpm)`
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
          setErr("Bản ghi âm rỗng — vui lòng nói rõ hơn rồi thử lại.");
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
          const r = await transcribeAudio(session_id, blob, sttLang);
          const transcript = (r.text || "").trim();
          if (!transcript) {
            setErr("Không nhận diện được giọng nói — vui lòng bấm Nói lại.");
          } else {
            setInput(transcript);
          }
        } catch (e: any) {
          setErr(e.message === "STT offline" ? "Dịch vụ STT ngoại tuyến — vui lòng kiểm tra Whisper STT." : e.message);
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
      setErr("Không thể truy cập Microphone trên thiết bị của bạn.");
    } finally {
      setMicRequest(false);
    }
  }

  const qCount = msgs.filter((m) => m.speaker === "agent").length;
  const voice = useQuestionVoice(
    session_id, qCount, (isVoiceMode || isVideoMode) && !checkingDevice && !done);
  const maxQ = (sess as any)?.max_questions || 6;

  return (
    <div className="flex h-full overflow-hidden">
      {/* Khung chat chính */}
      <div className="flex-1 flex flex-col min-w-0 bg-ink">
        {/* Header phòng phỏng vấn */}
        <header className="px-6 py-4 border-b border-edge bg-panel flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <Link
              href="/interviews"
              className="text-slate-400 hover:text-white transition-colors"
              title="Quay lại danh sách"
            >
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
              </svg>
            </Link>
            <div>
              <div className="text-sm font-semibold text-white flex items-center gap-2">
                <span>Phòng Vấn đáp Tác tử</span>
                <span className="badge bg-accent-muted text-accent-light border border-accent/30 font-mono text-[10px]">
                  SESSION #{session_id.slice(0, 8)}
                </span>
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                {sess?.job_title || "Vị trí tuyển dụng"} · {sess?.full_name || "Ứng viên"}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="text-right font-mono text-xs">
              <div className="text-slate-400 text-[11px]">
                {isVideoMode ? "Câu hỏi: " : "Tiến độ: "}
                <span className="text-white font-semibold">{isVideoMode ? qCount : `${qCount}/${maxQ}`}</span>
              </div>
              {!isVideoMode && (
                <div className="text-teal-light text-xs font-semibold">
                  S_Int: {sInt.toFixed(3)}
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Nội dung hội thoại (Transcript chat) */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {msgs.length === 0 ? (
            <div className="flex items-center justify-center h-full text-xs text-slate-500">
              Đang kết nối phiên phỏng vấn…
            </div>
          ) : (
            msgs.map((m, i) => (
              <MessageBubble
                key={i}
                m={isVideoMode ? { ...m, flag: false, s_interview: undefined } : m}
                index={i}
              />
            ))
          )}

          {sending && (
            <div className="flex items-center gap-2 text-xs text-slate-400 italic py-2 pl-2">
              <svg className="w-3.5 h-3.5 animate-spin text-accent-light" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
              </svg>
              Tác tử đang phân tích và soạn câu hỏi tiếp theo…
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Cảnh báo lỗi hoặc Discrepancy */}
        {err && (
          <div className="mx-6 mb-2 rounded border border-danger/40 bg-danger/10 px-3.5 py-2 text-xs text-danger-light flex items-center justify-between">
            <span>{err}</span>
            <button onClick={() => setErr("")} className="text-slate-400 hover:text-white">
              ✕
            </button>
          </div>
        )}

        {!isVideoMode && fused?.fusion?.is_discrepancy_flag && (
          <div className="mx-6 mb-2 rounded border border-danger/40 bg-danger/15 px-3.5 py-2.5 text-xs text-danger-light flex items-center justify-between font-medium">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-danger animate-pulse" />
              <span>
                CẢNH BÁO BẪY LỆCH PHA: Độ lệch Δ={fused.fusion.delta_pct}% ≥ 35%. Cần HR can thiệp kiểm tra transcript.
              </span>
            </div>
            <Link
              href={`/interviews/${session_id}/report`}
              className="underline text-white hover:text-danger-light text-[11px] ml-2 shrink-0"
            >
              Mở báo cáo
            </Link>
          </div>
        )}

        {/* Khung nhập liệu (Input & Audio Bar) */}
        <div className="p-4 border-t border-edge bg-panel shrink-0">
          {done && isVideoMode ? (
            <p className="p-2 text-xs text-teal-light">
              Buổi phỏng vấn đã hoàn tất. Cảm ơn bạn, câu trả lời đã được gửi đến nhà tuyển dụng. Bạn có thể đóng trang này.
            </p>
          ) : done ? (
            <div className="flex items-center justify-between p-2 bg-teal-muted border border-teal/30 rounded-md">
              <div className="flex items-center gap-2 text-xs text-teal-light font-medium">
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                </svg>
                Phiên phỏng vấn đã hoàn tất. Điểm số đã được tự động tính toán.
              </div>
              <button
                onClick={() => router.push(`/interviews/${session_id}/report`)}
                className="btn-primary text-xs"
              >
                Xem Báo Cáo Đánh Giá Toàn Diện
              </button>
            </div>
          ) : (isVoiceMode || isVideoMode) && checkingDevice ? (
            <DeviceCheck
              camera={isVideoMode}
              required={isVideoMode && deviceCheck === null}
              onDone={() => setDeviceCheck(false)}
            />
          ) : isVideoMode ? (
            <div className="space-y-3">
              <VideoAnswer
                sessionId={session_id}
                language={sttLang}
                question={qCount}
                voice={voice}
                onStale={loadSession}
                onCheckDevice={() => setDeviceCheck(true)}
                onAnswer={(text, result) => {
                  setErr("");
                  setMsgs((m) => [...m, { speaker: "candidate", content: text }]);
                  handleResult(result);
                }}
              />
              <label className="flex items-center gap-2 text-[11px] text-slate-400">
                Ngôn ngữ bạn nói
                <select
                  value={sttLang}
                  onChange={(e) => setSttLang(e.target.value as any)}
                  className="h-8 px-1.5 rounded-md border border-edge bg-ink text-slate-200 focus:outline-none focus:border-accent"
                >
                  <option value="en">Tiếng Anh</option>
                  <option value="vi">Tiếng Việt</option>
                  <option value="auto">Tự nhận diện</option>
                </select>
              </label>
            </div>
          ) : isVoiceMode ? (
            <div className="space-y-3">
              {(pendingAudio || transcribing) && (
                <div className="rounded-md border border-teal/30 bg-ink/80 p-3 space-y-2.5 text-xs">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span className="badge bg-teal-muted text-teal-light border border-teal/30 text-[10px] font-mono">
                        VOICE TRANSCRIPT (CHỈ ĐỌC)
                      </span>
                      {transcribing && (
                        <span className="text-slate-300 italic text-[11px]">
                          Đang chuyển giọng nói sang văn bản…
                        </span>
                      )}
                    </div>
                    {pendingAudio && !transcribing && (
                      <audio
                        controls
                        src={pendingAudio.url}
                        className="h-7 max-w-xs"
                      />
                    )}
                  </div>

                  {!transcribing && (
                    <div className="rounded border border-edge/70 bg-panel/80 px-3 py-2 text-xs text-slate-200 whitespace-pre-wrap select-text">
                      {input || (
                        <span className="text-slate-500 italic">
                          Không nhận diện được nội dung — hãy bấm "Nói lại".
                        </span>
                      )}
                    </div>
                  )}

                  {!transcribing && (
                    <div className="flex items-center justify-between gap-2 pt-0.5">
                      <span className="text-[11px] text-slate-400">
                        Chế độ Voice không cho sửa text trực tiếp. Nếu nhận diện sai, bấm <b>Nói lại</b>.
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            clearPendingAudio();
                            setInput("");
                            setErr("");
                          }}
                          disabled={sending}
                          className="btn-ghost h-8 px-3 text-xs border border-edge"
                        >
                          Nói lại
                        </button>
                        <button
                          type="button"
                          onClick={sendText}
                          disabled={sending || !pendingAudio || !input.trim()}
                          className="btn-primary h-8 px-4 text-xs"
                        >
                          {sending ? "Đang gửi…" : "Gửi câu trả lời"}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              <div className="flex items-center gap-2.5">
                <select
                  aria-label="Ngôn ngữ nhận diện giọng nói"
                  value={sttLang}
                  onChange={(e) => setSttLang(e.target.value as any)}
                  disabled={micRequest || recording || sending || transcribing}
                  className="h-10 w-16 px-1.5 rounded-md border border-edge bg-ink text-slate-200 text-[11px] font-mono shrink-0 focus:outline-none focus:border-accent"
                  title="Ngôn ngữ STT (Whisper)"
                >
                  <option value="en">EN</option>
                  <option value="vi">VI</option>
                  <option value="auto">Auto</option>
                </select>

                <button
                  type="button"
                  onClick={toggleMic}
                  disabled={(voice.busy && !recording) || micRequest || sending || transcribing}
                  className={`h-10 px-4 rounded-md flex items-center justify-center gap-2 text-xs font-medium transition-all duration-150 shrink-0 ${
                    recording
                      ? "bg-danger text-white animate-pulse shadow-md shadow-danger/30"
                      : "btn-primary"
                  }`}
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
                  <div className="flex items-center gap-2 h-10 px-3 bg-ink/60 rounded border border-danger/40 flex-1">
                    <span className="text-[11px] font-mono text-danger-light shrink-0">
                      ● {String(Math.floor(recSeconds / 60)).padStart(2, "0")}:
                      {String(recSeconds % 60).padStart(2, "0")}
                    </span>
                    <div className="flex items-end gap-0.5 h-7">
                      {waveAmps.map((v, idx) => (
                        <div
                          key={idx}
                          className="w-1 rounded-t bg-teal-light transition-all duration-75"
                          style={{ height: `${Math.max(4, v * 26)}px` }}
                        />
                      ))}
                    </div>
                  </div>
                ) : (
                  <span className="text-[11px] text-slate-400 flex flex-wrap items-center gap-x-3">
                    <QuestionVoiceControl voice={voice} />
                    Phiên phỏng vấn Voice — chỉ trả lời bằng giọng nói (không nhập text).{" "}
                    <button
                      type="button"
                      className="underline"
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
                className="inp flex-1 resize-none min-h-[2.5rem] max-h-28 py-2 text-xs font-sans"
                rows={1}
                placeholder="Nhập câu trả lời của ứng viên… (Nhấn Enter để gửi, Shift+Enter xuống dòng)"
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
                className="btn-primary h-10 px-5 text-xs shrink-0"
              >
                {sending ? "Đang gửi…" : "Gửi trả lời"}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Panel bên phải: Thông tin ứng viên & Giám sát Tác tử */}
      <aside className="w-72 shrink-0 border-l border-edge bg-panel p-5 space-y-5 overflow-y-auto hidden md:block">
        {/* Candidate Profile Card */}
        <div className="rounded-lg border border-edge bg-ink/70 p-4 space-y-3">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-full bg-accent/20 border border-accent/40 text-accent-light flex items-center justify-center text-sm font-bold font-mono">
              {(sess?.full_name || "C")[0].toUpperCase()}
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-white truncate">
                {sess?.full_name || "Ứng viên"}
              </div>
              <div className="text-[11px] text-slate-400 truncate">
                {sess?.job_title || "Vị trí tuyển dụng"}
              </div>
            </div>
          </div>

          <div className="pt-3 border-t border-edge/60 space-y-1.5 text-[11px] font-mono">
            <div className="flex justify-between">
              <span className="text-slate-500 font-sans">Trạng thái:</span>
              <span className="text-slate-200 capitalize">{sess?.status || "active"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500 font-sans">Chế độ vấn đáp:</span>
              <span className="text-slate-200 capitalize">{sess?.mode || "text"}</span>
            </div>
            {!isVideoMode && (
              <div className="flex justify-between pt-1 border-t border-edge/40">
                <span className="text-slate-400 font-sans">S_Interview hiện tại:</span>
                <span className="font-bold text-teal-light">{sInt.toFixed(3)}</span>
              </div>
            )}
          </div>
        </div>

        {isVideoMode ? (
          <div className="rounded-lg border border-edge bg-ink/50 p-4 space-y-2 text-[11px] text-slate-300 leading-relaxed">
            <div className="font-semibold text-white text-xs">Cách trả lời</div>
            <p>Mỗi câu hỏi ghi một video riêng, tối đa 3 phút.</p>
            <p>Bạn có thể xem lại và quay lại trước khi gửi.</p>
            <p>Nhìn vào camera và nói với âm lượng như lúc thử micro.</p>
          </div>
        ) : (
          <>
            {/* Hệ thống 3 Tác tử (Multi-Agent Info) */}
            <div className="rounded-lg border border-edge bg-ink/50 p-4 space-y-2.5 text-[11px]">
              <div className="font-semibold text-white text-xs flex items-center gap-1.5 pb-1 border-b border-edge">
                <svg className="w-3.5 h-3.5 text-accent-light" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                </svg>
                Bộ ba Tác tử Giám định
              </div>

              <div className="space-y-1">
                <span className="font-semibold text-slate-200 block">1. Interviewer Agent:</span>
                <p className="text-slate-400 text-[10px] leading-relaxed">
                  Sinh câu hỏi động bám sát CV + JD + cấp bậc thâm niên.
                </p>
              </div>

              <div className="space-y-1">
                <span className="font-semibold text-danger-light block">2. Inspector Agent:</span>
                <p className="text-slate-400 text-[10px] leading-relaxed">
                  Phát hiện và vô hiệu hóa tấn công Prompt Injection / trốn tránh câu hỏi.
                </p>
              </div>

              <div className="space-y-1">
                <span className="font-semibold text-teal-light block">3. Evaluator Agent:</span>
                <p className="text-slate-400 text-[10px] leading-relaxed">
                  Chấm điểm độc lập theo 4 tiêu chí: Liên quan, Đầy đủ, Mạch lạc, Chuẩn xác.
                </p>
              </div>
            </div>

            {/* Nút tắt xem báo cáo */}
            <Link
              href={`/interviews/${session_id}/report`}
              className="btn-ghost w-full text-center text-xs py-2 block"
            >
              Mở Báo cáo & Bằng chứng Giải trình
            </Link>
          </>
        )}
      </aside>
    </div>
  );
}

function MessageBubble({ m, index }: { m: ChatMsg; index: number }) {
  const isAgent = m.speaker === "agent";

  return (
    <div className={`flex gap-3 ${isAgent ? "justify-start" : "justify-end"}`}>
      {isAgent && (
        <div className="w-7 h-7 rounded-md bg-accent/20 border border-accent/40 text-accent-light flex items-center justify-center text-xs font-bold shrink-0 mt-0.5">
          AI
        </div>
      )}

      <div
        className={`max-w-[80%] rounded-lg px-4 py-3 text-xs leading-relaxed transition-all shadow-sm ${
          isAgent
            ? "bg-panel border border-edge text-slate-200"
            : m.flag
            ? "bg-danger-muted border border-danger/50 text-slate-100"
            : "bg-panelLight border border-edgeStrong text-slate-100"
        }`}
      >
        <div className="flex items-center justify-between gap-4 mb-1.5 pb-1 border-b border-white/5">
          <span
            className={`text-[10px] font-semibold tracking-wider uppercase font-mono ${
              isAgent ? "text-accent-light" : m.flag ? "text-danger-light" : "text-teal-light"
            }`}
          >
            {isAgent ? "Interviewer Agent" : "Ứng viên"}
          </span>

          <span className="text-[10px] text-slate-500 font-mono">#{index + 1}</span>
        </div>

        {m.flag && (
          <div className="mb-2 rounded bg-danger/20 border border-danger/40 px-2 py-1 text-[10px] font-semibold text-danger-light flex items-center gap-1.5">
            <svg className="w-3.5 h-3.5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
            BỊ CHẶN BỞI INSPECTOR: {m.reason || "Phát hiện Prompt Injection / Evasion"}
          </div>
        )}

        <div className="whitespace-pre-wrap">{m.content}</div>

        {!isAgent && m.audio_id && (
          <div className="mt-2.5 pt-2 border-t border-white/10 space-y-1">
            <span className="text-[10px] font-mono text-slate-400 flex items-center gap-1">
              <span className="h-1.5 w-1.5 rounded-full bg-teal-light" />
              Bản ghi âm gốc (Voice Raw)
            </span>
            <audio
              controls
              preload="metadata"
              src={getAudioUrl(m.audio_id)}
              className="w-full h-8 max-w-xs"
            />
          </div>
        )}

        {!isAgent && m.s_interview != null && !m.flag && (
          <div className="mt-2 pt-1.5 border-t border-white/5 flex items-center justify-end gap-1.5 text-[10px] font-mono text-teal-light">
            <span>Evaluator score:</span>
            <b>{m.s_interview.toFixed(3)}</b>
          </div>
        )}
      </div>

      {!isAgent && (
        <div className="w-7 h-7 rounded-md bg-teal/20 border border-teal/40 text-teal-light flex items-center justify-center text-xs font-bold shrink-0 mt-0.5">
          UV
        </div>
      )}
    </div>
  );
}
