import os
import json
import re
import urllib.request
import urllib.error
from typing import Optional


# ---------------------------------------------------------------------------
# OpenAI-compatible provider (OpenAI, LM Studio, vLLM, OpenRouter, Anyscale...)
# ---------------------------------------------------------------------------
class _OpenAICompat:
    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def available(self) -> bool:
        if not self.base_url.startswith(("http://", "https://")):
            return False
        # public API (https, không phải localhost) mà không có key -> chắc fail
        is_public = self.base_url.startswith("https://") and \
            "localhost" not in self.base_url and "127.0.0.1" not in self.base_url
        if is_public and not self.api_key:
            return False
        try:
            req = urllib.request.Request(
                f"{self.base_url}/models",
                headers=self._headers())
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status == 200
        except Exception:
            return False

    def list_models(self) -> list:
        try:
            req = urllib.request.Request(
                f"{self.base_url}/models", headers=self._headers())
            with urllib.request.urlopen(req, timeout=5) as r:
                data = json.loads(r.read())
            return [m.get("id") for m in data.get("data", [])]
        except Exception:
            return []

    def chat(self, system: str, user: str, temperature: float, max_tokens: int,
             json_mode: bool = False) -> str:
        try:
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            body = json.dumps(payload).encode()
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions", data=body,
                headers=self._headers())
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            return (data["choices"][0]["message"]["content"] or "").strip()
        except Exception:
            if json_mode:
                return self.chat(system, user, temperature, max_tokens, json_mode=False)
            return ""

    def _headers(self):
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h


# ---------------------------------------------------------------------------
# Gemini provider (Generative Language API — free tier)
# ---------------------------------------------------------------------------
class _Gemini:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self.base = "https://generativelanguage.googleapis.com/v1beta"

    def available(self) -> bool:
        return bool(self.api_key)

    def list_models(self) -> list:
        try:
            req = urllib.request.Request(
                f"{self.base}/models?key={self.api_key}")
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read())
            return [m["name"].split("/")[-1] for m in data.get("models", [])]
        except Exception:
            return [self.model]

    def chat(self, system: str, user: str, temperature: float, max_tokens: int,
             json_mode: bool = False) -> str:
        try:
            gen_cfg = {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            }
            if json_mode:
                gen_cfg["responseMimeType"] = "application/json"
            body = json.dumps({
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": gen_cfg,
            }).encode()
            url = f"{self.base}/models/{self.model}:generateContent?key={self.api_key}"
            req = urllib.request.Request(url, data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except Exception:
            return ""


# ---------------------------------------------------------------------------
# LLM — façade chọn provider
# ---------------------------------------------------------------------------
class LLMUnavailable(RuntimeError):
    """Bước bắt buộc phải có LLM nhưng LLM không trả lời được."""


class LLM:
    def __init__(self, model: Optional[str] = None, base_url: Optional[str] = None,
                 temperature: float = 0.4, max_tokens: int = 300,
                 provider: Optional[str] = None, api_key: Optional[str] = None):
        self.provider = (provider or os.environ.get("HR_LLM_PROVIDER", "ollama")).lower()
        self.temperature = temperature
        self.max_tokens = max_tokens

        # giữ tương thích: model/base_url/api_key có thể override env
        self.model = model or os.environ.get(
            "HR_LLM_MODEL") or os.environ.get("HR_OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M")
        self.base_url = base_url or os.environ.get(
            "HR_LLM_BASE_URL") or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.api_key = (
            api_key
            or os.environ.get("HR_LLM_API_KEY")
            or os.environ.get("HR_GEMINI_API_KEY")
            or os.environ.get("GEMINI_API_KEY", "")
        )

        self._client = None
        self._backend = None   # 'ollama' | 'openai' | 'gemini' | 'lmstudio' | 'rule'
        self._init_provider()

    # ------------------------------------------------------------- provider
    def _init_provider(self):
        p = self.provider
        if p == "ollama":
            self._backend = "ollama"
        elif p in ("openai", "lmstudio", "vllm", "openrouter"):
            # tất cả đều OpenAI-compatible
            self._client = _OpenAICompat(
                self.base_url, self.api_key, self.model)
            self._backend = p
        elif p == "gemini":
            self._client = _Gemini(self.api_key, self.model)
            self._backend = "gemini"
        else:
            self._backend = "rule"

    def _get_client(self):
        if self._client is not None:
            return self._client
        if self.provider == "ollama":
            try:
                import ollama
                self._client = ollama.Client(host=self.base_url)
                self._client.list()
                self._backend = "ollama"
            except Exception:
                self._client = None
                self._backend = "rule"
        elif self._backend in ("openai", "lmstudio", "vllm", "openrouter"):
            if not self._client.available():
                self._client = None
                self._backend = "rule"
        elif self._backend == "gemini":
            if not self._client.available():
                self._client = None
                self._backend = "rule"
        return self._client

    @property
    def backend(self) -> str:
        self._get_client()
        return self._backend

    def available(self) -> bool:
        return self._get_client() is not None and self._backend != "rule"

    def list_models(self) -> list:
        """Trả danh sách model của provider hiện tại (để FE chọn)."""
        if not self._get_client():
            return []
        if self.provider == "ollama":
            try:
                return [m["name"] for m in self._client.list().get("models", [])]
            except Exception:
                return []
        if hasattr(self._client, "list_models"):
            return self._client.list_models()
        return [self.model]

    # ------------------------------------------------------------------ call
    def chat(self, system: str, user: str, temperature: Optional[float] = None,
             max_tokens: Optional[int] = None, json_mode: bool = False) -> str:
        """
        Gọi LLM với system + user prompt. Trả chuỗi text.
        Nếu provider offline -> trả "" (caller tự fallback rule-based).
        """
        temp = temperature if temperature is not None else self.temperature
        mtok = max_tokens or self.max_tokens
        if not self.available():
            return ""
        try:
            if self.provider == "ollama":
                kwargs = {
                    "model": self.model,
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": user}],
                    "options": {"temperature": temp, "num_predict": mtok},
                }
                if json_mode:
                    kwargs["format"] = "json"
                resp = self._client.chat(**kwargs)
                return (resp.get("message", {}).get("content") or "").strip()
            # openai-compat & gemini cùng signature
            return self._client.chat(system, user, temp, mtok, json_mode=json_mode)
        except Exception:
            return ""

    def unload(self) -> None:
        """Yêu cầu Ollama nhả model khỏi VRAM; lần chat sau tự nạp lại."""
        if self.provider == "ollama" and self._client is not None:
            self._client.generate(model=self.model, prompt="", keep_alive=0)

    # ------------------------------------------------------------- json utils
    @staticmethod
    def parse_json(text: str) -> Optional[dict]:
        if not text:
            return None
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except Exception:
            return None


if __name__ == "__main__":
    llm = LLM()
    print("provider:", llm.provider, "| backend:", llm.backend,
          "| model:", llm.model, "| models:", llm.list_models()[:5])
