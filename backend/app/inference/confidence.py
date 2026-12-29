"""Offline-only E2 + eGeMAPS inference. Load ML dependencies in the worker."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import numpy as np


def available() -> bool:
    root = os.getenv("CONFIDENCE_DIR")
    return bool(root and all((Path(root) / f).is_file() for f in (
        "adapter_config.json", "adapter_model.safetensors", "voice.npz", "prompt.txt"
    )))


def fuse(e2: int, audio: int) -> float:
    if e2 not in range(4) or audio not in range(4):
        raise ValueError("Invalid confidence level")
    return (e2 + audio) / 2


def audio_levels(bundle, features):
    x = np.nan_to_num((features - bundle["mean"]) / bundle["std"]).astype(np.float32)
    hidden = np.maximum(x @ bundle["w1"].T + bundle["b1"], 0)
    logits = hidden @ bundle["w2"].T + bundle["b2"]
    if not np.isfinite(logits).all():
        raise ValueError("Non-finite logits")
    return logits.argmax(axis=-1)


def first_frame(path, times):
    """Bỏ các khung lúc ứng viên còn suy nghĩ, khớp với phần tiếng đã cắt (interview_video.skip_silence)."""
    start = Path(path).with_suffix(".begin")
    begin = float(start.read_text()) if start.exists() else 0.0
    return min(int(np.searchsorted(times, begin)), len(times) - 1)


def frames(path):
    """WebM from MediaRecorder may have no duration or index. Decode sequentially."""
    import av
    from PIL import Image

    with av.open(path, format="matroska") as video:
        times = [frame.time or 0.0 for frame in video.decode(video=0)]
    if not times:
        raise ValueError("Empty video")
    indices = np.linspace(first_frame(path, times), len(times) - 1, 32).astype(int)
    sampled = {}
    with av.open(path, format="matroska") as video:
        for i, frame in enumerate(video.decode(video=0)):
            if i in indices:
                image = frame.to_image()
                image.thumbnail((448, 448), Image.Resampling.BILINEAR)
                buf = io.BytesIO()
                image.save(buf, "JPEG", quality=85)
                sampled[i] = Image.open(buf).convert("RGB")
    return [sampled[i] for i in indices]


def training_attention():
    """Attention used to train and evaluate E2. T4 runs out of memory without it."""
    from torch.nn.attention import SDPBackend, sdpa_kernel
    from transformers.integrations import sdpa_attention

    sdpa_attention.use_gqa_in_sdpa = lambda *args, **kwargs: False
    return sdpa_kernel([SDPBackend.EFFICIENT_ATTENTION])


def visual_level(root, path, transcript):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required for E2")
    base = os.getenv("CONFIDENCE_BASE", "Qwen/Qwen3-VL-2B-Instruct")
    processor = AutoProcessor.from_pretrained(base, local_files_only=True)
    model = AutoModelForImageTextToText.from_pretrained(
        base, local_files_only=True, device_map={"": 0}, dtype=torch.float16,
        attn_implementation="sdpa",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float16, bnb_4bit_quant_type="nf4"),
    )
    model = PeftModel.from_pretrained(model, str(root), local_files_only=True).eval()
    content = [{"type": "image", "image": im} for im in frames(path)]
    prompt = (root / "prompt.txt").read_text(encoding="utf-8")
    content.append({"type": "text", "text": prompt + transcript.strip()})
    inputs = processor.apply_chat_template(
        [{"role": "user", "content": content}], tokenize=True,
        add_generation_prompt=True, return_dict=True, return_tensors="pt"
    ).to("cuda")
    with torch.inference_mode(), training_attention():
        result = model.generate(**inputs, max_new_tokens=64, do_sample=False)
    text = processor.decode(result[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
    level = json.loads(text)["confidence_score"]["score"]
    if type(level) is not int or level not in range(4):
        raise ValueError("Invalid E2 response")
    return level


def score(path: str, transcript: str) -> float:
    import opensmile

    root = Path(os.environ["CONFIDENCE_DIR"])
    pcm = Path(path).with_suffix(".pcm")
    signal = np.fromfile(pcm, dtype="<i2").astype(np.float32) / 32768
    smile = opensmile.Smile(opensmile.FeatureSet.eGeMAPSv02, opensmile.FeatureLevel.Functionals)
    features = smile.process_signal(signal, 16000)
    with np.load(root / "voice.npz", allow_pickle=False) as bundle:
        x = features.loc[:, bundle["columns"].tolist()].to_numpy(dtype=float)
        level = int(audio_levels(bundle, x)[0])
    return fuse(visual_level(root, path, transcript), level)


TIMEOUT = 300
_guard = threading.Lock()
_process = None


def command(path):
    # E2 needs transformers 5 while the ConFit v2 ranker needs transformers 4.
    python = os.path.expanduser(os.getenv("CONFIDENCE_PYTHON") or sys.executable)
    return [python, "-m", "backend.app.inference.confidence", path]


def run(path: str, transcript: str) -> float:
    """Score one clip in a fresh process, so its GPU memory and deadline are enforceable."""
    global _process
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [
        str(Path(__file__).resolve().parents[3]), env.get("PYTHONPATH")]))
    with _guard:
        process = _process = subprocess.Popen(
            command(path), env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        # The transcript goes through stdin: argv is visible to other users.
        out, err = process.communicate(transcript.encode("utf-8"), timeout=TIMEOUT)
    except BaseException:
        process.kill()
        process.communicate()
        raise
    finally:
        with _guard:
            _process = None
    if process.returncode:
        # The last traceback line names the cause without echoing the prompt.
        lines = err.decode("utf-8", "replace").strip().splitlines() or ["no output"]
        raise RuntimeError(f"exit {process.returncode}: {lines[-1][:300]}")
    value = float(out.strip().splitlines()[-1])
    if value not in (0, .5, 1, 1.5, 2, 2.5, 3):
        raise ValueError("score out of range")
    return value


def kill():
    with _guard:
        if _process is not None:
            _process.kill()


if __name__ == "__main__":
    print(score(sys.argv[1], sys.stdin.buffer.read().decode("utf-8")))
