"use client";
import { useEffect, useState } from "react";
import {
  getLLMConfig,
  setLLMConfig,
  listLLMModels,
  getRankerConfig,
  setRankerConfig,
  clearDatabase,
  getHealth,
} from "@/lib/api";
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
    label: "Ollama (Local)",
    hint: "Small Language Model chạy cục bộ — hỗ trợ hotswap nhanh (gemma3:4b, qwen2.5:3b...)",
    needKey: false,
    needUrl: true,
    ph: { url: "http://localhost:11434", model: "gemma3:4b" },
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
    hint: "Google AI Generative Language API (Gemini 3.5 Flash-Lite / 3.1 Flash-Lite)",
    needKey: true,
    needUrl: false,
    ph: { key: "Tự dùng GEMINI_API_KEY nếu để trống", model: "gemini-3.5-flash-lite" },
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
        "Bạn có chắc chắn muốn XÓA SẠCH toàn bộ dữ liệu (Jobs, CV, Screening, Interviews, Fusion)? Hành động này không thể hoàn tác."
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
      setDbMsg(`Đã dọn sạch database (${total} bản ghi đã xóa).`);
    } catch (e: any) {
      setDbMsg(e.message || "Lỗi khi xóa database");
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
      setHealth(await getHealth().catch(() => null));
    } catch (e: any) {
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
      setHealth(await getHealth().catch(() => null));
      setRankerMsg(
        `Đã chuyển sang ${updated.ranker}${updated.available ? " (Sẵn sàng)" : " (Cảnh báo: chưa tìm thấy model tại đường dẫn)"}`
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
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3.5">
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
            <span className="text-[11px] text-slate-500 font-medium block">Matching Ranker</span>
            <span className="text-xs font-mono text-teal-light font-semibold block mt-1 truncate" title={health.ranker || ranker}>
              {health.ranker || ranker}
            </span>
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

      {/* Cấu hình Matching / Screening Ranker (Hotswap) */}
      <section className="rounded-lg border border-edge bg-panel p-6 space-y-5 shadow-sm">
        <div className="flex items-center justify-between pb-3 border-b border-edge">
          <div>
            <h2 className="text-sm font-semibold text-white">CV Matching / Screening Ranker (Hotswap)</h2>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Chuyển đổi nóng bộ xếp hạng CV (Module 1) không cần khởi động lại server
            </p>
          </div>
          {rankerCfg && (
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-slate-400 font-mono">Đang kích hoạt:</span>
              <span
                className={`badge font-mono text-[10px] border ${
                  rankerCfg.available
                    ? "bg-teal-muted text-teal-light border-teal/30"
                    : "bg-danger-muted text-danger-light border-danger/30"
                }`}
              >
                {rankerCfg.ranker} {rankerCfg.available ? "" : "(Thiếu model)"}
              </span>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          {(rankerCfg?.rankers || [
            { id: "greedy", label: "Greedy + SBERT", hint: "Greedy One-to-One Skill Matching + SBERT", available: true, model_version: "greedy-v1" },
            { id: "neural", label: "Neural Ranker (Cross-Encoder)", hint: "MiniLM Top-30 + Cross-Encoder ce_doan_seed13", available: false, model_version: "neural-minilm-ce-seed13" },
            { id: "fsegnn-pjf", label: "FSE-GNN-PJF", hint: "MiniLM Top-30 + FSE-GNN-PJF checkpoint", available: false, model_version: "fsegnn-pjf" },
            { id: "confit-v2", label: "ConFit v2", hint: "Bi-encoder tinh chỉnh + HyRE", available: false, model_version: "confit-v2" },
          ]).map((rk) => {
            const isSelected = ranker === rk.id;
            return (
              <button
                key={rk.id}
                type="button"
                onClick={() => setRanker(rk.id)}
                className={`rounded-md border p-3 text-left transition-all duration-150 ${
                  isSelected
                    ? "border-accent bg-accent/15 text-white shadow-sm"
                    : "border-edge bg-ink/70 text-slate-300 hover:border-edgeStrong"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${isSelected ? "text-accent-light" : "text-slate-200"}`}>
                    {rk.label}
                  </span>
                  <span
                    className={`h-2 w-2 rounded-full shrink-0 ${
                      rk.available ? "bg-teal-light" : "bg-slate-600"
                    }`}
                    title={rk.available ? "Sẵn sàng" : "Chưa có file model"}
                  />
                </div>
                <div className="text-[10px] font-mono text-slate-400 mt-1 truncate">
                  {rk.model_version} · {rk.available ? "Sẵn sàng" : "Chưa có model"}
                </div>
              </button>
            );
          })}
        </div>

        {rankerCfg && (
          <div className="rounded-md bg-ink/40 border border-edge/60 p-3 text-xs text-slate-300">
            <span className="text-slate-500 font-medium mr-1.5">Mô tả:</span>
            {rankerCfg.rankers.find((r) => r.id === ranker)?.hint}
          </div>
        )}

        <form onSubmit={applyRanker} className="space-y-4">
          {ranker === "neural" && (
            <div className="space-y-1">
              <label className="text-xs text-slate-300 font-medium">
                Đường dẫn thư mục Cross-Encoder (<code className="text-accent-light">NEURAL_CE_PATH</code>)
              </label>
              <input
                className="inp text-xs font-mono"
                value={neuralPath}
                onChange={(e) => setNeuralPath(e.target.value)}
                placeholder="D:\hc\KhoaLuan\HRSystem\backend\app\models\ce_doan_seed13"
              />
            </div>
          )}

          {ranker === "fsegnn-pjf" && (
            <div className="space-y-1">
              <label className="text-xs text-slate-300 font-medium">
                Đường dẫn checkpoint (<code className="text-accent-light">FSEGNN_PJF_MODEL_PATH</code>)
              </label>
              <input
                className="inp text-xs font-mono"
                value={fsegnnPath}
                onChange={(e) => setFsegnnPath(e.target.value)}
                placeholder="fsegnn_pjf/fsegnn_pjf.pt"
              />
            </div>
          )}

          <div className="flex items-center justify-between pt-1">
            <button
              type="submit"
              disabled={rankerBusy}
              className="btn-primary text-xs"
            >
              {rankerBusy ? "Đang chuyển Ranker…" : "Áp dụng Ranker ngay"}
            </button>

            {rankerMsg && (
              <span className={`text-xs font-mono ${rankerErr ? "text-danger-light" : "text-teal-light"}`}>
                {rankerMsg}
              </span>
            )}
          </div>
        </form>
      </section>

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

      {/* Quản trị Database (Clear DB) */}
      <section className="rounded-lg border border-danger/30 bg-panel p-6 space-y-4 shadow-sm">
        <div className="flex items-center justify-between pb-3 border-b border-edge">
          <div>
            <h2 className="text-sm font-semibold text-danger-light">Quản trị Database (Danger Zone)</h2>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Xóa toàn bộ Jobs, CV, kết quả Screening, Phỏng vấn và Fusion để bắt đầu phiên thử nghiệm mới
            </p>
          </div>
          <button
            type="button"
            onClick={handleClearDb}
            disabled={clearingDb}
            className="rounded-md border border-danger/50 bg-danger/15 hover:bg-danger/25 text-danger-light px-4 py-2 text-xs font-semibold transition-colors disabled:opacity-50"
          >
            {clearingDb ? "Đang dọn database…" : "Clear Database"}
          </button>
        </div>

        {dbMsg && (
          <div className={`text-xs font-mono ${dbErr ? "text-danger-light" : "text-teal-light"}`}>
            {dbMsg}
          </div>
        )}
      </section>

      {/* Thông tin giải thích cơ chế chuyển đổi dự phòng */}
      <div className="rounded-lg border border-edge bg-ink/40 p-4 text-xs text-slate-400 leading-relaxed">
        <b className="text-slate-200">Cơ chế an toàn (Deterministic Rule Fallback):</b> Nếu LLM Provider được cấu hình gặp sự cố kết nối, mạng chập chờn hoặc hết hạn mức API, hệ thống sẽ tự động hạ cấp an toàn sang bộ quy tắc <code className="text-accent-light">Rule Engine</code> để đảm bảo toàn bộ quy trình sàng lọc và phỏng vấn không bao giờ bị đứt gãy.
      </div>
    </div>
  );
}
