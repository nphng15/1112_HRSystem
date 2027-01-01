"""Sửa từ Whisper nghe nhầm trước khi Interviewer và Evaluator đọc câu trả lời.

Code dò các cụm phát âm gần giống keyword để gợi ý, LLM chọn theo ngữ cảnh câu trả lời,
rồi code kiểm tra lại từng cặp (nghe được -> ý nói) và chặn cặp làm đổi nội dung.
"""
import json
import re
from difflib import SequenceMatcher
from typing import List, Optional

from backend.app.agents.llm import LLM
from backend.app.agents.prompts import TRANSCRIPT_FIX_PROMPT

MAX_FIXES = 15
MIN_SPELLING = 0.45      # giống về chữ
MIN_SOUND = 0.7          # giống về âm
MIN_HINT = 0.72          # gợi ý cho LLM thì cần giống hơn
MAX_HINTS = 12
_NEGATION = re.compile(r"\b(?:no|not|never|none|without|cannot|\w+n't)\b", re.IGNORECASE)
# Từ đúng và dễ lẫn với nhau: đổi chúng là sửa kiến thức giùm ứng viên, không phải sửa lỗi nghe.
_REAL_TERMS = {
    "get", "put", "post", "patch", "delete", "java", "javascript", "typescript", "sql", "nosql", "mysql", "postgresql",
    "mongodb", "redis", "kafka", "spark", "python", "django", "flask", "fastapi", "spring", "react", "docker",
    "kubernetes", "stack", "queue", "list", "set", "map", "array", "tcp", "udp", "http", "https", "authentication",
    "authorization", "inner join", "outer join", "left join", "right join", "primary key", "foreign key", "process",
    "thread", "class", "object", "interface", "overriding", "overloading", "synchronous", "asynchronous",
}


# Từ quyết định ý khen chê, tăng giảm: nghe gần giống nhau cũng không được đổi ("slower" -> "faster").
_DIRECTION = set("""fast faster fastest slow slower slowest quick quicker increase increased increases increasing decrease
decreased decreases decreasing reduce reduced reduces reducing improve improved improves add added adds adding remove removed
removes removing more less most least higher lower high low up down before after always sometimes good bad better worse
best worst true false correct incorrect success successful fail failed fails enable enabled disable disabled can must
should allow allows allowed prevent prevents all some any every""".split())
_FILLERS = set("""a an and are as at be but by for from had has have i if in is it its just like maybe me my of okay on or
our so that the then there they this to up very was we were when which will with yeah yes you your""".split())
# Keyword hay gặp khi phỏng vấn, dùng cùng kỹ năng trong JD để dò từ nghe nhầm.
_KEYWORDS = [
    "FastAPI", "Django", "Flask", "REST API", "GraphQL", "Spring Boot", "Hibernate", "NestJS", "Node.js", "Express",
    "React", "Next.js", "Angular", "JavaScript", "TypeScript", "Python", "PostgreSQL", "MySQL", "MongoDB", "Redis",
    "Elasticsearch", "Kafka", "RabbitMQ", "Spark", "Airflow", "Hadoop", "Docker", "Kubernetes", "Jenkins", "GitHub",
    "Terraform", "Linux", "Nginx", "Prometheus", "Grafana", "microservices", "backend", "frontend", "database", "query",
    "index", "B-tree", "cache", "thread", "virtual thread", "virtual users", "I/O bound", "CPU bound", "async", "latency",
    "throughput", "response time", "bottleneck", "load test", "spike test", "stress test", "pagination", "transaction",
    "deadlock", "middleware", "authentication", "authorization", "pandas", "TensorFlow", "PyTorch", "scikit-learn",
    "ETL pipeline", "data warehouse", "Power BI", "Tableau", "regression",
]
_SPELLING_TO_SOUND = [("ph", "f"), ("th", "t"), ("sch", "s"), ("sh", "s"), ("ch", "s"), ("tion", "sn"), ("ck", "k"),
                      ("qu", "k"), ("x", "ks"), ("dj", "j"), ("dg", "j"), ("kn", "n"), ("wr", "r"), ("gh", "")]
# Gộp các phụ âm người Việt nói tiếng Anh và Whisper hay lẫn: b/p, d/t, v/f, g/k, s/z/j, l/r, m/n.
_SOUND_CLASS = str.maketrans({"b": "p", "d": "t", "v": "f", "g": "k", "c": "k", "q": "k", "z": "s", "j": "s",
                              "r": "l", "m": "n", "a": "", "e": "", "i": "", "o": "", "u": "", "y": "", "h": "", "w": ""})


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _sound(text: str) -> str:
    """Khung phụ âm của cách đọc: "threads" -> "tlts", "flats" -> "flts"."""
    s = _letters(text)
    for spelling, sound in _SPELLING_TO_SOUND:
        s = s.replace(spelling, sound)
    s = re.sub(r"c(?=[eiy])", "s", s).translate(_SOUND_CLASS)
    return re.sub(r"(.)\1+", r"\1", s)


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _direction(text: str) -> set:
    return _DIRECTION & set(re.findall(r"[a-z]+", text.lower()))


def _sounds_alike(heard: str, meant: str) -> bool:
    if _ratio(_letters(heard), _letters(meant)) >= MIN_SPELLING:
        return True
    a, b = _sound(heard), _sound(meant)
    return min(len(a), len(b)) >= 3 and _ratio(a, b) >= MIN_SOUND


def _hints(transcript: str, keywords: List[str], known: set) -> List[dict]:
    """Cụm 1-3 từ trong câu trả lời nghe gần giống một keyword, giống nhất xếp trước."""
    targets = [(k, _letters(k), _sound(k)) for k in keywords]
    exact, best = {name for _, name, _ in targets} | {_letters(k) for k in known}, {}
    for sentence in re.split(r"[.,;:!?]+\s", transcript):
        words = re.findall(r"[\w'/.-]+", sentence)
        for size in (1, 2, 3):
            for i in range(len(words) - size + 1):
                part = [w.strip(".'-") for w in words[i:i + size]]
                heard = " ".join(part)
                letters, sound = _letters(heard), _sound(heard)
                if len(letters) < 5 or part[0].lower() in _FILLERS or part[-1].lower() in _FILLERS:
                    continue
                # Keyword đã nghe đúng nằm sẵn trong cụm: chỉ xét keyword dài hơn chứa nó ("Postura SQL" -> "PostgreSQL").
                heard_right = {_letters(" ".join(part[x:y])) for x in range(size) for y in range(x + 1, size + 1)} & exact
                for name, name_letters, name_sound in targets:
                    if (abs(len(letters) - len(name_letters)) > 4
                            or any(k == name_letters or k not in name_letters for k in heard_right)):
                        continue
                    score = (_ratio(letters, name_letters) + _ratio(sound, name_sound)) / 2
                    if score >= MIN_HINT and score > best.get(heard, (0, ""))[0]:
                        best[heard] = (score, name)
    top = sorted(best.items(), key=lambda kv: -kv[1][0])[:MAX_HINTS]
    return [{"heard": heard, "sounds_like": name} for heard, (_, name) in top]


def _is_safe(heard: str, meant: str, known: set) -> bool:
    return (
        len(_letters(heard)) >= 4 and len(_letters(meant)) >= 2
        and heard.lower() != meant.lower()
        and len(heard.split()) <= 4 and len(meant.split()) <= len(heard.split()) + 1 and len(meant) <= 40
        and heard.lower() not in known
        and not _NEGATION.search(heard.replace("’", "'")) and not _NEGATION.search(meant.replace("’", "'"))
        and re.findall(r"\d+", heard) == re.findall(r"\d+", meant)
        and _direction(heard) == _direction(meant)
        and _sounds_alike(heard, meant)
    )


class TranscriptFixer:
    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or LLM()

    def fix(self, question: str, transcript: str, jd_skills: Optional[List[str]] = None) -> str:
        """Bản chép lời đã sửa từ nghe nhầm. LLM lỗi thì trả nguyên văn, không chặn phỏng vấn."""
        if not transcript.strip() or not self.llm.available():
            return transcript
        skills = (jd_skills or [])[:20]
        known = _REAL_TERMS | {s.strip().lower() for s in skills}
        payload = {"question": question, "jd_skills": skills, "transcript": transcript,
                   "sound_hints": _hints(transcript, list(dict.fromkeys(skills + _KEYWORDS)), known)}
        data = self.llm.parse_json(self.llm.chat(
            TRANSCRIPT_FIX_PROMPT, json.dumps(payload, ensure_ascii=False),
            temperature=0.0, max_tokens=500, json_mode=True))
        fixes = data.get("fixes") if isinstance(data, dict) else None
        if not isinstance(fixes, list):
            return transcript
        text = transcript
        for item in fixes[:MAX_FIXES]:
            if not isinstance(item, dict):
                continue
            heard, meant = (" ".join(str(item.get(k) or "").split()) for k in ("heard", "meant"))
            if _is_safe(heard, meant, known):
                text = re.sub(rf"(?<!\w){re.escape(heard)}(?!\w)", lambda _: meant, text, flags=re.IGNORECASE)
        return text
