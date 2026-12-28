"""Prontuário: só o autor lê e escreve; outro profissional lê com autorização do autor.

Administradores e recepção não têm acesso ao conteúdo. Toda leitura é auditada e
exige a confirmação recente da senha.
"""
import io
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from xml.sax.saxutils import escape

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate
from sqlalchemy import func, or_, select

from app.core.config import settings
from app.core.deps import RECORDS_COOKIE, Ctx, current, fetch, rate_limit
from app.core.errors import AppError, forbidden, not_found
from app.core.security import make_jwt, read_jwt, verify_password
from app.models import Appointment, Patient, Professional, RecordEntry, RecordGrant, RecordVersion
from app.services.formatting import br_date

router = APIRouter(prefix="/records", tags=["Prontuário"])
KINDS = {"anamnesis": "Anamnese", "evolution": "Evolução", "plan": "Plano de trabalho", "referral": "Encaminhamento",
         "closing": "Encerramento"}


class UnlockIn(BaseModel):
    password: str = Field(max_length=200)


class EntryIn(BaseModel):
    kind: Literal["anamnesis", "evolution", "plan", "referral", "closing"]
    occurred_on: date
    text: str = Field(min_length=1, max_length=50_000)
    restricted: bool = False
    appointment_id: uuid.UUID | None = None


class RevisionIn(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)


class GrantIn(BaseModel):
    grantee_id: uuid.UUID
    reason: str = Field(min_length=5, max_length=500)
    days: int | None = Field(None, ge=1, le=365)


class EliminateIn(BaseModel):
    password: str = Field(max_length=200)


def clinician(ctx: Ctx = Depends(current)) -> Ctx:
    if ctx.role not in ("admin", "psychologist") or not ctx.professional or not ctx.professional.active:
        raise forbidden("O prontuário é acessível apenas ao profissional responsável.")
    return ctx


def unlocked(request: Request, ctx: Ctx = Depends(clinician)) -> Ctx:
    claims = read_jwt(request.cookies.get(RECORDS_COOKIE), "records")
    if not claims or claims["sid"] != str(ctx.session_id):
        raise AppError(403, "records_locked", "Confirme sua senha para abrir o prontuário.")
    return ctx


Clinician, Unlocked = Depends(clinician), Depends(unlocked)


def readable_authors(ctx: Ctx, patient_id) -> set[uuid.UUID]:
    grants = ctx.db.scalars(select(RecordGrant.author_id).where(
        RecordGrant.patient_id == patient_id, RecordGrant.grantee_id == ctx.professional.id, RecordGrant.revoked_at.is_(None),
        or_(RecordGrant.expires_at.is_(None), RecordGrant.expires_at > func.now())))
    return {ctx.professional.id, *grants}


def open_patient(ctx: Ctx, patient_id: uuid.UUID) -> tuple[Patient, set[uuid.UUID]]:
    """Abre para o responsável atual, para quem já registrou atendimentos ou recebeu autorização."""
    patient, authors = fetch(ctx, Patient, patient_id, "Paciente"), readable_authors(ctx, patient_id)
    wrote = ctx.db.scalar(select(RecordEntry.id).where(RecordEntry.patient_id == patient.id,
                                                       RecordEntry.author_id == ctx.professional.id).limit(1))
    if patient.professional_id != ctx.professional.id and len(authors) == 1 and not wrote:
        ctx.audit("record.denied", "patient", patient.id)
        ctx.db.commit()
        raise forbidden("O prontuário é acessível apenas ao profissional responsável.")
    return patient, authors


def _read(ctx: Ctx, entry: RecordEntry, version: int | None = None) -> tuple[str, datetime]:
    row = ctx.db.scalar(select(RecordVersion).where(RecordVersion.entry_id == entry.id,
                                                    RecordVersion.version == (version or entry.version)))
    if not row:
        raise not_found("Versão")
    return ctx.vault.decrypt(row.content, f"record:{row.version}", entry.id), row.created_at


def _write(ctx: Ctx, entry: RecordEntry, text: str) -> None:
    ctx.db.add(RecordVersion(clinic_id=ctx.clinic.id, entry_id=entry.id, version=entry.version,
                             content=ctx.vault.encrypt(text, f"record:{entry.version}", entry.id)))


@router.post("/unlock")
def unlock(body: UnlockIn, response: Response, ctx: Ctx = Clinician):
    rate_limit(f"records:{ctx.user.id}", 10, 15)
    if not verify_password(body.password, ctx.user.password_hash):
        ctx.audit("record.unlock_failed")
        ctx.db.commit()
        raise AppError(422, "invalid_credentials", "Senha incorreta.")
    minutes = settings.records_unlock_minutes
    response.set_cookie(RECORDS_COOKIE, make_jwt("records", minutes, sid=str(ctx.session_id)), max_age=minutes * 60,
                        path="/api/records", httponly=True, samesite="strict", secure=settings.is_production)
    ctx.audit("record.unlocked")
    ctx.db.commit()
    return {"minutes": minutes}


@router.post("/unlock/close")
def lock(response: Response, ctx: Ctx = Clinician):
    response.delete_cookie(RECORDS_COOKIE, path="/api/records")
    return {"ok": True}


@router.get("")
def list_records(ctx: Ctx = Clinician):
    """Prontuários que este profissional pode abrir, inclusive de pacientes já transferidos."""
    me = ctx.professional.id
    own = select(RecordEntry.patient_id).where(RecordEntry.author_id == me)
    shared = select(RecordGrant.patient_id).where(RecordGrant.grantee_id == me, RecordGrant.revoked_at.is_(None),
                                                  or_(RecordGrant.expires_at.is_(None), RecordGrant.expires_at > func.now()))
    shared_ids = set(ctx.db.scalars(shared))
    rows = ctx.db.scalars(select(Patient).where(or_(Patient.professional_id == me, Patient.id.in_(own), Patient.id.in_(shared)))
                          .order_by(Patient.full_name)).all()
    last = dict(ctx.db.execute(select(RecordEntry.patient_id, func.max(RecordEntry.occurred_on)).where(
        RecordEntry.author_id == me).group_by(RecordEntry.patient_id)).all())
    return [{"id": p.id, "name": p.full_name, "status": p.status, "last_entry": last.get(p.id),
             "relation": "responsible" if p.professional_id == me else "shared" if p.id in shared_ids else "former"} for p in rows]


@router.get("/{patient_id}")
def list_entries(patient_id: uuid.UUID, ctx: Ctx = Unlocked):
    patient, authors = open_patient(ctx, patient_id)
    rows = ctx.db.scalars(select(RecordEntry).where(RecordEntry.patient_id == patient.id, RecordEntry.author_id.in_(authors))
                          .order_by(RecordEntry.occurred_on.desc(), RecordEntry.created_at.desc())).all()
    hidden = ctx.db.scalar(select(func.count()).where(RecordEntry.patient_id == patient.id, RecordEntry.author_id.not_in(authors)))
    entries = []
    for e in rows:
        text, saved = _read(ctx, e)
        entries.append({"id": e.id, "kind": e.kind, "restricted": e.restricted, "occurred_on": e.occurred_on, "version": e.version,
                        "text": text, "saved_at": saved.astimezone(ctx.tz), "mine": e.author_id == ctx.professional.id,
                        "author": {"name": e.author.user.name, "crp": e.author.crp}})
    ctx.audit("record.viewed", "patient", patient.id, entries=len(entries))
    ctx.db.commit()
    last = max((e.occurred_on for e in rows if e.author_id == ctx.professional.id), default=None)
    return {"patient": {"id": patient.id, "name": patient.full_name}, "entries": entries, "hidden": hidden,
            "can_write": patient.professional_id == ctx.professional.id,
            "retention_until": last + relativedelta(years=ctx.clinic.retention_years) if last else None}


@router.post("/{patient_id}", status_code=201)
def create_entry(patient_id: uuid.UUID, body: EntryIn, ctx: Ctx = Unlocked):
    patient, _ = open_patient(ctx, patient_id)
    if patient.professional_id != ctx.professional.id:
        raise forbidden("Só o profissional responsável pelo paciente cria novos registros.")
    if body.occurred_on > ctx.today():
        raise AppError(422, "future_date", "A data do registro não pode estar no futuro.")
    if body.appointment_id and fetch(ctx, Appointment, body.appointment_id, "Agendamento").patient_id != patient.id:
        raise not_found("Agendamento")
    entry = RecordEntry(id=uuid.uuid4(), clinic_id=ctx.clinic.id, patient_id=patient.id, author_id=ctx.professional.id, kind=body.kind,
                        occurred_on=body.occurred_on, restricted=body.restricted, appointment_id=body.appointment_id, version=1)
    ctx.db.add(entry)
    ctx.db.flush()
    _write(ctx, entry, body.text)
    ctx.audit("record.created", "patient", patient.id, entry=str(entry.id))
    ctx.db.commit()
    return {"id": entry.id}


def _entry(ctx: Ctx, entry_id: uuid.UUID, lock_row=False) -> RecordEntry:
    entry = ctx.db.get(RecordEntry, entry_id, with_for_update={"of": RecordEntry} if lock_row else None)
    if not entry or entry.author_id not in readable_authors(ctx, entry.patient_id):
        raise not_found("Registro")
    return entry


@router.post("/entries/{entry_id}/revisions")
def revise(entry_id: uuid.UUID, body: RevisionIn, ctx: Ctx = Unlocked):
    entry = _entry(ctx, entry_id, lock_row=True)
    if entry.author_id != ctx.professional.id:
        raise forbidden("Só o autor pode corrigir o registro.")
    entry.version += 1
    _write(ctx, entry, body.text)
    ctx.audit("record.revised", "patient", entry.patient_id, entry=str(entry.id), version=entry.version)
    ctx.db.commit()
    return {"version": entry.version}


@router.get("/entries/{entry_id}/versions")
def versions(entry_id: uuid.UUID, ctx: Ctx = Unlocked):
    entry = _entry(ctx, entry_id)
    out = []
    for n in range(entry.version, 0, -1):
        text, saved = _read(ctx, entry, n)
        out.append({"version": n, "text": text, "saved_at": saved.astimezone(ctx.tz)})
    ctx.audit("record.versions_viewed", "patient", entry.patient_id, entry=str(entry.id))
    ctx.db.commit()
    return out


# ----------------------------------------------- autorizações entre colegas
@router.get("/{patient_id}/grants")
def grants(patient_id: uuid.UUID, ctx: Ctx = Clinician):
    rows = ctx.db.execute(select(RecordGrant, Professional).join(Professional, Professional.id == RecordGrant.grantee_id).where(
        RecordGrant.patient_id == patient_id, RecordGrant.author_id == ctx.professional.id, RecordGrant.revoked_at.is_(None),
        or_(RecordGrant.expires_at.is_(None), RecordGrant.expires_at > func.now()))).all()
    return [{"id": g.id, "name": p.user.name, "crp": p.crp, "reason": g.reason, "expires_at": g.expires_at} for g, p in rows]


@router.post("/{patient_id}/grants", status_code=201)
def grant(patient_id: uuid.UUID, body: GrantIn, ctx: Ctx = Unlocked):
    patient, _ = open_patient(ctx, patient_id)
    other = fetch(ctx, Professional, body.grantee_id, "Profissional")
    if other.id == ctx.professional.id or not other.active:
        raise AppError(422, "invalid_grantee", "Escolha outro profissional ativo da clínica.")
    ctx.db.add(RecordGrant(clinic_id=ctx.clinic.id, patient_id=patient.id, author_id=ctx.professional.id, grantee_id=other.id,
                           reason=body.reason, expires_at=datetime.now(UTC) + timedelta(days=body.days) if body.days else None))
    ctx.audit("record.shared", "patient", patient.id, grantee=str(other.id))
    ctx.db.commit()
    return {"ok": True}


@router.delete("/{patient_id}/grants/{grant_id}")
def revoke(patient_id: uuid.UUID, grant_id: uuid.UUID, ctx: Ctx = Clinician):
    row = fetch(ctx, RecordGrant, grant_id, "Autorização")
    if row.author_id != ctx.professional.id or row.patient_id != patient_id:
        raise not_found("Autorização")
    row.revoked_at = datetime.now(UTC)
    ctx.audit("record.unshared", "patient", patient_id, grantee=str(row.grantee_id))
    ctx.db.commit()
    return {"ok": True}


# ------------------------------------------------------ entrega e eliminação
@router.get("/{patient_id}/export")
def export(patient_id: uuid.UUID, ctx: Ctx = Unlocked):
    """Cópia para o paciente: traz os registros do autor e deixa de fora o material restrito."""
    patient, _ = open_patient(ctx, patient_id)
    rows = ctx.db.scalars(select(RecordEntry).where(
        RecordEntry.patient_id == patient.id, RecordEntry.author_id == ctx.professional.id, RecordEntry.restricted.is_(False))
        .order_by(RecordEntry.occurred_on, RecordEntry.created_at)).all()
    base = dict(fontName="Helvetica", textColor="#17303B")
    title, meta, head, body = (ParagraphStyle("t", **base | {"fontName": "Helvetica-Bold"}, fontSize=17, leading=22),
                               ParagraphStyle("m", **base | {"textColor": "#4A626D"}, fontSize=9.5, leading=13),
                               ParagraphStyle("h", **base | {"fontName": "Helvetica-Bold"}, fontSize=11.5, leading=15, spaceBefore=16, spaceAfter=4),
                               ParagraphStyle("b", **base, fontSize=10.5, leading=15, spaceAfter=6))
    prof = ctx.professional
    story = [Paragraph("Prontuário psicológico", title), Paragraph(f"Paciente: {escape(patient.full_name)}", meta),
             Paragraph(f"Profissional: {escape(prof.user.name)}, CRP {escape(prof.crp)}", meta),
             Paragraph(f"Emitido em {br_date(ctx.today())}. Documento sigiloso.", meta)]
    for e in rows:
        story.append(Paragraph(f"{KINDS[e.kind]}, {br_date(e.occurred_on)}", head))
        story += [Paragraph(escape(p).replace("\n", "<br/>"), body) for p in _read(ctx, e)[0].split("\n\n") if p.strip()]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
                      title="Prontuário psicológico").build(story)
    ctx.audit("record.exported", "patient", patient.id, entries=len(rows))
    ctx.db.commit()
    return Response(out.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="prontuario.pdf"'})


@router.post("/{patient_id}/eliminate")
def eliminate(patient_id: uuid.UUID, body: EliminateIn, ctx: Ctx = Unlocked):
    """Elimina os registros do autor depois de cumprido o prazo de guarda."""
    rate_limit(f"records:{ctx.user.id}", 10, 15)
    if not verify_password(body.password, ctx.user.password_hash):
        raise AppError(422, "invalid_credentials", "Senha incorreta.")
    rows = ctx.db.scalars(select(RecordEntry).where(RecordEntry.patient_id == patient_id,
                                                    RecordEntry.author_id == ctx.professional.id)).all()
    if not rows:
        raise not_found("Registro")
    until = max(e.occurred_on for e in rows) + relativedelta(years=ctx.clinic.retention_years)
    if until > ctx.today():
        raise AppError(409, "retention", f"Estes registros precisam ser guardados até {br_date(until)}.")
    for row in rows:
        ctx.db.delete(row)
    ctx.audit("record.eliminated", "patient", patient_id, entries=len(rows))
    ctx.db.commit()
    return {"eliminated": len(rows)}
