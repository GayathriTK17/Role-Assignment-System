import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from pymongo import MongoClient

from ml.predict import predict_roles
from ml.nlp_parser import extract_skills_from_upload


load_dotenv()


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "rolesync-dev-secret")

    mongo_uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    mongo_db_name = os.environ.get("MONGO_DB", "rolesync")
    client = MongoClient(mongo_uri)
    db = client[mongo_db_name]

    app.config["MONGO_DB"] = db
    app.config["UPLOAD_DIR"] = os.path.join(os.path.dirname(__file__), "uploads")
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)

    def ensure_seed_data():
        roles = db["roles"]
        if roles.count_documents({}) == 0:
            roles.insert_many(
                [
                    {
                        "name": "Data Analyst",
                        "track": "Analytical",
                        "required_skills": ["SQL", "Excel", "Statistics", "Reporting"],
                    },
                    {
                        "name": "Frontend Developer",
                        "track": "Technical",
                        "required_skills": ["JavaScript", "HTML", "CSS", "React"],
                    },
                    {
                        "name": "Backend Developer",
                        "track": "Technical",
                        "required_skills": ["Python", "APIs", "Databases", "Testing"],
                    },
                    {
                        "name": "ML Engineer",
                        "track": "Technical",
                        "required_skills": ["Python", "Machine Learning", "Pandas", "Modeling"],
                    },
                    {
                        "name": "Project Manager",
                        "track": "Managerial",
                        "required_skills": ["Planning", "Communication", "Stakeholder Management", "Delivery"],
                    },
                    {
                        "name": "UX Designer",
                        "track": "Creative",
                        "required_skills": ["Figma", "User Research", "Wireframing", "Prototyping"],
                    },
                    {
                        "name": "Financial Analyst",
                        "track": "Analytical",
                        "required_skills": ["Excel", "Forecasting", "Financial Modeling", "Reporting"],
                    },
                    {
                        "name": "HR Business Partner",
                        "track": "Client-Facing",
                        "required_skills": ["Employee Relations", "Coaching", "Communication", "Policy"],
                    },
                    {
                        "name": "Operations Lead",
                        "track": "Analytical",
                        "required_skills": ["Process Improvement", "Operations", "Planning", "Coordination"],
                    },
                ]
            )

        employees = db["employees"]
        if employees.count_documents({}) == 0:
            seed_path = os.path.join(os.path.dirname(__file__), "data", "sample_employees.json")
            if os.path.exists(seed_path):
                import json

                with open(seed_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data:
                    for e in data:
                        e["created_at"] = datetime.now(timezone.utc)
                        e.setdefault("status", "Pending")
                    employees.insert_many(data)

    @app.before_request
    def _seed_once():
        if not app.config.get("_SEEDED"):
            ensure_seed_data()
            app.config["_SEEDED"] = True

    def require_auth():
        if not session.get("is_authed"):
            return redirect(url_for("login"))
        return None

    @app.get("/")
    def login():
        return render_template("login.html")

    @app.post("/")
    def login_post():
        emp_id = (request.form.get("employee_id") or "").strip()
        password = request.form.get("password") or ""

        if not emp_id or not password:
            flash("Please enter your Employee ID and password.", "warning")
            return redirect(url_for("login"))

        session["is_authed"] = True
        session["user_id"] = emp_id
        return redirect(url_for("dashboard"))

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/dashboard")
    def dashboard():
        auth = require_auth()
        if auth:
            return auth

        employees = db["employees"]
        recs = db["recommendations"]
        roles = db["roles"]

        total_employees = employees.count_documents({})
        pending_recs = recs.count_documents({"status": "Pending"})
        roles_available = roles.count_documents({})

        pipeline = [
            {"$group": {"_id": None, "avg": {"$avg": "$confidence"}}},
        ]
        avg_doc = list(recs.aggregate(pipeline))
        avg_conf = round((avg_doc[0]["avg"] or 0) * 100) if avg_doc else 0

        recent = list(
            employees.find({}, {"_id": 0})
            .sort("created_at", -1)
            .limit(8)
        )
        for r in recent:
            r["created_at_display"] = _fmt_dt(r.get("created_at"))

        return render_template(
            "dashboard.html",
            active="Overview",
            metrics={
                "total_employees": total_employees,
                "pending_recs": pending_recs,
                "roles_available": roles_available,
                "avg_conf": avg_conf,
            },
            recent=recent,
        )

    @app.get("/employee/new")
    def employee_new():
        auth = require_auth()
        if auth:
            return auth
        return render_template("employee_form.html", active="Employees")

    @app.post("/employee/new")
    def employee_new_post():
        auth = require_auth()
        if auth:
            return auth

        employees = db["employees"]
        recs = db["recommendations"]

        payload = _employee_payload_from_form(request)
        if payload["errors"]:
            for e in payload["errors"]:
                flash(e, "warning")
            return redirect(url_for("employee_new"))

        extracted = extract_skills_from_upload(
            request.files.get("resume"),
            upload_dir=app.config["UPLOAD_DIR"],
        )
        if extracted:
            merged = {s.strip() for s in (payload["employee"]["skills"] + extracted) if s.strip()}
            payload["employee"]["skills"] = sorted(merged, key=lambda s: s.lower())

        now = datetime.now(timezone.utc)
        employee = payload["employee"]
        employee["created_at"] = now
        employee["status"] = "Pending"

        employees.replace_one({"employee_id": employee["employee_id"]}, employee, upsert=True)

        pred = predict_roles(db, employee)
        recommendation = {
            "employee_id": employee["employee_id"],
            "recommended_role": pred["top_role"]["role"],
            "confidence": pred["top_role"]["confidence"],
            "alternatives": pred["alternatives"],
            "status": "Pending",
            "created_at": now,
        }
        recs.insert_one(recommendation)

        employees.update_one(
            {"employee_id": employee["employee_id"]},
            {"$set": {"status": "Matched"}},
        )

        return redirect(url_for("recommendation", employee_id=employee["employee_id"]))

    @app.get("/recommend/<employee_id>")
    def recommendation(employee_id: str):
        auth = require_auth()
        if auth:
            return auth

        employees = db["employees"]
        recs = db["recommendations"]

        employee = employees.find_one({"employee_id": employee_id}, {"_id": 0})
        rec = (
            recs.find({"employee_id": employee_id}, {"_id": 0})
            .sort("created_at", -1)
            .limit(1)
        )
        rec = list(rec)
        rec = rec[0] if rec else None

        if not employee or not rec:
            flash("No recommendation found for that employee.", "warning")
            return redirect(url_for("dashboard"))

        return render_template(
            "recommendation.html",
            active="Recommendations",
            employee=employee,
            rec=rec,
        )

    @app.post("/recommend/<employee_id>/action")
    def recommendation_action(employee_id: str):
        auth = require_auth()
        if auth:
            return auth

        action = request.form.get("action") or ""
        recs = db["recommendations"]
        employees = db["employees"]

        if action == "approve":
            recs.update_many(
                {"employee_id": employee_id},
                {"$set": {"status": "Reviewed"}},
            )
            employees.update_one({"employee_id": employee_id}, {"$set": {"status": "Reviewed"}})
            flash("Recommendation approved.", "success")
        elif action == "request_info":
            recs.update_many(
                {"employee_id": employee_id},
                {"$set": {"status": "Pending"}},
            )
            employees.update_one({"employee_id": employee_id}, {"$set": {"status": "Pending"}})
            flash("Requested more information.", "warning")
        else:
            flash("Action recorded.", "success")

        return redirect(url_for("recommendation", employee_id=employee_id))

    @app.get("/feedback")
    def feedback():
        auth = require_auth()
        if auth:
            return auth

        employees = db["employees"]
        recs = db["recommendations"]
        feedback_col = db["feedback"]

        employee_map = {e["employee_id"]: e for e in employees.find({}, {"_id": 0})}
        rows = []
        for r in recs.find({}, {"_id": 0}).sort("created_at", -1).limit(50):
            e = employee_map.get(r["employee_id"], {})
            f = feedback_col.find_one({"employee_id": r["employee_id"]}, {"_id": 0}) or {}
            assigned = f.get("actual_role") or "—"
            match = (
                "Yes"
                if f.get("actual_role") and f.get("actual_role") == r.get("recommended_role")
                else ("No" if f.get("actual_role") else "—")
            )
            rows.append(
                {
                    "name": e.get("full_name", "—"),
                    "recommended_role": r.get("recommended_role", "—"),
                    "assigned_role": assigned,
                    "match": match,
                    "performance_after": f.get("performance_after", "—"),
                    "feedback_date": _fmt_dt(f.get("created_at")),
                    "employee_id": r["employee_id"],
                }
            )

        return render_template("feedback.html", active="Feedback", rows=rows)

    @app.post("/feedback")
    def feedback_post():
        auth = require_auth()
        if auth:
            return auth

        feedback_col = db["feedback"]
        recs = db["recommendations"]

        employee_id = (request.form.get("employee_id") or "").strip()
        actual_role = (request.form.get("actual_role") or "").strip()
        performance_after = (request.form.get("performance_after") or "").strip()

        latest = (
            recs.find({"employee_id": employee_id}, {"_id": 0})
            .sort("created_at", -1)
            .limit(1)
        )
        latest = list(latest)
        latest = latest[0] if latest else None

        if not employee_id or not actual_role or not latest:
            flash("Please provide an Employee ID with an existing recommendation and an assigned role.", "warning")
            return redirect(url_for("feedback"))

        feedback_col.insert_one(
            {
                "employee_id": employee_id,
                "recommended_role": latest.get("recommended_role"),
                "actual_role": actual_role,
                "performance_after": performance_after or None,
                "created_at": datetime.now(timezone.utc),
            }
        )

        flash("Feedback submitted. Training data updated.", "success")
        return redirect(url_for("feedback"))

    @app.get("/settings")
    def settings():
        auth = require_auth()
        if auth:
            return auth
        return render_template("settings.html", active="Settings")

    return app


def _fmt_dt(dt):
    if not dt:
        return "—"
    try:
        if isinstance(dt, str):
            return dt
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return "—"


def _employee_payload_from_form(req):
    errors = []

    full_name = (req.form.get("full_name") or "").strip()
    employee_id = (req.form.get("employee_id") or "").strip()
    department = (req.form.get("department") or "").strip()

    years = (req.form.get("years_experience") or "").strip()
    perf_level = (req.form.get("performance_level") or "").strip()
    appraisal = (req.form.get("last_appraisal_score") or "").strip()

    role_type = (req.form.get("preferred_role_type") or "").strip()
    relocation = (req.form.get("open_to_relocation") or "").strip()
    work_mode = (req.form.get("preferred_work_mode") or "").strip()

    skills_raw = (req.form.get("skills") or "").strip()
    skills = [s.strip() for s in skills_raw.split(",") if s.strip()]

    if not full_name:
        errors.append("Full Name is required.")
    if not employee_id:
        errors.append("Employee ID is required.")
    if not department:
        errors.append("Department is required.")

    try:
        years_i = int(years)
        if years_i < 0 or years_i > 60:
            raise ValueError()
    except Exception:
        errors.append("Years of Experience must be a number between 0 and 60.")
        years_i = 0

    try:
        appraisal_i = int(appraisal)
        if appraisal_i < 0 or appraisal_i > 100:
            raise ValueError()
    except Exception:
        errors.append("Last Appraisal Score must be a number between 0 and 100.")
        appraisal_i = 0

    if relocation not in {"Yes", "No"}:
        errors.append("Open to Relocation must be Yes or No.")

    if len(skills) == 0:
        errors.append("Please add at least one skill.")

    employee = {
        "full_name": full_name,
        "employee_id": employee_id,
        "department": department,
        "years_experience": years_i,
        "skills": skills,
        "performance_level": perf_level,
        "last_appraisal_score": appraisal_i,
        "preferred_role_type": role_type,
        "open_to_relocation": relocation,
        "preferred_work_mode": work_mode,
    }
    return {"employee": employee, "errors": errors}


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))

