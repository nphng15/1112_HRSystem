"use client";
import { useEffect, useState } from "react";
import {
  getLLMConfig,
  setLLMConfig,
  listLLMModels,
  getRankerConfig,
  setRankerConfig,
  clearDatabase,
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
    hint: "Model nhỏ chạy ngay trên máy chủ, ví dụ gemma3:4b hoặc qwen2.5:3b.",
    needKey: false,
    needUrl: true,
    ph: { url: "http://localhost:11434", model: "gemma3:4b" },
  },
  lmstudio: {
    label: "LM Studio",
    hint: "Máy chủ LM Studio trên máy, dùng model bạn đã tải.",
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
    hint: "Hỏi và chấm theo luật có sẵn. Chạy được ngay nhưng kém chính xác hơn LLM.",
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
  const [ranker, setRanker] = useState("greedy");
  const [neuralPath, setNeuralPath] = useState("");
  const [fsegnnPath, setFsegnnPath] = useState("");
  const [rankerBusy, setRankerBusy] = useState(false);
  const [rankerMsg, setRankerMsg] = useState("");
  const [rankerErr, setRankerErr] = useState(false);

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
        updated.available ? "Đã đổi model xếp hạng." : "Đã đổi, nhưng không tìm thấy file model ở đường dẫn này."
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
      setMsgErr(!updated.available && provider !== "rule");
      setMsg(provider === "rule" ? "Đã lưu. Hệ thống hỏi và chấm theo luật có sẵn." : updated.available ? `Đã lưu. Đang dùng ${updated.backend}.` : "Đã lưu nhưng chưa kết nối được LLM. Kiểm tra địa chỉ, API key và tên model.");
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
      <PageHeader title="Cấu hình model" note="Thay đổi có hiệu lực ngay cho mọi người dùng, không cần khởi động lại." />

      <section className="card space-y-5 p-6">
        <div>
          <h2 className="text-base font-semibold text-strong">Model xếp hạng CV</h2>
          {activeRanker && <p className="mt-1 text-slate-400">Đang dùng {activeRanker.label}{activeRanker.available ? "" : ", nhưng máy chủ chưa có file model"}.</p>}
        </div>
        <form onSubmit={applyRanker} className="space-y-4">
          <fieldset className="grid gap-3 sm:grid-cols-2">
            <legend className="sr-only">Model xếp hạng CV</legend>
            {(rankerCfg?.rankers || []).map((rk) => (
              <Choice key={rk.id} name="ranker" checked={ranker === rk.id} onChange={() => setRanker(rk.id)}
                label={rk.label} note={rk.available ? "Sẵn sàng" : "Chưa có file model"} />
            ))}
          </fieldset>
          {chosen?.hint && <p className="text-slate-400">{chosen.hint}</p>}
          {ranker === "neural" && (
            <Field label="Thư mục Cross-Encoder" hint="Biến môi trường NEURAL_CE_PATH">
              <input className="inp" value={neuralPath} onChange={(e) => setNeuralPath(e.target.value)} placeholder="backend/app/models/ce_doan_seed13" />
            </Field>
          )}
          {ranker === "fsegnn-pjf" && (
            <Field label="File checkpoint" hint="Biến môi trường FSEGNN_PJF_MODEL_PATH">
              <input className="inp" value={fsegnnPath} onChange={(e) => setFsegnnPath(e.target.value)} placeholder="fsegnn_pjf/fsegnn_pjf.pt" />
            </Field>
          )}
          {rankerMsg && <Notice error={rankerErr}>{rankerMsg}</Notice>}
          <button type="submit" disabled={rankerBusy} className="btn-primary">{rankerBusy ? "Đang đổi…" : "Dùng model này"}</button>
        </form>
      </section>

      <section className="card space-y-5 p-6">
        <div>
          <h2 className="text-base font-semibold text-strong">Mô hình ngôn ngữ (LLM)</h2>
          <p className="mt-1 text-slate-400">
            Dùng để đặt câu hỏi và chấm nội dung câu trả lời. {cfg && (cfg.available
              ? `Đang dùng ${cfg.backend}.`
              : cfg.provider === "rule" ? "Đang hỏi và chấm theo luật có sẵn, không dùng LLM."
              : "Hiện chưa kết nối được LLM nên hệ thống hỏi và chấm theo luật có sẵn, kém chính xác hơn.")}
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
          {provider !== "rule" && <Field label="Tên model" hint={models.length > 0 ? `Tìm thấy ${models.length} model, bấm vào ô để chọn` : undefined}>
            <input className="inp" list="llm-models" value={model} onChange={(e) => setModel(e.target.value)} placeholder={pv.ph.model} />
          </Field>}
          <datalist id="llm-models">{models.map((m) => <option key={m} value={m} />)}</datalist>
          {msg && <Notice error={msgErr}>{msg}</Notice>}
          <button type="submit" disabled={busy} className="btn-primary">{busy ? "Đang lưu…" : "Lưu cấu hình LLM"}</button>
        </form>
      </section>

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
