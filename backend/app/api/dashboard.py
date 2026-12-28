from datetime import UTC, date, datetime

from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import Ctx, Staff
from app.models import Appointment
from app.services import stats
from app.services.views import appointment_view

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard")
def dashboard(ctx: Ctx = Staff):
    db, clinic, prof, today = ctx.db, ctx.clinic, ctx.own_only, ctx.today()
    start, end = today.replace(day=1), stats.month_end(today)
    base = select(Appointment).where(Appointment.clinic_id == clinic.id)
    if prof:
        base = base.where(Appointment.professional_id == prof)
    a, b = stats.day_bounds(today, today, ctx.tz)
    today_rows = db.scalars(base.where(Appointment.starts_at >= a, Appointment.starts_at < b, Appointment.status != "canceled")
                            .order_by(Appointment.starts_at)).all()
    upcoming = db.scalars(base.where(Appointment.starts_at >= b, Appointment.status == "scheduled")
                          .order_by(Appointment.starts_at).limit(6)).all()
    unmarked = db.scalars(base.where(Appointment.ends_at < datetime.now(UTC), Appointment.status == "scheduled")
                          .order_by(Appointment.starts_at.desc()).limit(20)).all()
    data = {"today": today, "now": datetime.now(ctx.tz),
            "today_sessions": [appointment_view(x, ctx.tz) for x in today_rows],
            "upcoming": [appointment_view(x, ctx.tz) for x in upcoming],
            "unmarked": [appointment_view(x, ctx.tz) for x in unmarked],
            "patients": stats.patients(db, clinic, start, end, prof), "month": stats.sessions(db, clinic, start, end, prof)}
    series = stats.monthly_series(db, clinic, stats.add_months(start, -11), start, prof)
    if ctx.role == "receptionist":  # a recepção registra pagamentos, mas não vê o faturamento
        for row in series:
            row.pop("received_cents"), row.pop("pending_cents")
    else:
        data["finance"] = {"month_cents": stats.received(db, clinic, start, end, prof),
                           "year_cents": stats.received(db, clinic, date(today.year, 1, 1), date(today.year, 12, 31), prof),
                           "open": stats.open_amounts(db, clinic, today, prof)}
    return data | {"series": series}
