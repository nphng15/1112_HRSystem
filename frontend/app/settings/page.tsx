"use client";
import { useEffect, useState } from "react";
import {
  getLLMConfig,
  setLLMConfig,
  listLLMModels,
  getHealth,
} from "@/lib/api";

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
    label: "Ollama (Local)",
    hint: "Small Language Model chạy cục bộ — One-Model Trick tiết kiệm tài nguyên",
    needKey: false,
    needUrl: true,
    ph: { url: "http://localhost:11434", model: "qwen2.5:3b" },
  },
  lmstudio: {
    label: "LM Studio",
    hint: "OpenAI-compatible local server tải model tự chọn",
    needKey: false,
    needUrl: true,
    ph: { url: "http://localhost:1234/v1", model: "local-model" },
  },
  openai: {
    label: "OpenAI",
    hint: "Điện toán đám mây GPT-4o / GPT-4o-mini độ chính xác cao",
    needKey: true,
    needUrl: false,
    ph: { key: "sk-...", model: "gpt-4o-mini" },
  },
  vllm: {
    label: "vLLM / OpenRouter",
    hint: "Hạ tầng phục vụ model suy luận cao tốc hoặc trung tâm OpenRouter",
    needKey: true,
    needUrl: true,
    ph: { url: "http://localhost:8001/v1", key: "Bearer key", model: "model-id" },
  },
  gemini: {
    label: "Google Gemini",
    hint: "Google AI Generative Language API (Gemini 1.5 Flash / Pro)",
    needKey: true,
    needUrl: false,
    ph: { key: "AIza...", model: "gemini-1.5-flash" },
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
  const [health, setHealth] = useState<any>(null);

  async function load() {
    try {
      const c = await getLLMConfig();
      setCfg(c);
      setProvider(c.provider);
      setModel(c.model || "");
      setBaseUrl(c.base_url || "");
      const m = await listLLMModels().catch(() => ({ models: [] }));
      setModels(m.models || []);
      setHealth(await getHealth().catch(() => null));
    } catch (e: any) {
      setMsg(e.message);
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
      setMsg(`Đã áp dụng cấu hình thành công — Backend: ${updated.backend}`);
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="p-8 w-full space-y-7">
      {/* Header */}
      <header className="pb-2 border-b border-edge">
        <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
          System Engine & Model Settings
        </h1>
        <p className="text-xs text-slate-400 mt-0.5">
          Tùy chỉnh nhà cung cấp LLM, cấu hình tham số suy luận và chuyển đổi dự phòng (Rule Fallback)
        </p>
      </header>

      {/* Health Overview Cards */}
      {health && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
          <div className="rounded-lg border border-edge bg-panel p-3.5">
            <span className="text-[11px] text-slate-500 font-medium block">API Gateway</span>
            <div className="flex items-center gap-1.5 mt-1">
              <span
                className={`h-2 w-2 rounded-full ${
                  health.ok ? "bg-teal-light" : "bg-danger"
                }`}
              />
              <span className="text-xs font-mono text-white font-semibold uppercase">
                {health.ok ? "ONLINE" : "OFFLINE"}
              </span>
            </div>
          </div>

          <div className="rounded-lg border border-edge bg-panel p-3.5">
            <span className="text-[11px] text-slate-500 font-medium block">Embedder Backend</span>
            <span className="text-xs font-mono text-white font-semibold block mt-1 truncate" title={health.embedder}>
              {health.embedder}
            </span>
          </div>

          <div className="rounded-lg border border-edge bg-panel p-3.5">
            <span className="text-[11px] text-slate-500 font-medium block">LLM Engine</span>
            <span className="text-xs font-mono text-accent-light font-semibold block mt-1 truncate" title={health.llm}>
              {health.llm}
            </span>
          </div>

          <div className="rounded-lg border border-edge bg-panel p-3.5">
            <span className="text-[11px] text-slate-500 font-medium block">Whisper STT</span>
            <span className="text-xs font-mono text-slate-200 font-semibold block mt-1 truncate" title={health.stt}>
              {health.stt}
            </span>
          </div>
        </div>
      )}

      {/* Cấu hình LLM Provider */}
      <section className="rounded-lg border border-edge bg-panel p-6 space-y-5 shadow-sm">
        <div className="flex items-center justify-between pb-3 border-b border-edge">
          <div>
            <h2 className="text-sm font-semibold text-white">Lựa chọn LLM Inference Provider</h2>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Cung cấp năng lực suy luận cho Interviewer Agent và Evaluator Agent
            </p>
          </div>
          {cfg && (
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-slate-400 font-mono">Đang kích hoạt:</span>
              <span
                className={`badge font-mono text-[10px] border ${
                  cfg.available
                    ? "bg-teal-muted text-teal-light border-teal/30"
                    : "bg-danger-muted text-danger-light border-danger/30"
                }`}
              >
                {cfg.backend} {cfg.available ? "" : "(Rule fallback)"}
              </span>
            </div>
          )}
        </div>

        {/* Danh sách các Provider Button Tabs */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
          {Object.entries(PROVIDERS).map(([k, v]) => {
            const isSelected = provider === k;
            return (
              <button
                key={k}
                type="button"
                onClick={() => setProvider(k)}
                className={`rounded-md border p-3 text-left transition-all duration-150 ${
                  isSelected
                    ? "border-accent bg-accent/15 text-white shadow-sm"
                    : "border-edge bg-ink/70 text-slate-300 hover:border-edgeStrong"
                }`}
              >
                <div className={`text-xs font-semibold ${isSelected ? "text-accent-light" : "text-slate-200"}`}>
                  {v.label}
                </div>
              </button>
            );
          })}
        </div>

        <div className="rounded-md bg-ink/40 border border-edge/60 p-3 text-xs text-slate-300">
          <span className="text-slate-500 font-medium mr-1.5">Mô tả:</span>
          {pv.hint}
        </div>

        {/* Input Form */}
        <form onSubmit={apply} className="space-y-4">
          {pv.needUrl && (
            <div className="space-y-1">
              <label className="text-xs text-slate-300 font-medium">Base URL</label>
              <input
                className="inp text-xs font-mono"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder={pv.ph.url}
              />
            </div>
          )}

          {pv.needKey && (
            <div className="space-y-1">
              <label className="text-xs text-slate-300 font-medium">API Key</label>
              <input
                className="inp text-xs font-mono"
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={pv.ph.key}
              />
            </div>
          )}

          <div className="space-y-1">
            <label className="text-xs text-slate-300 font-medium">Model ID / Name</label>
            <div className="flex gap-2">
              <input
                className="inp flex-1 text-xs font-mono"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={pv.ph.model}
              />
              {models.length > 0 && (
                <select
                  className="inp w-64 text-xs font-mono"
                  onChange={(e) => e.target.value && setModel(e.target.value)}
                  defaultValue=""
                >
                  <option value="">— Danh sách model phát hiện ({models.length}) —</option>
                  {models.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              )}
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              type="submit"
              disabled={busy}
              className="btn-primary text-xs"
            >
              {busy ? "Đang áp dụng cấu hình…" : "Áp dụng cấu hình ngay"}
            </button>

            {msg && (
              <span className="text-xs font-mono text-teal-light">
                {msg}
              </span>
            )}
          </div>
        </form>
      </section>

      {/* Thông tin giải thích cơ chế chuyển đổi dự phòng */}
      <div className="rounded-lg border border-edge bg-ink/40 p-4 text-xs text-slate-400 leading-relaxed">
        <b className="text-slate-200">Cơ chế an toàn (Deterministic Rule Fallback):</b> Nếu LLM Provider được cấu hình gặp sự cố kết nối, mạng chập chờn hoặc hết hạn mức API, hệ thống sẽ tự động hạ cấp an toàn sang bộ quy tắc <code className="text-accent-light">Rule Engine</code> để đảm bảo toàn bộ quy trình sàng lọc và phỏng vấn không bao giờ bị đứt gãy.
      </div>
    </div>
  );
}
