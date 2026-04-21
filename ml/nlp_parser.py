import os
import re
from collections import Counter

import nltk


_STOPWORDS = None


def _ensure_nltk():
    global _STOPWORDS
    if _STOPWORDS is not None:
        return

    try:
        nltk.data.find("tokenizers/punkt")
    except LookupError:
        nltk.download("punkt", quiet=True)
    try:
        nltk.data.find("corpora/stopwords")
    except LookupError:
        nltk.download("stopwords", quiet=True)

    from nltk.corpus import stopwords

    _STOPWORDS = set(stopwords.words("english"))


SKILL_TAXONOMY = {
    "Python": {"python", "flask", "django", "pandas", "numpy"},
    "SQL": {"sql", "postgres", "mysql", "mongodb", "database", "databases"},
    "Excel": {"excel", "spreadsheets", "pivot", "vlookup"},
    "Figma": {"figma", "wireframe", "wireframes", "prototype", "prototyping"},
    "JavaScript": {"javascript", "js", "typescript", "frontend"},
    "HTML": {"html", "html5"},
    "CSS": {"css", "css3"},
    "Communication": {"communication", "presentations", "writing", "stakeholder"},
    "Leadership": {"leadership", "mentoring", "coaching", "management"},
    "Project Management": {"project", "planning", "delivery", "roadmap", "scrum", "agile"},
    "Data Visualization": {"dashboard", "visualization", "tableau", "powerbi", "power", "bi"},
    "Statistics": {"statistics", "statistical", "regression", "hypothesis"},
    "User Research": {"research", "interviews", "usability", "testing"},
    "Finance": {"finance", "forecast", "budget", "modeling", "valuation"},
}


def extract_keywords(text: str, top_k: int = 18):
    _ensure_nltk()

    text = text or ""
    text = re.sub(r"[^A-Za-z0-9\s\-\+]", " ", text)
    tokens = [t.lower() for t in nltk.word_tokenize(text) if t.strip()]

    cleaned = []
    for t in tokens:
        if t in _STOPWORDS:
            continue
        if len(t) < 3:
            continue
        if t.isdigit():
            continue
        cleaned.append(t)

    freq = Counter(cleaned)
    return [w for w, _ in freq.most_common(top_k)]


def map_keywords_to_skills(keywords):
    out = set()
    kw = {k.lower() for k in (keywords or [])}
    for skill, variants in SKILL_TAXONOMY.items():
        if kw.intersection(variants):
            out.add(skill)
    return sorted(out, key=lambda s: s.lower())


def extract_skills_from_text(text: str):
    keywords = extract_keywords(text)
    return map_keywords_to_skills(keywords)


def extract_skills_from_upload(file_storage, upload_dir: str):
    """
    Accepts a Flask FileStorage. If it's a .txt, parse directly.
    If it's a PDF, attempt text extraction. Returns a list of mapped skills.
    """
    if not file_storage or not getattr(file_storage, "filename", ""):
        return []

    filename = file_storage.filename
    ext = os.path.splitext(filename)[1].lower()
    if ext not in {".txt", ".pdf"}:
        return []

    os.makedirs(upload_dir, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9\.\-_]", "_", filename)
    path = os.path.join(upload_dir, safe_name)
    file_storage.save(path)

    try:
        if ext == ".txt":
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            return extract_skills_from_text(text)

        if ext == ".pdf":
            try:
                from PyPDF2 import PdfReader

                reader = PdfReader(path)
                pages = [p.extract_text() or "" for p in reader.pages]
                text = "\n".join(pages)
                return extract_skills_from_text(text)
            except Exception:
                return []

    finally:
        try:
            os.remove(path)
        except Exception:
            pass

    return []

