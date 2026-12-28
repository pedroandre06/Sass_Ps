"""Envia a agenda do profissional para o Google Calendar (sentido único)."""
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.crypto import Vault
from app.core.db import clinic_session, system_session
from app.core.deps import subscription_state
from app.models import Appointment, Clinic, Professional, Subscription
from app.services import http

log = logging.getLogger("alento.google")
SCOPE = "https://www.googleapis.com/auth/calendar.events"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def redirect_uri() -> str:
    return f"{settings.app_url}/api/integrations/google/callback"


def consent_url(state: str) -> str:
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": settings.google_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state})


def exchange_code(code: str) -> dict:
    with http.client() as client:
        res = client.post(TOKEN_URL, data={
            "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
            "redirect_uri": redirect_uri(), "grant_type": "authorization_code"})
    res.raise_for_status()
    return {"refresh_token": res.json()["refresh_token"]}


def _event(appt: Appointment) -> dict:
    # Sem nome do paciente: o conteúdo sai do ambiente protegido.
    return {"summary": "Sessão online" if appt.modality == "online" else "Sessão presencial",
            "start": {"dateTime": appt.starts_at.astimezone(UTC).isoformat()},
            "end": {"dateTime": appt.ends_at.astimezone(UTC).isoformat()}, "visibility": "private"}


def _sync(db, clinic: Clinic, prof: Professional, now: datetime) -> int:
    pending = db.scalars(select(Appointment).where(
        Appointment.professional_id == prof.id, Appointment.google_dirty,
        Appointment.starts_at > now - timedelta(days=1)).order_by(Appointment.starts_at).limit(50)).all()
    if not pending:
        return 0
    tokens = Vault(clinic).decrypt(prof.google_tokens, "google", prof.id)
    with http.client() as client:
        res = client.post(TOKEN_URL, data={
            "refresh_token": tokens["refresh_token"], "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret, "grant_type": "refresh_token"})
        if res.status_code == 400:  # acesso revogado na conta Google
            prof.google_tokens = None
            db.commit()
            return 0
        res.raise_for_status()
        client.headers["Authorization"] = f"Bearer {res.json()['access_token']}"
        base = f"https://www.googleapis.com/calendar/v3/calendars/{quote(prof.google_calendar_id or 'primary')}/events"
        for appt in pending:
            # O id do evento é derivado do nosso, então repetir a chamada não duplica.
            event_id = appt.id.hex
            if appt.status == "canceled":
                if appt.google_event_id:
                    res = client.delete(f"{base}/{event_id}")
                    if res.status_code not in (404, 410):
                        res.raise_for_status()
            else:
                res = client.put(f"{base}/{event_id}", json={**_event(appt), "status": "confirmed"})
                if res.status_code == 404:
                    res = client.post(base, json={**_event(appt), "id": event_id})
                res.raise_for_status()
                appt.google_event_id = event_id
            appt.google_dirty = False
            db.commit()
    return len(pending)


def sync_all() -> int:
    if not settings.google_client_id:
        return 0
    now, total = datetime.now(UTC), 0
    with system_session() as db:
        rows = db.execute(select(Professional.id, Subscription).join(
            Subscription, Subscription.clinic_id == Professional.clinic_id).where(Professional.google_tokens.is_not(None))).all()
        targets = [(pid, s.clinic_id) for pid, s in rows
                   if "google_calendar" in s.plan.features and subscription_state(s, now) != "blocked"]
    for prof_id, clinic_id in targets:
        with clinic_session(clinic_id) as db:
            try:
                total += _sync(db, db.get(Clinic, clinic_id), db.get(Professional, prof_id), now)
            except (httpx.HTTPError, KeyError):
                log.warning("falha ao sincronizar agenda", extra={"data": {"professional_id": prof_id}})
    return total
