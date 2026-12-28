from datetime import date
from zoneinfo import ZoneInfo

from app.models import Appointment, Payment


def payment_status(p: Payment, today: date) -> str:
    if p.status == "pending" and p.amount_cents == 0:
        return "waived"
    return "overdue" if p.status == "pending" and p.due_date < today else p.status


def appointment_view(a: Appointment, tz: ZoneInfo) -> dict:
    """Datas saem no fuso da clínica (ISO com deslocamento), prontas para exibir."""
    return {"id": a.id, "starts_at": a.starts_at.astimezone(tz), "ends_at": a.ends_at.astimezone(tz),
            "duration": int((a.ends_at - a.starts_at).total_seconds() // 60), "modality": a.modality,
            "meeting_url": a.meeting_url, "price_cents": a.price_cents, "status": a.status, "series_id": a.series_id,
            "notes": a.notes, "cancel_reason": a.cancel_reason, "canceled_by": a.canceled_by,
            "canceled_at": a.canceled_at.astimezone(tz) if a.canceled_at else None,
            "patient": {"id": a.patient_id, "name": a.patient.full_name},
            "professional": {"id": a.professional_id, "name": a.professional.user.name, "color": a.professional.color},
            "payment": {"id": a.payment.id, "status": a.payment.status, "amount_cents": a.payment.amount_cents}}


def payment_view(p: Payment, today: date, tz: ZoneInfo) -> dict:
    a = p.appointment
    return {"id": p.id, "appointment_id": p.appointment_id, "patient": {"id": p.patient_id, "name": a.patient.full_name},
            "professional": {"id": p.professional_id, "name": a.professional.user.name},
            "session_at": a.starts_at.astimezone(tz), "session_status": a.status, "due_date": p.due_date,
            "amount_cents": p.amount_cents, "status": payment_status(p, today), "method": p.method, "paid_on": p.paid_on,
            "notes": p.notes, "provider": p.provider}
