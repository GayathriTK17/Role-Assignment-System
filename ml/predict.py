import os
from dataclasses import dataclass

import joblib


MODEL_PATH = os.path.join(os.path.dirname(__file__), "model.joblib")


@dataclass
class Prediction:
    role: str
    confidence: float


def _normalize_skill(s: str) -> str:
    return (s or "").strip().lower()


def _heuristic_predict(employee: dict):
    skills = {_normalize_skill(s) for s in (employee.get("skills") or [])}
    dept = (employee.get("department") or "").lower()
    pref = (employee.get("preferred_role_type") or "").lower()

    candidates = []

    def score(role, base):
        candidates.append((role, base))

    if {"sql", "excel"}.intersection(skills) or "finance" in dept or "analytical" in pref:
        score("Data Analyst", 0.78)
        score("Financial Analyst", 0.64)

    if {"javascript", "html", "css"}.intersection(skills) or "design" in dept:
        score("Frontend Developer", 0.8)
        score("UX Designer", 0.63)

    if {"python"}.intersection(skills):
        score("Backend Developer", 0.74)
        score("ML Engineer", 0.66)

    if {"leadership", "project management", "communication"}.intersection(skills) or "managerial" in pref:
        score("Project Manager", 0.76)
        score("Operations Lead", 0.62)

    if "hr" in dept or "client-facing" in pref:
        score("HR Business Partner", 0.72)

    if not candidates:
        candidates = [
            ("Operations Lead", 0.58),
            ("Project Manager", 0.52),
            ("Data Analyst", 0.48),
        ]

    candidates = sorted(candidates, key=lambda x: x[1], reverse=True)
    top3 = candidates[:3]
    top_role = {"role": top3[0][0], "confidence": float(top3[0][1])}
    alternatives = [{"role": r, "confidence": float(c)} for r, c in top3[1:]]
    return {"top_role": top_role, "alternatives": alternatives, "source": "heuristic"}


def _to_features(employee: dict):
    skills = employee.get("skills") or []
    skills = [str(s).strip() for s in skills if str(s).strip()]

    feats = {
        "department": employee.get("department") or "",
        "performance_level": employee.get("performance_level") or "",
        "preferred_role_type": employee.get("preferred_role_type") or "",
        "open_to_relocation": employee.get("open_to_relocation") or "",
        "preferred_work_mode": employee.get("preferred_work_mode") or "",
        "years_experience": float(employee.get("years_experience") or 0),
        "last_appraisal_score": float(employee.get("last_appraisal_score") or 0),
    }
    for s in skills:
        feats[f"skill={s.lower()}"] = 1.0
    return feats


def predict_roles(db, employee: dict):
    """
    Returns:
      {
        top_role: { role, confidence },
        alternatives: [{role, confidence}, ...],
        source: "model" | "heuristic"
      }
    """
    if not os.path.exists(MODEL_PATH):
        return _heuristic_predict(employee)

    try:
        bundle = joblib.load(MODEL_PATH)
        model = bundle["model"]
        vectorizer = bundle["vectorizer"]
        label_encoder = bundle["label_encoder"]

        X = vectorizer.transform([_to_features(employee)]).toarray()

        # Keep a stable feature ordering: vectorizer already outputs numeric array.
        probs = model.predict_proba(X)[0]
        classes = model.classes_

        pairs = sorted(zip(classes, probs), key=lambda p: p[1], reverse=True)[:3]
        top = pairs[0]
        alts = pairs[1:]

        top_role = {"role": label_encoder.inverse_transform([top[0]])[0], "confidence": float(top[1])}
        alternatives = [
            {"role": label_encoder.inverse_transform([c])[0], "confidence": float(p)}
            for c, p in alts
        ]
        return {"top_role": top_role, "alternatives": alternatives, "source": "model"}
    except Exception:
        return _heuristic_predict(employee)

