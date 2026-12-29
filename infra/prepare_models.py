"""Prepare the versioned public model cache before starting the GPU stack."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

ROOT = Path(os.environ.get("HF_HOME", "/opt/hf")) / "hr-v1"
BUNDLE = "https://github.com/nphng15/1112_HRSystem/releases/download/hr-models-v1/hr-models-v1.zip"
DIGEST = "98adf1f182a0bfb49673ac17633889f0fb585e35ea0d905c9f464ba7d1869e18"
QWEN_REV = "89644892e4d85e24eaac8bacfd4f463576704203"


def checkpoints(root):
    dest = root / "checkpoints"
    if (dest / ".ready").is_file() and (dest / ".ready").read_text() == DIGEST:
        return
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        archive = Path(tmp) / "bundle.zip"
        print("Downloading Neural Ranker, FSE-GNN-PJF and E2 + eGeMAPS…", flush=True)
        with urllib.request.urlopen(BUNDLE, timeout=180) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)
        with archive.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != DIGEST:
                raise RuntimeError("Incorrect model archive checksum")
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
        (dest / ".ready").write_text(DIGEST)


def prepare():
    from huggingface_hub import snapshot_download
    from backend.app.rag.confit_ranker import DEFAULT_MODEL, DEFAULT_REVISION

    root = ROOT
    root.mkdir(parents=True, exist_ok=True)
    checkpoints(root)
    gpu = os.environ.get("CONFIDENCE_PYTHON")  # only the GPU image sets it
    repos = [(DEFAULT_MODEL, DEFAULT_REVISION, "confit")]
    if gpu:
        repos.append(("Qwen/Qwen3-VL-2B-Instruct", QWEN_REV, "qwen"))
    for repo, rev, name in repos:
        path = root / name
        ready = path / ".ready"
        if ready.is_file() and ready.read_text() == rev and (path / "model.safetensors").is_file():
            continue
        print("Downloading", repo, flush=True)
        snapshot_download(repo, revision=rev, local_dir=path, max_workers=2,
                          allow_patterns=["*.py", "*.json", "*.txt", "*.safetensors"])
        ready.write_text(rev)
    if gpu:
        subprocess.run([gpu, "-c",
                        "import torch, opensmile, peft, bitsandbytes; "
                        "assert torch.cuda.is_available(), 'CUDA unavailable'; "
                        "print('E2 GPU:', torch.cuda.get_device_name(0))"], check=True)
    print("HR System models ready.")


if __name__ == "__main__":
    prepare()
