"use client";
import { useEffect, useState } from "react";
import {
  getLLMConfig,
  setLLMConfig,
  listLLMModels,
  getRankerConfig,
  setRankerConfig,
  clearDatabase,
  getVideoPolicy,
  setVideoPolicy,
  type VideoPolicy,
} from "@/lib/api";
import { Field, Notice, PageHeader } from "@/components/ui";
import type { RankerConfig } from "@/lib/types";

const PROVIDERS: Record<
  string,
  {
    label: string;
    hint: string;
    needKey: boolean;
    needUrl: boolean;
    ph: { url?: string; key?: string; model?: string };
  }
> = {
  ollama: {
    label: "Ollama (trên máy)",
    hint: "Chạy mô hình trên máy chủ, ví dụ qwen3:4b-instruct-2507-q4_K_M hoặc gemma3:4b.",
    needKey: false,
    needUrl: true,
    ph: { url: "http://localhost:11434", model: "qwen3:4b-instruct-2507-q4_K_M" },
  },
  lmstudio: {
    label: "LM Studio",
    hint: "Sử dụng mô hình đã tải trong LM Studio.",
    needKey: false,
    needUrl: true,
    ph: { url: "http://localhost:1234/v1", model: "local-model" },
  },
  openai: {
    label: "OpenAI",
    hint: "Gọi API của OpenAI. Nội dung CV và câu trả lời được gửi ra ngoài.",
    needKey: true,
    needUrl: false,
    ph: { key: "sk-...", model: "gpt-4o-mini" },
  },
  vllm: {
    label: "vLLM / OpenRouter",
    hint: "Máy chủ vLLM riêng hoặc OpenRouter. Với OpenRouter, nội dung được gửi ra ngoài.",
    needKey: true,
    needUrl: true,
    ph: { url: "http://localhost:8001/v1", key: "Bearer key", model: "model-id" },
  },
  gemini: {
    label: "Google Gemini",
    hint: "Gọi API của Google. Nội dung CV và câu trả lời được gửi ra ngoài.",
    needKey: true,
    needUrl: false,
    ph: { key: "Tự dùng GEMINI_API_KEY nếu để trống", model: "gemini-3.5-flash-lite" },
  },
  rule: {
    label: "Không dùng LLM",
    hint: "Chỉ có câu hỏi mẫu. Không chấm được câu trả lời phỏng vấn.",
    needKey: false,
    needUrl: false,
    ph: {},
  },
};

export default function SettingsPage() {
  const [cfg, setCfg] = useState<any>(null);
  const [models, setModels] = useState<string[]>([]);
  const [provider, setProvider] = useState("ollama");
  const [model, setModel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [msgErr, setMsgErr] = useState(false);

  // Matching / Screening Ranker Hotswap state
  const [rankerCfg, setRankerCfg] = useState<RankerConfig | null>(null);
  const [ranker, setRanker] = useState("confit-v2");
  const [neuralPath, setNeuralPath] = useState("");
  const [fsegnnPath, setFsegnnPath] = useState("");
  const [rankerBusy, setRankerBusy] = useState(false);
  const [rankerMsg, setRankerMsg] = useState("");
  const [rankerErr, setRankerErr] = useState(false);

  // Thời hạn lưu video phỏng vấn
  const [video, setVideo] = useState<VideoPolicy | null>(null);
  const [videoDays, setVideoDays] = useState(7);
  const [videoBusy, setVideoBusy] = useState(false);
  const [videoMsg, setVideoMsg] = useState("");
  const [videoErr, setVideoErr] = useState(false);

  async function applyVideo(e: React.FormEvent) {
    e.preventDefault();
    setVideoBusy(true);
    setVideoMsg("");
    setVideoErr(false);
    try {
      const saved = await setVideoPolicy(videoDays);
      setVideo(saved);
      setVideoMsg(`Đã lưu. Phiên phỏng vấn mới giữ video ${saved.days} ngày.`);
    } catch (e: any) {
      setVideoMsg(e.message);
      setVideoErr(true);
    } finally {
      setVideoBusy(false);
    }
  }

  // Database clear state
  const [clearingDb, setClearingDb] = useState(false);
  const [dbMsg, setDbMsg] = useState("");
  const [dbErr, setDbErr] = useState(false);

  async function handleClearDb() {
    if (
      !window.confirm(
        "Xóa mọi vị trí, CV, kết quả xếp hạng và phiên phỏng vấn? Không khôi phục được."
      )
    ) {
      return;
    }
    setClearingDb(true);
    setDbMsg("");
    setDbErr(false);
    try {
      const r = await clearDatabase();
      const total = Object.values(r.deleted || {}).reduce((a, b) => a + b, 0);
      setDbMsg(`Đã xóa ${total} bản ghi.`);
    } catch (e: any) {
      setDbMsg(e.message || "Không xóa được dữ liệu.");
      setDbErr(true);
    } finally {
      setClearingDb(false);
    }
  }

  async function load() {
    try {
      const c = await getLLMConfig();
      setCfg(c);
      setProvider(c.provider);
      setModel(c.model || "");
      setBaseUrl(c.base_url || "");
      const m = await listLLMModels().catch(() => ({ models: [] }));
      setModels(m.models || []);
      const rc = await getRankerConfig().catch(() => null);
      if (rc) {
        setRankerCfg(rc);
        setRanker(rc.ranker);
        setNeuralPath(rc.neural_ce_path || "");
        setFsegnnPath(rc.fsegnn_model_path || "");
      }
    } catch (e: any) {
      setMsgErr(true);
      setMsg(e.message);
    }
  }

  async function applyRanker(e: React.FormEvent) {
    e.preventDefault();
    setRankerBusy(true);
    setRankerMsg("");
    setRankerErr(false);
    try {
      const updated = await setRankerConfig({
        ranker,
        neural_ce_path: ranker === "neural" ? neuralPath : undefined,
        fsegnn_model_path: ranker === "fsegnn-pjf" ? fsegnnPath : undefined,
      });
      setRankerCfg(updated);
      setRankerMsg(
        updated.available ? "Đã đổi mô hình xếp hạng." : "Đã đổi, nhưng không tìm thấy tệp mô hình ở đường dẫn này."
      );
      setRankerErr(!updated.available);
    } catch (e: any) {
      setRankerMsg(e.message);
      setRankerErr(true);
    } finally {
      setRankerBusy(false);
    }
  }

  useEffect(() => {
    load();
    getVideoPolicy().then((p) => { setVideo(p); setVideoDays(p.days); }).catch(() => {});
  }, []);

  const pv = PROVIDERS[provider] || PROVIDERS.ollama;

  async function apply(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    try {
      await setLLMConfig({
        provider,
        model: model || undefined,
        base_url: baseUrl || undefined,
        api_key: apiKey || undefined,
      });
      await load();
      const updated = await getLLMConfig();
      setMsgErr(!updated.available);
      setMsg(provider === "rule" ? "Đã lưu. Không có LLM nên hệ thống không chấm được câu trả lời phỏng vấn." : updated.available ? `Đã lưu. Đang dùng ${updated.backend}.` : "Đã lưu nhưng chưa kết nối được LLM. Kiểm tra địa chỉ, API key và tên mô hình.");
    } catch (e: any) {
      setMsgErr(true);
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  const activeRanker = rankerCfg?.rankers.find((r) => r.id === rankerCfg.ranker);
  const chosen = rankerCfg?.rankers.find((r) => r.id === ranker);

  return (
    <div className="page max-w-4xl">
      <PageHeader title="Cấu hình mô hình" note="Cấu hình áp dụng cho toàn hệ thống sau khi lưu." />

      <section className="card space-y-5 p-6">
        <div>
          <h2 className="text-base font-semibold text-strong">Mô hình xếp hạng CV</h2>
          {activeRanker && <p className="mt-1 text-slate-400">Đang dùng {activeRanker.label}{activeRanker.available ? "" : ", nhưng máy chủ chưa có tệp mô hình"}.</p>}
        </div>
        <form onSubmit={applyRanker} className="space-y-4">
          <fieldset className="grid gap-3 sm:grid-cols-2">
            <legend className="sr-only">Mô hình xếp hạng CV</legend>
            {(rankerCfg?.rankers || []).map((rk) => (
              <Choice key={rk.id} name="ranker" checked={ranker === rk.id} onChange={() => setRanker(rk.id)}
                label={rk.label} note={rk.available ? "Sẵn sàng" : "Chưa có tệp mô hình"} />
            ))}
          </fieldset>
          {chosen?.hint && <p className="text-slate-400">{chosen.hint}</p>}
          {ranker === "neural" && (
            <Field label="Thư mục Cross-Encoder" hint="Biến môi trường NEURAL_CE_PATH">
              <input className="inp" value={neuralPath} onChange={(e) => setNeuralPath(e.target.value)} placeholder="backend/app/models/ce_doan_seed13" />
            </Field>
          )}
          {ranker === "fsegnn-pjf" && (
            <Field label="Tệp checkpoint" hint="Biến môi trường FSEGNN_PJF_MODEL_PATH">
              <input className="inp" value={fsegnnPath} onChange={(e) => setFsegnnPath(e.target.value)} placeholder="fsegnn_pjf/fsegnn_pjf.pt" />
            </Field>
          )}
          {rankerMsg && <Notice error={rankerErr}>{rankerMsg}</Notice>}
          <button type="submit" disabled={rankerBusy} className="btn-primary">{rankerBusy ? "Đang đổi…" : "Áp dụng mô hình"}</button>
        </form>
      </section>

      <section className="card space-y-5 p-6">
        <div>
          <h2 className="text-base font-semibold text-strong">Mô hình ngôn ngữ (LLM)</h2>
          <p className="mt-1 text-slate-400">
            Dùng để đặt câu hỏi và chấm nội dung câu trả lời. {cfg && (cfg.available
              ? `Đang dùng ${cfg.backend}.`
              : cfg.provider === "rule" ? "Không dùng LLM nên không chấm được câu trả lời phỏng vấn."
              : "Không thể kết nối với LLM. Ứng viên chưa gửi được câu trả lời cho tới khi kết nối lại.")}
          </p>
        </div>
        <form onSubmit={apply} className="space-y-4">
          <fieldset className="grid gap-3 sm:grid-cols-3">
            <legend className="sr-only">Nhà cung cấp LLM</legend>
            {Object.entries(PROVIDERS).map(([k, v]) => (
              <Choice key={k} name="provider" checked={provider === k} onChange={() => setProvider(k)} label={v.label} />
            ))}
          </fieldset>
          <p className="text-slate-400">{pv.hint}</p>
          {pv.needUrl && (
            <Field label="Địa chỉ máy chủ">
              <input className="inp" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder={pv.ph.url} />
            </Field>
          )}
          {pv.needKey && (
            <Field label="API key">
              <input className="inp" type="password" autoComplete="off" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={pv.ph.key} />
            </Field>
          )}
          {provider !== "rule" && <Field label="Tên mô hình" hint={models.length > 0 ? `${models.length} mô hình khả dụng` : undefined}>
            <input className="inp" list="llm-models" value={model} onChange={(e) => setModel(e.target.value)} placeholder={pv.ph.model} />
          </Field>}
          <datalist id="llm-models">{models.map((m) => <option key={m} value={m} />)}</datalist>
          {msg && <Notice error={msgErr}>{msg}</Notice>}
          <button type="submit" disabled={busy} className="btn-primary">{busy ? "Đang lưu…" : "Lưu cấu hình LLM"}</button>
        </form>
      </section>

      {video && (
        <section className="card space-y-5 p-6">
          <div>
            <h2 className="text-base font-semibold text-strong">Lưu video phỏng vấn</h2>
            <p className="mt-1 text-slate-400">Video tự xóa khi hết hạn. Thay đổi chỉ áp dụng cho phiên tạo sau khi lưu.</p>
          </div>
          <form onSubmit={applyVideo} className="space-y-4">
            <fieldset className="grid gap-3 sm:grid-cols-3">
              <legend className="sr-only">Thời hạn lưu video</legend>
              {video.options.map((d) => (
                <Choice key={d} name="video-days" checked={videoDays === d} onChange={() => setVideoDays(d)} label={`${d} ngày`} />
              ))}
            </fieldset>
            {videoMsg && <Notice error={videoErr}>{videoMsg}</Notice>}
            <button type="submit" disabled={videoBusy} className="btn-primary">{videoBusy ? "Đang lưu…" : "Lưu thời hạn"}</button>
          </form>
        </section>
      )}

      <section className="card space-y-4 p-6">
        <div>
          <h2 className="text-base font-semibold text-strong">Xóa dữ liệu</h2>
          <p className="mt-1 text-slate-400">Xóa mọi vị trí, CV, kết quả xếp hạng và phiên phỏng vấn. Không khôi phục được.</p>
        </div>
        {dbMsg && <Notice error={dbErr}>{dbMsg}</Notice>}
        <button type="button" onClick={handleClearDb} disabled={clearingDb} className="btn-danger">{clearingDb ? "Đang xóa…" : "Xóa toàn bộ dữ liệu"}</button>
      </section>
    </div>
  );
}

function Choice({ name, checked, onChange, label, note }: { name: string; checked: boolean; onChange: () => void; label: string; note?: string }) {
  return (
    <label className={`flex cursor-pointer items-start gap-3 rounded-md border p-3 ${checked ? "border-accent-light bg-accent-muted" : "border-edge hover:bg-panelLight"}`}>
      <input type="radio" name={name} checked={checked} onChange={onChange} className="mt-1 accent-[rgb(var(--accent))]" />
      <span><span className="block font-medium text-strong">{label}</span>{note && <span className="text-xs text-slate-400">{note}</span>}</span>
    </label>
  );
}
