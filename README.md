<<<<<<< HEAD
## RoleSync (Prototype)

RoleSync is a clean internal-style HR prototype for AI-powered employee role assignment.

### Requirements

- **Python 3.10+**
- **MongoDB** running locally (default: `mongodb://localhost:27017`)

### Setup

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Optional environment variables:

- `MONGO_URI` (default `mongodb://localhost:27017`)
- `MONGO_DB` (default `rolesync`)
- `FLASK_SECRET_KEY` (default dev key)

### Run

```bash
python app.py
```

Then open `http://127.0.0.1:5000`.

### ML training (feedback loop)

Predictions will work immediately via a heuristic fallback. Once you submit enough feedback rows (8+), you can train the Random Forest model:

```bash
python -m ml.train
```

This writes `ml/model.joblib`, after which predictions will use the trained model.

=======
# Role-Assignment-System
21.4.26
>>>>>>> e616836ca7cb8c3d7f8c7c132badc5bf112f1cdf
