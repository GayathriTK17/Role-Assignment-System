import os
from datetime import datetime

import joblib
from pymongo import MongoClient
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder


MODEL_PATH = os.path.join(os.path.dirname(__file__), "model.joblib")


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


def train_from_mongo(mongo_uri: str, db_name: str):
    client = MongoClient(mongo_uri)
    db = client[db_name]

    employees = {e["employee_id"]: e for e in db["employees"].find({}, {"_id": 0})}
    feedback = list(db["feedback"].find({}, {"_id": 0}))

    labeled = []
    y = []
    for f in feedback:
        emp = employees.get(f.get("employee_id"))
        if not emp:
            continue
        actual = f.get("actual_role")
        if not actual:
            continue
        labeled.append(_to_features(emp))
        y.append(actual)

    if len(labeled) < 8:
        raise RuntimeError("Not enough feedback rows to train (need at least 8).")

    vectorizer = DictVectorizer(sparse=True)
    X = vectorizer.fit_transform(labeled)

    label_encoder = LabelEncoder()
    y_enc = label_encoder.fit_transform(y)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_enc, test_size=0.2, random_state=42, stratify=y_enc
    )

    model = RandomForestClassifier(
        n_estimators=240,
        random_state=42,
        max_depth=None,
        min_samples_split=2,
        min_samples_leaf=1,
    )
    model.fit(X_train, y_train)
    acc = float(model.score(X_test, y_test))

    joblib.dump(
        {
            "model": model,
            "vectorizer": vectorizer,
            "label_encoder": label_encoder,
            "trained_at": datetime.utcnow().isoformat(),
            "test_accuracy": acc,
        },
        MODEL_PATH,
    )
    return {"model_path": MODEL_PATH, "test_accuracy": acc}


if __name__ == "__main__":
    mongo_uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    db_name = os.environ.get("MONGO_DB", "rolesync")
    result = train_from_mongo(mongo_uri, db_name)
    print(f"Saved model to {result['model_path']}; test accuracy={result['test_accuracy']:.3f}")

