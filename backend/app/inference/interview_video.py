"""Per-turn WebM storage until the retention deadline. Only the validated PCM goes to STT."""
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from fastapi import HTTPException

MAX_BYTES = 50 * 1024 * 1024
MAX_SECONDS = 130  # đồng hồ 120 giây, cộng phần lệch khi trình duyệt dừng ghi
LEAD = 0.3  # giữ lại một chút trước tiếng nói đầu tiên
log = logging.getLogger(__name__)


def temp_root():
    root = Path(os.getenv("HR_VIDEO_TEMP") or Path.home() / ".hrsystem" / "video-temp")
    return root.expanduser().resolve()


def new_path():
    root = temp_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="turn-", dir=root)) / "answer.webm"


def held_path(transcript_id):
    return temp_root() / f"held-{transcript_id}" / "answer.webm"


def hold(path, transcript_id):
    """Keep a clip under a name that survives restarts, for scoring and for HR to review."""
    target = held_path(transcript_id)
    path.parent.rename(target.parent)
    return target


def held():
    return {p.parent.name.removeprefix("held-"): p
            for p in temp_root().glob("held-*/answer.webm")}


def expires_at(path, days):
    """Giờ UNIX phải xóa video, tính từ lúc nhận được câu trả lời."""
    return path.stat().st_mtime + days * 86400


def playable(path):
    """Bản để xem lại. WebM do trình duyệt ghi không có độ dài và mục lục nên không tua được."""
    review = path.with_name("review.webm")
    if review.exists():
        return review
    fd, tmp = tempfile.mkstemp(suffix=".webm", dir=path.parent)
    os.close(fd)
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file",
                        "-f", "matroska", "-i", str(path), "-c", "copy", "-f", "webm", tmp],
                       check=True, timeout=60)
        os.replace(tmp, review)
        return review
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Could not index an interview video: %s", type(exc).__name__)
        Path(tmp).unlink(missing_ok=True)
        return path


def cleanup(path):
    folder = Path(path).parent
    if folder.parent != temp_root() or not folder.name.startswith(("turn-", "held-")):
        log.error("Refused to delete an unexpected video folder")
        return
    try:
        shutil.rmtree(folder)
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.error("Interview video was not deleted: %s", exc)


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
            check=True, capture_output=True, timeout=30)
        streams = json.loads(probe.stdout)["streams"]
        videos = [s for s in streams if s["codec_name"] in ("vp8", "vp9")]
        if (len(streams) != 2 or len(videos) != 1 or
                not any(s["codec_name"] == "opus" for s in streams) or
                videos[0]["width"] * videos[0]["height"] > 1920 * 1080):
            raise ValueError
        # out_time follows one stream only, so measure the picture separately.
        packets = subprocess.run(
            ["ffprobe", *source, "-select_streams", "v:0",
             "-show_entries", "packet=pts_time", "-of", "csv=p=0"],
            check=True, capture_output=True, timeout=30, text=True).stdout.split()
        if max(float(p.strip(",")) for p in packets if p.strip(",") != "N/A") > MAX_SECONDS:
            raise ValueError
        result = subprocess.run([
            "ffmpeg", "-nostdin", "-xerror", "-progress", "pipe:1", "-threads", "2", *source,
            "-map", "0:a:0", "-t", str(MAX_SECONDS + 1), "-ac", "1", "-ar", "16000", "-f", "s16le", str(pcm),
            "-map", "0:v:0", "-t", str(MAX_SECONDS + 1), "-fps_mode", "passthrough", "-f", "null", "-"
        ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=120, text=True)
        stats = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if (int(stats["frame"]) < 1 or int(stats["out_time_us"]) > MAX_SECONDS * 1_000_000
                or not 0 < pcm.stat().st_size <= MAX_SECONDS * 32000):
            raise ValueError
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        log.error("Could not decode an interview video: %s: %s", type(exc).__name__, exc)
        raise HTTPException(503, "Không thể xử lý video trên máy chủ.")
    except (subprocess.CalledProcessError, ValueError, KeyError):
        raise HTTPException(422, "Cần video WebM VP8/VP9 có tiếng Opus, tối đa 2 phút và 1080p.")
    return np.fromfile(pcm, dtype="<i2").astype(np.float32) / 32768


def speech_start(signal):
    """Giây bắt đầu nói, None nếu không có tiếng nói."""
    try:
        from faster_whisper.vad import get_speech_timestamps
    except ImportError:  # chép lời bằng thư viện khác: bỏ qua dấu hiệu tham khảo này
        return None
    speech = get_speech_timestamps(signal)
    return speech[0]["start"] / 16000 if speech else None


def skip_silence(path, signal, silence):
    """Bỏ đoạn suy nghĩ ở đầu khi chấm tự tin: clip huấn luyện không có đoạn này."""
    begin = max(0.0, silence - LEAD)
    signal = signal[int(begin * 16000):]
    (signal * 32768).astype("<i2").tofile(path.with_suffix(".pcm"))
    path.with_suffix(".begin").write_text(str(begin))
