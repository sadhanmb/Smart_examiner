# Copilot / AI Agent Instructions for SmartExaminer

This file contains concise, actionable guidance for AI coding agents working on SmartExaminer.
Focus on the files and conventions referenced below to be immediately productive.

## Big picture
- **App type**: Single-process Flask web app in `app.py` that serves both instructor and student UIs.
- **Evaluation engine**: `evaluator.py` implements the scoring pipeline (SBERT, NLI, KeyBERT). It is imported by `app.py` and loads large ML models at import time — expect long startup and heavy RAM/CPU usage.
- **DB**: SQLAlchemy models in `models.py` use PostgreSQL-specific `JSONB` fields. The project expects a Postgres `DATABASE_URL`; `app.py` will raise if `DATABASE_URL` is not set.
- **Migrations**: Alembic migrations live in `migrations/` and are used via Flask-Migrate (`flask db upgrade` / `flask db migrate`).

## Key files and examples
- `app.py`: central Flask app and routes (student/instructor flows). Example: creating a test expects form fields `q_text_{i}` and `q_model_{i}` (see `templates/create_test.html`).
- `models.py`: DB schema and JSONB columns like `Answer.score_json` and `Submission.extra`. Use Postgres for full compatibility.
- `evaluator.py`: heavy ML pipeline; `evaluate_answer(model, student)` returns a dict with keys like `marks_out_of_10`, `similarity`, `coverage`, and `feedback` used by `app.py`.
- `create_instructor.py`: CLI helper to create an instructor user (alternatively, `/_create_instructor/<username>/<password>` route exists for quick setup).
- `quick_test.py`: small harness to run `evaluator.evaluate_answer` locally without database — useful for faster iteration on evaluation logic.

## Developer workflows (commands)
Set environment variables (PowerShell examples):

```powershell
$env:DATABASE_URL = "postgresql://user:pass@host:5432/dbname"
$env:SMARTEXAMINER_SECRET = "change-me"
```

Run the app (development):
```powershell
# runs app.py directly (debug True in file)
python .\app.py
```

Create instructor (CLI):
```powershell
python .\create_instructor.py alice s3cr3t
```

Run evaluator quick checks (no DB required):
```powershell
python .\quick_test.py
```

Run migrations (after setting `DATABASE_URL` and `FLASK_APP`):
```powershell
$env:FLASK_APP = 'app.py'
flask db upgrade
```

Notes: `evaluator.py` loads transformer and sentence-transformers models at import time. For quick local development avoid importing `evaluator` in long-running REPLs, or run `quick_test.py` to test evaluation logic.

## Project-specific conventions & patterns
- Sessions: `session` contains `instructor_logged_in` / `student_logged_in` with `student_id`/`instructor_id` and `student_usn` for identity.
- Test creation: Questions are processed with incremental form field names (`q_text_1`, `q_model_1`, `q_text_2`, ...). When modifying `create_test` UI, keep these names.
- Submissions: A `Submission` is created without `started_at` (timer starts when `/student/start/<test_id>` sets it) — do not assume `started_at` exists until Start is called.
- Scoring contract: `Answer.score_json` stores the evaluator output and is assumed to include `marks_out_of_10` and `feedback`. Changes to `evaluator.py` must preserve those keys or adapt `app.py` usages.
- JSON fields: `extra` and `score_json` are JSONB — migrations use Postgres JSON types. Avoid using SQLite for full feature parity.

## Integration points & external deps
- Heavy ML: `sentence-transformers`, `transformers`, `keybert`, `torch` (see `requirements.txt`). Model files are loaded at runtime by `evaluator.py`.
- Database: PostgreSQL is required for JSONB fields and production use.
- Static UI: templates are in `templates/` and CSS/JS in `static/`. Charts use `Chart.js` from CDN.
- Backup: `smartexaminer_backup.dump` appears to be a DB dump — use for restoring a sample dataset.

## Safety notes and gotchas
- `app.py` raises if `DATABASE_URL` is not set; tests that assume a DB must provide one.
- `evaluator.py` prints and loads models at import time. Running tests or starting the server will trigger model downloads if not cached.
- The app currently runs with `debug=True` in `app.py`'s `__main__` block — be cautious about exposing this in production.

## When editing code, look here first
- If changing scoring or feedback: edit `evaluator.py` and then `app.py` usages where `Answer.score_json` is read.
- If changing DB models: update `models.py`, then add an Alembic migration in `migrations/versions/` and run `flask db upgrade`.
- If changing front-end fields for test creation or submission names, update `templates/create_test.html` and the corresponding form parsing in `app.py` (`q_text_{i}`, `answer_{qid}`).

## If you need to run a small refactor or tests
- Use `quick_test.py` to iterate on evaluation logic without DB.
- For DB-related changes, ensure `DATABASE_URL` points to a local Postgres instance and run migration commands above.

If any section is unclear or you want more examples (e.g., sample `DATABASE_URL` format, migration tips, or lighter-model recommendations), tell me which part to expand. I'll iterate.
