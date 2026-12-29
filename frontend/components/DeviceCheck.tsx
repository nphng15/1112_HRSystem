"use client";
import { useEffect, useRef, useState } from "react";
import { answerAudio, answerVideo } from "@/lib/media";

type Phase = "idle" | "request" | "ready" | "listen" | "result";
type Verdict = { good: boolean; text: string };

const SECONDS = 5;
// Mức giọng nói (dBFS) của 90% clip RecruitView dùng để huấn luyện eGeMAPS.
// Ngoài khoảng này kết quả độ tự tin dễ lệch dù cách nói không đổi.
const QUIET = -33;
const LOUD = -22;

/** RMS của các khung 20 ms có tiếng nói; null khi không có tiếng nói. */
function speechLevel(samples: Float32Array, rate: number) {
  const size = Math.round(rate / 50);
  const rms: number[] = [];
  for (let start = 0; start + size <= samples.length; start += size) {
    let sum = 0;
    for (let i = start; i < start + size; i++) sum += samples[i] * samples[i];
    rms.push(Math.sqrt(sum / size));
  }
  const top = [...rms].sort((a, b) => a - b)[Math.floor(rms.length * 0.95)] ?? 0;
  if (top < 0.001) return null; // -60 dBFS
  const active = rms.filter(r => r > top * 10 ** (-30 / 20));
  return 10 * Math.log10(active.reduce((sum, r) => sum + r * r, 0) / active.length);
}

function judge(level: number | null): Verdict {
  if (level === null) return {good: false, text: "Không nghe thấy giọng nói. Kiểm tra micro có bị tắt tiếng hoặc chọn nhầm thiết bị không."};
  if (level < QUIET) return {good: false, text: "Giọng nói quá nhỏ. Hãy ngồi gần micro hơn hoặc tăng âm lượng micro trong cài đặt máy."};
  if (level > LOUD) return {good: false, text: "Giọng nói quá to. Hãy ngồi xa micro hơn hoặc giảm âm lượng micro trong cài đặt máy."};
  return {good: true, text: "Âm lượng phù hợp. Hãy nghe lại, nếu rõ tiếng và không ồn thì vào phỏng vấn."};
}

type Props = {
  camera: boolean;    // phiên Video: cần cả camera và lời đồng ý ghi hình
  required: boolean;  // chưa thử lần nào trong phiên Video
  onDone: () => void;
};

export default function DeviceCheck({camera, required, onDone}: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [meter, setMeter] = useState(0);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [playback, setPlayback] = useState<string>();
  const preview = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const audio = useRef<AudioContext | null>(null);
  const url = useRef<string>();
  const frame = useRef(0);
  const timer = useRef<number>();
  const generation = useRef(0);

  function release() {
    generation.current++;
    window.clearTimeout(timer.current);
    cancelAnimationFrame(frame.current);
    stream.current?.getTracks().forEach(t => t.stop());
    stream.current = null;
    audio.current?.close();
    audio.current = null;
    if (url.current) URL.revokeObjectURL(url.current);
    url.current = undefined;
  }

  function fail(message: string) {
    release();
    setPhase("idle");
    setError(message);
  }

  useEffect(() => {
    const leave = () => fail("");
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      release();
    };
  }, []);

  async function open() {
    release();
    const id = generation.current;
    setPhase("request");
    setError("");
    setVerdict(null);
    setPlayback(undefined);
    try {
      const media = await navigator.mediaDevices.getUserMedia({audio: answerAudio, video: camera && answerVideo});
      if (id !== generation.current) return media.getTracks().forEach(t => t.stop());
      stream.current = media;
      media.getTracks().forEach(t => {
        t.onended = () => {
          if (id === generation.current) fail("Thiết bị đã ngắt kết nối. Hãy cắm lại rồi thử lại.");
        };
      });
      if (preview.current) preview.current.srcObject = camera ? media : null;
      const ctx = audio.current = new AudioContext();
      const analyser = ctx.createAnalyser();
      ctx.createMediaStreamSource(media).connect(analyser);
      const buffer = new Float32Array(analyser.fftSize);
      const tick = () => {
        analyser.getFloatTimeDomainData(buffer);
        const db = 10 * Math.log10(buffer.reduce((sum, v) => sum + v * v, 0) / buffer.length + 1e-9);
        setMeter(Math.max(0, Math.min(100, (db + 60) * (100 / 60))));
        frame.current = requestAnimationFrame(tick);
      };
      tick();
      setPhase("ready");
    } catch {
      if (id !== generation.current) return;
      fail(camera
        ? "Không mở được camera hoặc micro. Kiểm tra quyền truy cập của trình duyệt rồi thử lại."
        : "Không mở được micro. Kiểm tra quyền truy cập của trình duyệt.");
    }
  }

  function listen() {
    const media = stream.current;
    if (!media) return;
    const id = generation.current;
    setPhase("listen");
    setVerdict(null);
    try {
      const chunks: Blob[] = [];
      const rec = new MediaRecorder(new MediaStream(media.getAudioTracks()));
      rec.ondataavailable = e => chunks.push(e.data);
      rec.onstop = async () => {
        if (id !== generation.current || !audio.current) return;
        const clip = new Blob(chunks, {type: rec.mimeType});
        try {
          const sound = await audio.current.decodeAudioData(await clip.arrayBuffer());
          if (id !== generation.current) return;
          setVerdict(judge(speechLevel(sound.getChannelData(0), sound.sampleRate)));
          if (url.current) URL.revokeObjectURL(url.current);
          url.current = URL.createObjectURL(clip);
          setPlayback(url.current);
          setPhase("result");
        } catch {
          if (id === generation.current) fail("Không đọc được đoạn thử. Hãy thử lại.");
        }
      };
      rec.start();
      timer.current = window.setTimeout(() => rec.state === "recording" && rec.stop(), SECONDS * 1000);
    } catch {
      fail("Trình duyệt không ghi âm được. Hãy dùng Chrome hoặc Edge bản mới.");
    }
  }

  function done() {
    release();
    onDone();
  }

  const live = phase === "ready" || phase === "listen" || phase === "result";
  return (
    <section className="space-y-3 text-sm text-slate-300">
      <div>
        <h2 className="text-base font-semibold text-strong">Thử thiết bị trước khi trả lời</h2>
        {camera && (
          <p className="mt-1">
            Buổi phỏng vấn này ghi hình và ghi tiếng từng câu trả lời để chép lời, chấm nội dung và đánh giá
            thử nghiệm độ tự tin (không tính vào điểm tuyển dụng). Video bị xóa sau khi chấm xong; nếu bạn bỏ dở,
            video bị xóa sau 24 giờ. Bản chép lời và kết quả được lưu lại cho nhà tuyển dụng,
            kèm thời gian bạn im lặng trước khi nói và số lần bạn rời khỏi trang này khi đang trả lời.
          </p>
        )}
        <p className="mt-1">Đoạn thử dưới đây chỉ nằm trên máy của bạn, không được gửi đi hay lưu lại.</p>
      </div>

      <video ref={preview} className={live && camera ? "max-h-48 w-full max-w-xs rounded-lg bg-black" : "hidden"} muted autoPlay playsInline />

      {live && (
        <div className="space-y-1">
          <div className="relative h-3 max-w-md rounded-full bg-edge overflow-hidden" aria-hidden="true">
            <div className="h-full bg-teal-light" style={{width: `${meter}%`}} />
          </div>
          <p>
            {phase === "listen"
              ? `Đang nghe trong ${SECONDS} giây. Hãy đọc to như khi trả lời: “Xin chào, tôi đã sẵn sàng cho buổi phỏng vấn hôm nay.”`
              : "Thanh trên phải chuyển động khi bạn nói."}
          </p>
        </div>
      )}

      {phase === "result" && verdict && (
        <div className="space-y-2">
          <p role="status" className={verdict.good ? "text-teal-light" : "text-danger-light"}>{verdict.text}</p>
          <audio src={playback} controls className="h-8" />
        </div>
      )}
      {error && <p role="alert" className="text-danger-light">{error}</p>}

      <div className="flex flex-wrap items-center gap-3" aria-live="polite">
        {phase === "idle" && (
          <button type="button" className="btn-primary" onClick={open}>
            {!camera ? "Thử micro" : required ? "Đồng ý và thử camera, micro" : "Thử camera, micro"}
          </button>
        )}
        {phase === "request" && "Đang xin quyền truy cập…"}
        {phase === "ready" && <button type="button" className="btn-primary" onClick={listen}>Nói thử {SECONDS} giây</button>}
        {phase === "result" && verdict?.good && <button type="button" className="btn-primary" onClick={done}>Vào phỏng vấn</button>}
        {phase === "result" && <button type="button" className={verdict?.good ? "link" : "btn-primary"} onClick={listen}>Nói thử lại</button>}
        {phase === "result" && !verdict?.good && <button type="button" className="link" onClick={done}>Vẫn vào phỏng vấn</button>}
        {phase !== "result" && !required && (
          <button type="button" className="link" onClick={done}>{camera ? "Quay lại phỏng vấn" : "Bỏ qua"}</button>
        )}
      </div>
    </section>
  );
}
