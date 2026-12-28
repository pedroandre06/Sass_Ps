"""Indicadores usados pelo dashboard, financeiro e relatórios.

Faturamento segue o regime de caixa: soma do que foi pago, na data do pagamento.
"""
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from app.models import Appointment, Clinic, Patient, Payment


def day_bounds(start: date, end: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Intervalo [início do dia start, início do dia seguinte a end) em UTC."""
    return (datetime.combine(start, time(), tz).astimezone(UTC),
            datetime.combine(end + timedelta(days=1), time(), tz).astimezone(UTC))


def add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def month_end(day: date) -> date:
    return add_months(day, 1) - timedelta(days=1)


def _own(stmt: Select, column, professional_id):
    return stmt.where(column == professional_id) if professional_id else stmt


def sessions(db: Session, clinic: Clinic, start: date, end: date, professional_id=None) -> dict:
    a, b = day_bounds(start, end, ZoneInfo(clinic.timezone))
    stmt = _own(select(Appointment.status, func.count()).where(
        Appointment.clinic_id == clinic.id, Appointment.starts_at >= a, Appointment.starts_at < b),
        Appointment.professional_id, professional_id).group_by(Appointment.status)
    found = dict(db.execute(stmt).all())
    result = {s: found.get(s, 0) for s in ("scheduled", "completed", "canceled", "no_show")}
    base = result["completed"] + result["no_show"]
    result["attendance_rate"] = round(100 * result["completed"] / base, 1) if base else None
    return result


def received(db: Session, clinic: Clinic, start: date, end: date, professional_id=None) -> int:
    stmt = select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
        Payment.clinic_id == clinic.id, Payment.status == "paid", Payment.paid_on.between(start, end))
    return int(db.scalar(_own(stmt, Payment.professional_id, professional_id)))


def open_amounts(db: Session, clinic: Clinic, today: date, professional_id=None) -> dict:
    overdue = Payment.due_date < today
    upto = Payment.due_date <= today
    total = lambda cond: func.coalesce(func.sum(case((cond, Payment.amount_cents), else_=0)), 0)  # noqa: E731
    stmt = select(total(upto), total(overdue), func.count().filter(upto), func.count().filter(overdue),
                  total(~upto)).where(Payment.clinic_id == clinic.id, Payment.status == "pending", Payment.amount_cents > 0)
    row = db.execute(_own(stmt, Payment.professional_id, professional_id)).one()
    return {"due_cents": int(row[0]), "overdue_cents": int(row[1]), "due_count": row[2], "overdue_count": row[3],
            "future_cents": int(row[4])}


def patients(db: Session, clinic: Clinic, start: date, end: date, professional_id=None) -> dict:
    a, b = day_bounds(start, end, ZoneInfo(clinic.timezone))
    stmt = _own(select(func.count(), func.count().filter(Patient.status == "active"),
                       func.count().filter(Patient.created_at >= a, Patient.created_at < b))
                .where(Patient.clinic_id == clinic.id), Patient.professional_id, professional_id)
    total, active, new = db.execute(stmt).one()
    return {"total": total, "active": active, "new": new}


def monthly_series(db: Session, clinic: Clinic, first: date, last: date, professional_id=None) -> list[dict]:
    """Uma linha por mês, do primeiro dia de `first` ao fim do mês de `last`."""
    tz, start, end = clinic.timezone, first.replace(day=1), month_end(last.replace(day=1))
    a, b = day_bounds(start, end, ZoneInfo(tz))
    rows, month = {}, start
    while month <= end:
        rows[month.strftime("%Y-%m")] = {"month": month.strftime("%Y-%m"), "received_cents": 0, "pending_cents": 0,
                                         "completed": 0, "canceled": 0, "no_show": 0, "scheduled": 0, "new_patients": 0}
        month = add_months(month, 1)

    key = func.to_char(Payment.paid_on, "YYYY-MM")
    stmt = select(key, func.sum(Payment.amount_cents)).where(
        Payment.clinic_id == clinic.id, Payment.status == "paid", Payment.paid_on.between(start, end)).group_by(key)
    for m, value in db.execute(_own(stmt, Payment.professional_id, professional_id)):
        rows[m]["received_cents"] = int(value)

    key = func.to_char(Payment.due_date, "YYYY-MM")
    stmt = select(key, func.sum(Payment.amount_cents)).where(
        Payment.clinic_id == clinic.id, Payment.status == "pending", Payment.due_date.between(start, end)).group_by(key)
    for m, value in db.execute(_own(stmt, Payment.professional_id, professional_id)):
        rows[m]["pending_cents"] = int(value)

    key = func.to_char(func.timezone(tz, Appointment.starts_at), "YYYY-MM").label("m")
    stmt = select(key, Appointment.status, func.count()).where(
        Appointment.clinic_id == clinic.id, Appointment.starts_at >= a, Appointment.starts_at < b).group_by("m", Appointment.status)
    for m, status, n in db.execute(_own(stmt, Appointment.professional_id, professional_id)):
        rows[m][status] = n

    key = func.to_char(func.timezone(tz, Patient.created_at), "YYYY-MM").label("m")
    stmt = select(key, func.count()).where(
        Patient.clinic_id == clinic.id, Patient.created_at >= a, Patient.created_at < b).group_by("m")
    for m, n in db.execute(_own(stmt, Patient.professional_id, professional_id)):
        rows[m]["new_patients"] = n
    return list(rows.values())
