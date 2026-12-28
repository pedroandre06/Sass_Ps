import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Response

from app.core.deps import Ctx, require
from app.core.errors import AppError
from app.services import reports

router = APIRouter(prefix="/reports", tags=["Relatórios"])
Reader = Depends(require("admin", "psychologist", feature="reports"))


def _check(start: date, end: date) -> None:
    if not 0 <= (end - start).days <= 1100:
        raise AppError(422, "invalid_range", "Escolha um período de até três anos.")


@router.get("")
def report(start: date, end: date, ctx: Ctx = Reader, professional_id: uuid.UUID | None = None):
    _check(start, end)
    return reports.build(ctx.db, ctx.clinic, start, end, ctx.today(), ctx.own_only or professional_id)


@router.get("/export")
def export(start: date, end: date, format: Literal["pdf", "xlsx"], ctx: Ctx = Reader, professional_id: uuid.UUID | None = None):
    _check(start, end)
    prof = ctx.own_only or professional_id
    data = reports.build(ctx.db, ctx.clinic, start, end, ctx.today(), prof)
    if format == "pdf":
        content, mime = reports.to_pdf(ctx.clinic, data, ctx.today()), "application/pdf"
    else:
        rows = reports.payments_in(ctx.db, ctx.clinic, start, end, prof)
        content = reports.to_xlsx(ctx.clinic, data, rows, ctx.today())
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ctx.audit("report.exported", "report", None, format=format, start=str(start), end=str(end))
    ctx.db.commit()
    return Response(content, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="relatorio-{start}-a-{end}.{format}"'})
