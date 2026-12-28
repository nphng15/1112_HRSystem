"""Temporary per-turn WebM storage. Only the validated PCM goes to STT."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from fastapi import HTTPException

MAX_BYTES = 50 * 1024 * 1024


def temp_root():
    return Path(os.getenv("HR_VIDEO_TEMP", Path.home() / ".hrsystem" / "video-temp"))


def new_path():
    root = temp_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="turn-", dir=root)) / "answer.webm"


def cleanup(path):
    folder = Path(path).parent
    if folder.parent == temp_root() and folder.name.startswith("turn-"):
        shutil.rmtree(folder, ignore_errors=True)


async def receive(request, path):
    if request.headers.get("content-type", "").split(";")[0] != "video/webm":
        raise HTTPException(415, "Cần video WebM.")
    size = 0
    with path.open("wb") as out:
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BYTES:
                raise HTTPException(413, "Video vượt quá 50 MiB.")
            out.write(chunk)


def decode(path):
    # Force the demuxer and reject playlists, external protocols and unexpected codecs.
    source = ["-v", "error", "-protocol_whitelist", "file", "-f", "matroska", "-i", str(path)]
    pcm = path.with_suffix(".pcm")
    try:
        probe = subprocess.run(
            ["ffprobe", *source, "-show_entries", "stream=codec_name,width,height", "-of", "json"],
            check=True, capture_output=True, timeout=10)
        streams = json.loads(probe.stdout)["streams"]
        videos = [s for s in streams if s["codec_name"] in ("vp8", "vp9")]
        if (len(streams) != 2 or len(videos) != 1 or
                not any(s["codec_name"] == "opus" for s in streams) or
                videos[0]["width"] * videos[0]["height"] > 1920 * 1080):
            raise ValueError
        result = subprocess.run([
            "ffmpeg", "-nostdin", "-xerror", "-progress", "pipe:1", "-threads", "2", *source,
            "-map", "0:a:0", "-t", "181", "-ac", "1", "-ar", "16000", "-f", "s16le", str(pcm),
            "-map", "0:v:0", "-t", "181", "-fps_mode", "passthrough", "-f", "null", "-"
        ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=45, text=True)
        stats = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if (int(stats["frame"]) < 1 or int(stats["out_time_us"]) > 180_000_000
                or not 0 < pcm.stat().st_size <= 180 * 32000):
            raise ValueError
    except (FileNotFoundError, subprocess.TimeoutExpired):
        raise HTTPException(503, "Không thể xử lý video trên máy chủ.")
    except (subprocess.CalledProcessError, ValueError, KeyError):
        raise HTTPException(422, "Cần video WebM VP8/VP9 có tiếng Opus, tối đa 3 phút và 1080p.")
    return np.fromfile(pcm, dtype="<i2").astype(np.float32) / 32768
