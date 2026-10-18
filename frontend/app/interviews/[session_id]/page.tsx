"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  getTranscript, submitAnswer, submitAudio, runFusion, getEvaluation,
} from "@/lib/api";
import type { Transcript, InterviewSession, AnswerResult } from "@/lib/types";

interface ChatMsg {
  speaker: "agent"| "candidate";
  content: string;
  flag?: boolean;
  reason?: string;
  s_interview?: number;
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
  const [typingStart, setTypingStart] = useState<number | null>(null);  // C3
  const [pasted, setPasted] = useState(false);                          // C3
  const bottomRef = useRef<HTMLDivElement>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioCtxRef = useRef<AudioContext | null>(null);                // C6
  const analyserRef = useRef<AnalyserNode | null>(null);
  const waveRef = useRef<number[]>([]);

  // tải transcript hiện có
  useEffect(() => {
    if (!session_id) return;
    getTranscript(session_id)
      .then((r) => {
        setSess(r.session);
        const list: ChatMsg[] = r.transcript.map((t) => ({
          speaker: t.speaker, content: t.content,
          flag: t.injection_flag, reason: t.injection_reason,
          s_interview: t.scores?.s_interview,
        }));
        setMsgs(list);
        setDone(r.session.status === "completed");
        const evals = r.evaluations.filter((e) => e.s_interview != null);
        if (evals.length) setSInt(evals[evals.length - 1].s_interview || 0);
      })
      .catch((e) => setErr(e.message));
  }, [session_id]);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth"}); }, [msgs]);

  const sendText = useCallback(async () => {
    const text = input.trim();
    if (!text || sending || done) return;
    setSending(true); setErr("");
    setMsgs((m) => [...m, { speaker: "candidate", content: text }]);
    // C3 — metadata cadence/typing để anti-cheat
    const meta = {
      duration_ms: typingStart ? Date.now() - typingStart : undefined,
      paste_used: pasted || undefined,
      word_count: text.split(/\s+/).length,
    };
    setInput(""); setTypingStart(null); setPasted(false);
    try {
      const r = await submitAnswer(session_id, text, meta);
      handleResult(r);
    } catch (e: any) { setErr(e.message); }
    setSending(false);
  }, [input, sending, done, session_id, typingStart, pasted]);

  function handleResult(r: AnswerResult & { anti_cheat?: any }) {
    // C3 — hiển thị anti-cheat badge nếu phát hiện paste/gõ nhanh
    if (r.anti_cheat?.flags?.length) {
      setErr(`⚠ Anti-cheat: ${r.anti_cheat.flags.join(", ")} — flagged for HR review`);
    }
    if (r.flagged) {
      setMsgs((m) => {
        const c = [...m];
        const i = c.map((x, j) => ({ ...x, j })).filter((x) => x.speaker === "candidate").pop()?.j;
        if (i != null) c[i] = { ...c[i], flag: true, reason: r.flag_type };
        return c;
      });
    }
    if (r.next_question) {
      setMsgs((m) => [...m, { speaker: "agent", content: r.next_question! }]);
    }
    setSInt(r.s_interview || 0);
    if (r.done) {
      setDone(true);
      runFusion(session_id).then(setFused).catch(() => setFused(null));
    }
  }

  async function toggleMic() {
    if (recording) {
      recRef.current?.stop();
      setRecording(false);
      audioCtxRef.current?.close();
      audioCtxRef.current = null;
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunksRef.current = []; waveRef.current = [];
      rec.ondataavailable = (e) => e.data.size && chunksRef.current.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm"});
        setSending(true); setErr("");
        setMsgs((m) => [...m, { speaker: "candidate", content: "[voice answer…]"}]);
        try {
          const r = await submitAudio(session_id, blob);
          setMsgs((m) => {
            const c = [...m];
            const i = c.map((x, j) => ({ ...x, j })).filter((x) => x.speaker === "candidate").pop()?.j;
            if (i != null) c[i] = { speaker: "candidate", content: r.text || "(no speech)"};
            return c;
          });
          if (r.answer_result) handleResult(r.answer_result);
        } catch (e: any) {
          setErr(e.message === "STT offline"? "STT backend offline — dùng text.": e.message);
          setMsgs((m) => m.filter((x) => x.content !== "[voice answer…]"));
        }
        setSending(false);
      };
      rec.start();
      recRef.current = rec;
      setRecording(true);
      // C6 — waveform preview qua Web Audio AnalyserNode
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
          const amp = Math.max(...Array.from(buf).map(v => Math.abs(v - 128))) / 128;
          waveRef.current.push(amp);
          requestAnimationFrame(tick);
        };
        tick();
      } catch { /* waveform optional */ }
    } catch {
      setErr("Không truy cập được microphone.");
    }
  }

  const qCount = msgs.filter((m) => m.speaker === "agent").length;
  const maxQ = sess ? (sess as any).max_questions || 6 : 6;

  return (
    <div className="flex h-full">{/* khung chat chính */}
      <div className="flex-1 flex flex-col"><header className="px-5 py-3 border-b border-edge bg-panel flex items-center justify-between"><div><div className="font-semibold text-white">Virtual Interview Room</div><div className="text-xs text-slate-400">{sess?.job_title || "…"} · {sess?.full_name || ""}
            </div></div><div className="text-right text-xs text-slate-400"><div>Q {qCount}/{maxQ}</div><div className="font-mono text-cyan">s_int {sInt.toFixed(3)}</div></div></header>{/* transcript */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">{msgs.map((m, i) => <Bubble key={i} m={m} />)}
          {sending && <div className="text-xs text-slate-500 italic">Agent đang gõ…</div>}
          <div ref={bottomRef} /></div>{err && <div className="mx-5 mb-2 rounded bg-danger/15 text-danger px-3 py-2 text-xs">{err}</div>}

        {fused?.fusion?.is_discrepancy_flag && (
          <div className="mx-5 mb-2 rounded bg-danger/15 text-danger px-3 py-2 text-xs font-semibold">DISCREPANCY ALERT — Δ={fused.fusion.delta_pct}% ≥ 35%. HR review transcript.
          </div>)}

        {/* input */}
        <div className="p-4 border-t border-edge bg-panel">{done ? (
            <div className="flex items-center justify-between"><div className="text-sm text-emerald-400 font-medium"> Phiên kết thúc — đã chấm điểm</div><button onClick={() => router.push(`/interviews/${session_id}/report`)}
                className="btn-primary text-xs">Xem report </button></div>) : (
            <div className="flex items-end gap-2"><button onClick={toggleMic} title={recording ? "Stop": "Voice answer"}
                className={`h-10 w-10 rounded-full flex items-center justify-center text-lg transition-colors ${
                  recording ? "bg-danger animate-pulse": "bg-edge hover:bg-accent/20"}`}>{recording ? "": ""}
              </button>{recording && <Waveform data={waveRef.current} />}   {/* C6 */}
              <textarea
                className="inp flex-1 resize-none h-10 py-2"placeholder="Nhập câu trả lời…"value={input}
                onChange={(e) => {
                  if (typingStart == null && e.target.value) setTypingStart(Date.now());
                  setInput(e.target.value);
                }}
                onPaste={() => setPasted(true)}            // C3 paste detect
                onKeyDown={(e) => e.key === "Enter"&& !e.shiftKey && (e.preventDefault(), sendText())}
                disabled={sending}
              /><button onClick={sendText} disabled={sending || !input.trim()}
                className="h-10 rounded-md bg-accent px-4 text-sm font-medium text-white disabled:opacity-50">{sending ? "…": "Gửi"}
              </button></div>)}
        </div></div>{/* panel phải: candidate card + guide */}
      <aside className="w-64 shrink-0 border-l border-edge bg-panel p-4 space-y-4 overflow-y-auto"><div className="rounded-lg border border-edge bg-ink p-4"><div className="h-12 w-12 rounded-full bg-accent/20 text-accent flex items-center justify-center text-lg font-bold">{(sess?.full_name || "C")[0]}
          </div><div className="mt-2 font-semibold text-white text-sm">{sess?.full_name || "Candidate"}</div><div className="text-xs text-slate-400">{sess?.job_title || ""}</div><div className="mt-3 space-y-1 text-[11px] text-slate-400"><div>Status: <span className="text-slate-300">{sess?.status || "active"}</span></div><div>Mode: <span className="text-slate-300">{sess?.mode || "text"}</span></div><div>S_Interview: <span className="font-mono text-cyan">{sInt.toFixed(3)}</span></div></div></div><div className="rounded-lg border border-edge bg-ink p-3 text-[11px] text-slate-400 space-y-1.5"><div className="font-semibold text-white text-xs">Cơ chế Multi-Agent</div><div> <b>Interviewer</b> — sinh câu hỏi động theo CV+JD</div><div> <b>Inspector</b> — chặn prompt injection / evasion</div><div> <b>Evaluator</b> — chấm 4 tiêu chí 0–1</div><div className="pt-1 border-t border-edge/50">Câu trả lời bị flag sẽ <span className="text-danger">đỏ</span> và không cộng điểm.
          </div></div></aside></div>);
}

// C6 — mini live waveform khi đang ghi âm
function Waveform({ data }: { data: number[] }) {
  const bars = data.slice(-30);
  return (
    <div className="flex items-end gap-0.5 h-10 px-1">{bars.map((v, i) => (
        <div key={i} className="w-1 rounded-t bg-cyan/80"style={{ height: `${4 + v * 36}px` }} />))}
      {bars.length === 0 && <div className="text-[10px] text-slate-500">…</div>}
    </div>);
}

function Bubble({ m }: { m: ChatMsg }) {
  const agent = m.speaker === "agent";
  return (
    <div className={`flex ${agent ? "justify-start": "justify-end"}`}><div className={`max-w-[72%] rounded-lg px-4 py-2.5 text-sm leading-relaxed ${
        agent
          ? "bg-panel border border-edge text-slate-200": m.flag
            ? "bg-danger/15 border border-danger/40 text-slate-200": "bg-accent/15 border border-accent/30 text-slate-100"}`}>{m.flag && (
          <div className="text-[10px] font-semibold text-danger mb-1">FLAGGED{m.reason ? ` — ${m.reason}` : ""}
          </div>)}
        {m.content}
        {!agent && m.s_interview != null && (
          <div className="mt-1 text-[10px] text-slate-400 font-mono">score {m.s_interview.toFixed(3)}</div>)}
      </div></div>);
}
