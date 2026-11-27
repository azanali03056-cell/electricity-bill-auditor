# Backend

FastAPI + Pydantic backend baseline. See the root `README.md` for setup commands and `SPEC.md` for product boundaries.

Run from this directory after installing `pip install -e ".[dev]"`:

```powershell
python -m pytest
uvicorn app.main:app --reload
```
