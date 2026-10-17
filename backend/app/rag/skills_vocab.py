"""
Module: Skill vocabulary + synonym normalization — Improve A
Vấn đề cũ: `_extract_cv_skills` chỉ substring-match -> bỏ sót paraphrase
  ("PyTorch" vs "deep learning framework", "Hadoop" vs "big data").

Cải tiến:
  1. SKILL_SYNONYMS — canonical skill -> set các cách viết thay thế/phổ biến.
     Chuẩn hóa cả JD skills lẫn CV tokens về canonical trước khi greedy match.
  2. extract_skills() — so khớp multi-word phrase với word boundary (không phải
     substring thuần -> tránh "R" khớp trong "R&D"), kèm fuzzy alias.

Không phụ thuộc model ngoài — thuần deterministic, test offline được.
Có thể mở rộng thành NER/LLM sau; giữ vocab nhỏ gọn nhưng đủ phủ tech domain.
"""

import re
from typing import List, Set, Dict

# ---------------------------------------------------------------------------
# Canonical skill -> aliases. canonical viết thường là key.
# Nguồn: skill phổ biến trong DS/DE/BA/Java job postings + resume dataset.
# ---------------------------------------------------------------------------
SKILL_SYNONYMS: Dict[str, List[str]] = {
    # --- programming languages ---
    "python": ["python", "python3", "py"],
    "r": ["r", "r language", "r programming"],
    "java": ["java", "java8", "java 8", "j2ee", "java ee"],
    "scala": ["scala"],
    "sql": ["sql", "structured query language", "t-sql", "pl/sql", "plsql", "mysql", "postgres", "postgresql", "mssql", "sql server", "oracle sql"],
    "javascript": ["javascript", "js", "es6", "typescript", "ts"],
    "c++": ["c++", "cpp"],
    "c#": ["c#", "c sharp", ".net", "dotnet", "asp.net"],

    # --- big data / data eng ---
    "spark": ["spark", "apache spark", "pyspark", "spark sql", "spark streaming"],
    "hadoop": ["hadoop", "hdfs", "mapreduce", "map reduce", "hadoop ecosystem", "hive", "pig", "yarn"],
    "big data": ["big data", "bigdata", "large scale data", "distributed data"],
    "kafka": ["kafka", "apache kafka"],
    "airflow": ["airflow", "apache airflow"],
    "etl": ["etl", "elt", "extract transform load", "data pipeline", "data pipelines"],
    "data warehousing": ["data warehouse", "data warehousing", "dwh", "redshift", "snowflake", "bigquery", "databricks"],
    "nosql": ["nosql", "mongodb", "cassandra", "hbase", "dynamodb", "cosmos db"],

    # --- ML / AI ---
    "machine learning": ["machine learning", "ml", "statistical modeling", "predictive modeling", "predictive analytics"],
    "deep learning": ["deep learning", "dl", "neural network", "neural networks", "cnn", "rnn", "lstm", "transformer"],
    "tensorflow": ["tensorflow", "tf", "keras"],
    "pytorch": ["pytorch", "torch", "py torch"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "nlp": ["nlp", "natural language processing", "text mining", "text analytics"],
    "computer vision": ["computer vision", "cv", "image processing", "opencv"],
    "reinforcement learning": ["reinforcement learning", "rl"],

    # --- data science / analysis ---
    "data analysis": ["data analysis", "data analytics", "data analyst", "exploratory data analysis", "eda", "data wrangling", "data cleaning"],
    "data visualization": ["data visualization", "data viz", "visualization", "tableau", "power bi", "powerbi", "matplotlib", "seaborn", "plotly", "d3.js", "looker"],
    "statistics": ["statistics", "statistical analysis", "statistical modeling", "hypothesis testing", "a/b testing", "ab testing", "probability"],
    "pandas": ["pandas", "numpy", "scipy"],
    "data modeling": ["data modeling", "data model", "dimensional modeling", "schema design", "star schema", "database design", "er diagram", "entity relationship"],

    # --- cloud / devops ---
    "aws": ["aws", "amazon web services", "ec2", "s3", "emr", "glue", "lambda", "redshift", "athena"],
    "azure": ["azure", "microsoft azure", "azure data factory", "adf", "azure databricks"],
    "gcp": ["gcp", "google cloud", "google cloud platform", "bigquery", "gke"],
    "docker": ["docker", "containerization", "containers"],
    "kubernetes": ["kubernetes", "k8s", "helm"],
    "ci/cd": ["ci/cd", "cicd", "jenkins", "gitlab ci", "github actions", "devops"],
    "git": ["git", "github", "gitlab", "bitbucket", "version control"],

    # --- web / software ---
    "rest api": ["rest", "rest api", "restful", "restful api", "api", "web services", "microservices", "micro-service"],
    "spring": ["spring", "spring boot", "springboot", "spring mvc", "spring framework"],
    "react": ["react", "reactjs", "react.js", "next.js", "nextjs"],
    "angular": ["angular", "angularjs", "angular.js"],
    "node.js": ["node", "node.js", "nodejs", "express", "express.js"],
    "django": ["django", "flask", "fastapi"],

    # --- BA / PM / process ---
    "business analysis": ["business analysis", "business analyst", "ba", "requirements gathering", "requirements analysis", "use case", "user stories", "brd", "frd"],
    "project management": ["project management", "project manager", "pm", "pmp", "prince2", "program management"],
    "agile": ["agile", "scrum", "kanban", "scrum master", "safe", "sprint", "jira", "stakeholder management"],
    "excel": ["excel", "microsoft excel", "ms excel", "pivot table", "vlookup", "vba", "power query"],
}

# canonical -> compiled regex (word-boundary, case-insensitive)
def _build_patterns() -> Dict[str, re.Pattern]:
    pats = {}
    for canon, aliases in SKILL_SYNONYMS.items():
        # escape + allow optional plural/dash variants; longest alias first
        alts = sorted(set(aliases) | {canon}, key=len, reverse=True)
        alt_re = "|".join(re.escape(a) for a in alts)
        pats[canon] = re.compile(rf"(?<![\w+#.]){alt_re}(?![\w+#.])", re.IGNORECASE)
    return pats


_PATTERNS = _build_patterns()

# alias -> canonical (để map CV alias về canonical JD)
_ALIAS2CANON: Dict[str, str] = {}
for _canon, _aliases in SKILL_SYNONYMS.items():
    for _a in set(_aliases) | {_canon}:
        _ALIAS2CANON[_a.lower()] = _canon


def normalize_skill(skill: str) -> str:
    """Đưa 1 skill bất kỳ về canonical. 'PyTorch' -> 'pytorch', 'Spark SQL' -> 'spark'."""
    return _ALIAS2CANON.get(skill.strip().lower(), skill.strip().lower())


def extract_skills(text: str, vocab_extra: List[str] = None) -> List[str]:
    """
    Trích skill canonical từ văn bản tự do (CV đã clean hoặc raw).

    - So khớp multi-word bằng word-boundary regex (không substring thuần).
    - Chuẩn hóa về canonical ('PyTorch' -> 'pytorch').
    - vocab_extra: các skill ngoài SKILL_SYNONYMS (vd từ job_skills Kaggle)
      được match nguyên văn rồi map về canonical nếu có.

    Returns: list canonical unique, giữ thứ tự xuất hiện.
    """
    if not text:
        return []
    low = text.lower()
    found: List[str] = []
    seen: Set[str] = set()

    # canonical skills có trong SKILL_SYNONYMS
    for canon, pat in _PATTERNS.items():
        if pat.search(low):
            if canon not in seen:
                seen.add(canon)
                found.append(canon)

    # vocab_extra (jd_skill Kaggle) — match nguyên cụm rồi normalize
    for raw in (vocab_extra or []):
        key = str(raw).strip().lower()
        if not key or key in seen:
            continue
        canon = _ALIAS2CANON.get(key, key)
        # match boundary với cụm gốc
        if re.search(rf"(?<![\w+#.]){re.escape(key)}(?![\w+#.])", low):
            if canon not in seen:
                seen.add(canon)
                found.append(canon)

    return found


def normalize_skill_list(skills: List[str]) -> List[str]:
    """Normalize 1 list skill về canonical unique (giữ order)."""
    out, seen = [], set()
    for s in skills or []:
        c = normalize_skill(s)
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out
