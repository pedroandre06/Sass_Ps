import logging
import time
import uuid

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import (
    appointments, auth, billing, clinic, dashboard, finance, patients, portal, records, reminders, reports, team, webhooks,
)
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.logging import setup_logging

setup_logging()
log = logging.getLogger("alento.api")
docs = None if settings.is_production else "/api/docs"
app = FastAPI(title=settings.app_name, docs_url=docs, redoc_url=None, openapi_url=docs and "/api/openapi.json")

api = APIRouter(prefix="/api")
for module in (auth.router, patients.router, appointments.router, appointments.requests_router, finance.router, team.router,
               clinic.router, reminders.router, dashboard.router, reports.router, records.router, portal.router, billing.router,
               billing.platform, webhooks.router):
    api.include_router(module)


@api.get("/health", include_in_schema=False)
def health():
    with SessionLocal() as db:
        db.execute(text("select 1"))
    return {"status": "ok"}


app.include_router(api)


@app.exception_handler(AppError)
def app_error(_: Request, exc: AppError):
    return JSONResponse({"code": exc.code, "message": exc.message, **exc.extra}, exc.status)


FIELD_MESSAGES = {"missing": "Campo obrigatório.", "string_too_short": "Preencha este campo.", "string_too_long": "Texto longo demais.",
                  "date_from_datetime_parsing": "Data inválida.", "date_parsing": "Data inválida.", "uuid_parsing": "Escolha uma opção."}


@app.exception_handler(RequestValidationError)
def validation_error(_: Request, exc: RequestValidationError):
    fields = {}
    for err in exc.errors():
        name = ".".join(str(p) for p in err["loc"][1:]) or "body"
        if err["type"] == "value_error":
            message = "E-mail inválido." if "email" in err["msg"] else err["msg"].removeprefix("Value error, ")
        else:
            message = FIELD_MESSAGES.get(err["type"], "Valor inválido.")
        fields.setdefault(name, message)
    first = next(iter(fields.values()))
    return JSONResponse({"code": "validation", "message": first if len(fields) == 1 else "Confira os campos destacados.", "fields": fields}, 422)


@app.middleware("http")
async def guard(request: Request, call_next):
    started, request_id, path = time.perf_counter(), uuid.uuid4().hex[:12], request.url.path
    # Um site externo não consegue enviar este cabeçalho sem CORS, que não é liberado.
    unsafe = request.method not in ("GET", "HEAD", "OPTIONS")
    if unsafe and not path.startswith("/api/webhooks/") and request.headers.get("x-requested-with") != "alento":
        return JSONResponse({"code": "csrf", "message": "Requisição recusada."}, 403)
    if int(request.headers.get("content-length") or 0) > 1_000_000:
        return JSONResponse({"code": "too_large", "message": "Conteúdo grande demais."}, 413)
    try:
        response = await call_next(request)
    except Exception:
        log.exception("erro interno", extra={"data": {"request_id": request_id, "path": path}})
        response = JSONResponse({"code": "internal", "message": f"Algo falhou do nosso lado. Código: {request_id}"}, 500)
    response.headers.update({"X-Request-ID": request_id, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
    log.info("request", extra={"data": {"request_id": request_id, "method": request.method, "path": path, "status": response.status_code,
                                        "ms": round((time.perf_counter() - started) * 1000)}})
    return response
