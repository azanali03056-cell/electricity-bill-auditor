"""FastAPI application entry point."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.audit_routes import audit_router
from app.api.extraction_routes import extraction_router
from app.api.review_routes import review_router
from app.api.routes import router
from app.api.upload_routes import upload_router
from app.core.upload_config import UploadSettings
from app.extraction.provider import ExtractionError

settings = UploadSettings.from_env()

app = FastAPI(
    title="Electricity Bill Auditor API",
    version="0.1.0",
    description=(
        "Deterministic bill-audit foundation. Tariff estimation, bill extraction, "
        "and complaint generation are not implemented in this slice."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "X-Upload-Token"],
)


@app.exception_handler(ExtractionError)
async def handle_extraction_error(_request: Request, exc: ExtractionError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


app.include_router(router)
app.include_router(upload_router)
app.include_router(extraction_router)
app.include_router(review_router)
app.include_router(audit_router)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
