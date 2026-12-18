# Evaluation and testing

## Local commands

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\validate_db.py data\database\deccan_hr.sqlite
.venv\Scripts\python.exe -m py_compile src/hr_assistant/main.py src/hr_assistant/frontend.py src/hr_assistant/agents/graph.py src/hr_assistant/agents/workflow_security.py src/hr_assistant/database/repository.py src/hr_assistant/tools.py
uv lock --check
uv pip check --python .venv\Scripts\python.exe
docker compose config --quiet
docker compose config --services
docker compose config --format json
docker compose build
```

When running tests that exercise the API, disable audit persistence inside the test process so the shipped sample database remains unchanged:

```powershell
$env:RUN_LIVE_RAG_TESTS=''; $env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider']))"
```

Focused role-page and workflow regressions:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; .venv\Scripts\python.exe -c "from hr_assistant.database.repository import HRRepository; HRRepository.audit=lambda *args, **kwargs: None; import pytest; raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/security/test_api_read_pages.py','tests/security/test_frontend_navigation.py','tests/security/test_role_security_fixes.py','tests/security/test_graph_workflow_security.py']))"
```

## Live RAG/model validation

Set `RUN_LIVE_RAG_TESTS=1` only when OpenAI credentials are configured and `api.openai.com` is reachable. Live handbook retrieval uses the existing persistent collection read-only; it does not re-ingest. Do not print answer bodies, employee values, or secrets in test logs. Existing automated tests use synthetic identities and source values.

The Docker build runs a NumPy-to-PyArrow table conversion smoke check before application services start. NumPy 1.26.4 and PyArrow 25.0.1 are pinned together because the reported Docker runtime paired NumPy 1.26.4 with incompatible PyArrow 26.0.1. The offline frontend suite includes the same table conversion regression.

## Latest verified run

See `BUILD_PROGRESS.md` for the dated full-suite, database-validator, compilation, Compose, live-network, and Docker results. Tests marked skipped or blocked are not acceptance passes.

The commands and counts below are historical snapshots from earlier validation runs, not a claim that they are the newest results in the project. A later project handoff reports **15 passed** for the frontend navigation suite and **100 passed** for a focused security/graph run; those counts were not rerun during the documentation update and the focused 100-pass result is not recorded in this file's earlier dated logs. The latest detailed suite output available in `BUILD_PROGRESS.md` should be used with its date, command, and skip status.

Latest environment checks: `uv lock --check` resolved 174 locked packages; `uv pip check --python .venv\Scripts\python.exe` checked 151 installed packages and reported all compatible. NumPy 1.26.4/PyArrow 25.0.1 table conversion passed. See `BUILD_PROGRESS.md` for the complete test result and Docker/loopback blockers.
