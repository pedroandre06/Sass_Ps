"""Regras de agenda: recorrência, conflitos, horário de atendimento e efeitos no financeiro."""
import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Appointment, AppointmentEvent, Clinic, Patient, Payment, Professional


def to_utc(day: date, hhmm: str, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.fromisoformat(hhmm), tz).astimezone(UTC)


def _nth_weekday(first: date, months: int) -> date:
    """Mesma semana e dia do mês (ex.: 2ª terça). A 5ª semana cai na última do mês."""
    index = first.month - 1 + months
    year, month = first.year + index // 12, index % 12 + 1
    start = date(year, month, 1)
    day = start + timedelta(days=(first.weekday() - start.weekday()) % 7 + 7 * ((first.day - 1) // 7))
    return day if day.month == month else day - timedelta(days=7)


def occurrences(first: date, recurrence: str, count: int) -> list[date]:
    if recurrence == "none":
        return [first]
    if recurrence == "monthly":
        return [_nth_weekday(first, i) for i in range(count)]
    step = 7 if recurrence == "weekly" else 14
    return [first + timedelta(days=step * i) for i in range(count)]


def within_hours(clinic: Clinic, professional: Professional, day: date, start: str, minutes: int) -> bool:
    hours = professional.working_hours or clinic.working_hours or {}
    begin = int(start[:2]) * 60 + int(start[3:])
    to_min = lambda t: int(t[:2]) * 60 + int(t[3:])  # noqa: E731
    return any(to_min(a) <= begin and begin + minutes <= to_min(b) for a, b in hours.get(str(day.weekday()), []))


def find_conflicts(db: Session, professional_id, slots: list[tuple[datetime, datetime]], ignore=()) -> list[datetime]:
    """Devolve o início de cada horário pedido que já está ocupado."""
    if not slots:
        return []
    stmt = select(Appointment.id, Appointment.starts_at, Appointment.ends_at).where(
        Appointment.professional_id == professional_id, Appointment.status != "canceled",
        Appointment.starts_at < max(e for _, e in slots), Appointment.ends_at > min(s for s, _ in slots))
    busy = [(s, e) for i, s, e in db.execute(stmt) if i not in set(ignore)]
    return [s for s, e in slots if any(bs < e and be > s for bs, be in busy)]


def conflict_error(conflicts: list[datetime], tz: ZoneInfo) -> AppError:
    labels = [c.astimezone(tz).strftime("%d/%m/%Y às %H:%M") for c in conflicts]
    message = (f"O profissional já tem sessão em {labels[0]}." if len(labels) == 1
               else f"O profissional já tem sessão em {len(labels)} destas datas.")
    return AppError(409, "schedule_conflict", message, conflicts=labels)


def flush_checked(db: Session) -> None:
    """Grava e deixa o banco confirmar que não há sobreposição, mesmo com pedidos simultâneos."""
    try:
        db.execute(text("set constraints ex_appointments_overlap deferred"))
        db.flush()
        db.execute(text("set constraints ex_appointments_overlap immediate"))
    except IntegrityError as exc:
        db.rollback()
        if "ex_appointments_overlap" in str(exc.orig):
            raise AppError(409, "schedule_conflict", "Este horário acabou de ser ocupado. Escolha outro.") from exc
        raise


def log_event(db: Session, appt: Appointment, kind: str, user_id=None, **data) -> None:
    db.add(AppointmentEvent(clinic_id=appt.clinic_id, appointment_id=appt.id, kind=kind, data=data, user_id=user_id))


def create(db: Session, clinic: Clinic, patient: Patient, professional: Professional, *, day: date, start: str,
           duration: int, modality: str, price_cents: int, meeting_url=None, notes=None, recurrence="none",
           count=1, skip_conflicts=False, force_hours=False, user_id=None) -> list[Appointment]:
    tz = ZoneInfo(clinic.timezone)
    if patient.status != "active":
        raise AppError(422, "patient_inactive", "Reative o paciente antes de agendar.")
    if not professional.active:
        raise AppError(422, "professional_inactive", "Este profissional está inativo.")
    if not force_hours and not within_hours(clinic, professional, day, start, duration):
        raise AppError(422, "outside_hours", "O horário está fora do período de atendimento do profissional.")
    slots = [(s := to_utc(d, start, tz), s + timedelta(minutes=duration)) for d in occurrences(day, recurrence, count)]
    conflicts = find_conflicts(db, professional.id, slots)
    if conflicts and not (skip_conflicts and len(conflicts) < len(slots)):
        raise conflict_error(conflicts, tz)
    series = uuid.uuid4() if recurrence != "none" else None
    created = []
    for begin, end in slots:
        if begin in conflicts:
            continue
        appt = Appointment(id=uuid.uuid4(), clinic_id=clinic.id, patient=patient, professional=professional,
                           starts_at=begin, ends_at=end, modality=modality, meeting_url=meeting_url,
                           price_cents=price_cents, notes=notes, series_id=series, status="scheduled")
        appt.payment = Payment(clinic_id=clinic.id, patient_id=patient.id, professional_id=professional.id,
                               amount_cents=price_cents, due_date=begin.astimezone(tz).date(), status="pending")
        db.add(appt)
        created.append(appt)
    flush_checked(db)
    for appt in created:
        log_event(db, appt, "created", user_id, starts_at=appt.starts_at.isoformat())
    return created


def series_from(db: Session, appt: Appointment, scope: str) -> list[Appointment]:
    if scope != "following" or not appt.series_id:
        return [appt]
    return list(db.scalars(select(Appointment).where(
        Appointment.series_id == appt.series_id, Appointment.starts_at >= appt.starts_at,
        Appointment.status == "scheduled").order_by(Appointment.starts_at)))


def reschedule(db: Session, clinic: Clinic, appt: Appointment, *, day: date, start: str, duration: int | None = None,
               scope="one", force_hours=False, user_id=None) -> list[Appointment]:
    if appt.status != "scheduled":
        raise AppError(422, "not_scheduled", "Só é possível reagendar sessões que ainda estão agendadas.")
    tz = ZoneInfo(clinic.timezone)
    minutes = duration or int((appt.ends_at - appt.starts_at).total_seconds() // 60)
    if not force_hours and not within_hours(clinic, appt.professional, day, start, minutes):
        raise AppError(422, "outside_hours", "O horário está fora do período de atendimento do profissional.")
    targets = series_from(db, appt, scope)
    shift = day - appt.starts_at.astimezone(tz).date()
    slots = [(s := to_utc(a.starts_at.astimezone(tz).date() + shift, start, tz), s + timedelta(minutes=minutes))
             for a in targets]
    conflicts = find_conflicts(db, appt.professional_id, slots, ignore=[a.id for a in targets])
    if conflicts:
        raise conflict_error(conflicts, tz)
    for target, (begin, end) in zip(targets, slots, strict=True):
        log_event(db, target, "rescheduled", user_id, before=target.starts_at.isoformat(), after=begin.isoformat())
        target.starts_at, target.ends_at, target.google_dirty = begin, end, True
        if target.payment.status == "pending":
            target.payment.due_date = begin.astimezone(tz).date()
    flush_checked(db)
    return targets


def cancel(db: Session, appt: Appointment, *, reason: str | None, by: str, scope="one", user_id=None) -> list[Appointment]:
    if appt.status != "scheduled":
        raise AppError(422, "not_scheduled", "Só é possível cancelar sessões que ainda estão agendadas.")
    targets = series_from(db, appt, scope)
    for target in targets:
        target.status, target.canceled_at, target.canceled_by = "canceled", datetime.now(UTC), by
        target.cancel_reason, target.google_dirty = reason, True
        if target.payment.status == "pending":
            target.payment.status = "canceled"
        log_event(db, target, "canceled", user_id, reason=reason, by=by)
    return targets


def set_status(db: Session, clinic: Clinic, appt: Appointment, status: str, user_id=None) -> None:
    if status == appt.status:
        return
    if status in ("completed", "no_show") and appt.starts_at > datetime.now(UTC):
        raise AppError(422, "future_session", "A sessão ainda não aconteceu.")
    charge = status in ("scheduled", "completed") or clinic.charge_no_show
    if appt.payment.status in ("pending", "canceled"):
        appt.payment.status = "pending" if charge else "canceled"
    if appt.status == "canceled":
        appt.canceled_at = appt.canceled_by = appt.cancel_reason = None
    appt.status, appt.google_dirty = status, True
    flush_checked(db)
    log_event(db, appt, status, user_id)
