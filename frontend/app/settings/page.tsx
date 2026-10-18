"use client";
import { useEffect, useState } from "react";
import { getLLMConfig, setLLMConfig, listLLMModels, getHealth } from "@/lib/api";

const PROVIDERS: Record<string, { label: string; hint: string; needKey: boolean; needUrl: boolean; ph: { url?: string; key?: string; model?: string } }> = {
  ollama:    { label: "Ollama (local)",        hint: "SLM local — One-Model Trick",        needKey: false, needUrl: true,  ph: { url: "http://localhost:11434", model: "qwen2.5:3b"} },
  lmstudio:  { label: "LM Studio",             hint: "OpenAI-compatible local server",     needKey: false, needUrl: true,  ph: { url: "http://localhost:1234/v1", model: "local-model"} },
  openai:    { label: "OpenAI",                hint: "GPT-4o / GPT-4o-mini API",           needKey: true,  needUrl: false, ph: { key: "sk-...", model: "gpt-4o-mini"} },
  vllm:      { label: "vLLM / OpenRouter",     hint: "OpenAI-compatible endpoint",         needKey: true,  needUrl: true,  ph: { url: "http://localhost:8001/v1", key: "key", model: "model-id"} },
  gemini:    { label: "Google Gemini",         hint: "Generative Language API (free tier)", needKey: true,  needUrl: false, ph: { key: "AIza...", model: "gemini-1.5-flash"} },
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
      setCfg(c); setProvider(c.provider); setModel(c.model); setBaseUrl(c.base_url);
      const m = await listLLMModels().catch(() => ({ models: [] }));
      setModels(m.models);
      setHealth(await getHealth().catch(() => null));
    } catch (e: any) { setMsg(e.message); }
  }
  useEffect(() => { load(); }, []);

  const pv = PROVIDERS[provider] || PROVIDERS.ollama;

  async function apply() {
    setBusy(true); setMsg("");
    try {
      await setLLMConfig({
        provider, model: model || undefined,
        base_url: baseUrl || undefined, api_key: apiKey || undefined,
      });
      await load();
      setMsg("Đã áp dụng — backend="+ (await getLLMConfig()).backend);
    } catch (e: any) { setMsg(e.message); }
    setBusy(false);
  }

  return (
    <div className="p-6 space-y-6 max-w-3xl"><header><h1 className="text-2xl font-bold text-white"> Settings</h1><p className="text-sm text-slate-400">LLM provider, model, và trạng thái hệ thống</p></header>{/* health */}
      {health && (
        <div className="grid grid-cols-4 gap-3">{[
            { l: "API", v: health.ok ? "online": "offline"},
            { l: "Embedder", v: health.embedder },
            { l: "LLM backend", v: health.llm },
            { l: "STT", v: health.stt },
          ].map((s) => (
            <div key={s.l} className="rounded-lg border border-edge bg-panel p-3"><div className="text-[11px] text-slate-400">{s.l}</div><div className="text-sm font-mono text-white mt-0.5 truncate">{s.v}</div></div>))}
        </div>)}

      {/* provider picker */}
      <section className="rounded-lg border border-edge bg-panel p-5 space-y-4"><div className="font-semibold text-white">LLM Provider</div><div className="grid grid-cols-5 gap-2">{Object.entries(PROVIDERS).map(([k, v]) => (
            <button key={k} onClick={() => setProvider(k)}
              className={`rounded-md border px-2 py-2 text-xs transition-colors ${
                provider === k ? "border-accent bg-accent/10 text-accent": "border-edge bg-ink text-slate-300 hover:border-accent/50"}`}>{v.label}
            </button>))}
        </div><div className="text-xs text-slate-500">{pv.hint}</div>{pv.needUrl && (
          <label className="block text-xs text-slate-400">Base URL
            <input className="inp mt-1 font-mono"value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)} placeholder={pv.ph.url} /></label>)}

        {pv.needKey && (
          <label className="block text-xs text-slate-400">API Key
            <input className="inp mt-1 font-mono"type="password"value={apiKey}
              onChange={(e) => setApiKey(e.target.value)} placeholder={pv.ph.key} /></label>)}

        <label className="block text-xs text-slate-400">Model
          <div className="flex gap-2 mt-1"><input className="inp flex-1 font-mono"value={model}
              onChange={(e) => setModel(e.target.value)} placeholder={pv.ph.model} />{models.length > 0 && (
              <select className="inp w-56 font-mono text-xs"onChange={(e) => e.target.value && setModel(e.target.value)} defaultValue=""><option value="">— list ({models.length}) —</option>{models.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>)}
          </div></label><div className="flex items-center gap-3"><button onClick={apply} disabled={busy} className="btn-primary text-xs disabled:opacity-50">{busy ? "Applying…": "Apply"}
          </button>{cfg && (
            <div className="text-[11px] text-slate-500">hiện tại: <span className="font-mono text-slate-300">{cfg.provider}</span>{ ""}<span className={cfg.available ? "text-emerald-400": "text-danger"}>{cfg.backend} {cfg.available ? "": "(rule fallback)"}</span></div>)}
        </div>{msg && <div className="text-xs text-cyan">{msg}</div>}
      </section><p className="text-[11px] text-slate-500">Provider áp cho các agent mới (interview tiếp theo). Provider không khả dụng  backend
        tự fallback <code>rule</code> (deterministic) để pipeline không gãy — xem badge LLM ở sidebar.
      </p></div>);
}
