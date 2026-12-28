"""Lembretes automáticos: gera a fila, confere consentimento e envia."""
import hashlib
import logging
import re
import smtplib
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import clinic_session, system_session
from app.core.deps import subscription_state
from app.core.errors import AppError
from app.models import Appointment, Clinic, Patient, Payment, ReminderMessage, ReminderRule, Subscription
from app.services import http
from app.services.formatting import MODALITY, br_date, brl
from app.services.integrations import is_ready, load_config
from app.services.mail import MailNotConfigured, send_email
from app.services.notify import notify

log = logging.getLogger("alento.reminders")
GRACE = timedelta(hours=2)
MAX_ATTEMPTS = 4

SESSION_TEXT = ("Olá, [Nome do paciente]!\n\nPassando para lembrar que você possui uma sessão agendada para [Quando], "
                "às [Horário].\n\nData: [Data]\nModalidade: [Modalidade]\n\nAté lá!")
TODAY_TEXT = ("Olá, [Nome do paciente]!\n\nSua sessão está agendada para [Quando], às [Horário].\n\n"
              "Estamos aguardando você!")
PAYMENT_TEXT = ("Olá, [Nome do paciente]!\n\nIdentificamos que existe um pagamento pendente referente à sua sessão "
                "do dia [Data].\n\nValor: [Valor].\n\nCaso já tenha realizado o pagamento, desconsidere esta mensagem.")
VARIABLES = ["Nome do paciente", "Quando", "Horário", "Data", "Modalidade", "Profissional", "Consultório", "Valor", "Link"]
SUBJECTS = {"payment": "Lembrete de pagamento"}


def default_rules(clinic_id) -> list[ReminderRule]:
    both = ["whatsapp", "email"]
    return [
        ReminderRule(clinic_id=clinic_id, kind="before_long", enabled=True, channels=both, minutes_before=1440, template=SESSION_TEXT),
        ReminderRule(clinic_id=clinic_id, kind="before_short", enabled=False, channels=both, minutes_before=120, template=TODAY_TEXT),
        ReminderRule(clinic_id=clinic_id, kind="same_day", enabled=False, channels=both, send_time="08:00", template=TODAY_TEXT),
        ReminderRule(clinic_id=clinic_id, kind="payment", enabled=False, channels=both, send_time="10:00", days_after=1,
                     repeat_days=7, max_sends=2, template=PAYMENT_TEXT),
    ]


# ------------------------------------------------------------------ texto
def used_variables(template: str) -> list[str]:
    seen = []
    for name in re.findall(r"\[([^\[\]]+)\]", template):
        if name not in VARIABLES:
            raise AppError(422, "unknown_variable", f"A variável [{name}] não existe.")
        if name not in seen:
            seen.append(name)
    return seen


def variable_values(clinic: Clinic, appt: Appointment, today: date) -> dict[str, str]:
    local = appt.starts_at.astimezone(ZoneInfo(clinic.timezone))
    delta = (local.date() - today).days
    return {
        "Nome do paciente": appt.patient.full_name.split()[0],
        "Quando": {0: "hoje", 1: "amanhã"}.get(delta, f"o dia {local.strftime('%d/%m')}"),
        "Horário": local.strftime("%H:%M"), "Data": br_date(local), "Modalidade": MODALITY[appt.modality],
        "Profissional": appt.professional.user.name, "Consultório": clinic.name,
        "Valor": brl(appt.payment.amount_cents), "Link": appt.meeting_url or "-",
    }


def render(template: str, values: dict[str, str]) -> str:
    return re.sub(r"\[([^\[\]]+)\]", lambda m: values.get(m[1], m[0]), template)


def meta_template(rule: ReminderRule) -> tuple[str, str]:
    """Nome e texto no formato da Meta. O nome muda junto com o texto, que passa por nova aprovação."""
    order = used_variables(rule.template)
    body = re.sub(r"\[([^\[\]]+)\]", lambda m: "{{%d}}" % (order.index(m[1]) + 1), rule.template)
    digest = hashlib.sha256(body.encode()).hexdigest()[:8]
    return f"lembrete_{rule.kind}_{digest}", body


# -------------------------------------------------------------------- fila
def _targets(db: Session, clinic: Clinic, rule: ReminderRule, now: datetime):
    """Devolve (sessão, chave única, validade) para o que deve sair agora."""
    tz = ZoneInfo(clinic.timezone)
    local, today = now.astimezone(tz), now.astimezone(tz).date()
    if rule.kind in ("before_long", "before_short"):
        lead = timedelta(minutes=rule.minutes_before)
        grace = min(GRACE, lead / 2)
        stmt = select(Appointment).where(Appointment.clinic_id == clinic.id, Appointment.status == "scheduled",
                                         Appointment.starts_at <= now + lead, Appointment.starts_at > now + lead - grace)
        for appt in db.scalars(stmt):
            yield appt, f"{rule.kind}:{appt.id}:{appt.starts_at.timestamp():.0f}", appt.starts_at - lead + grace
        return
    send_at = datetime.combine(today, time.fromisoformat(rule.send_time), tz)
    if not send_at <= local < send_at + GRACE:
        return
    if rule.kind == "same_day":
        end = datetime.combine(today + timedelta(days=1), time(), tz)
        stmt = select(Appointment).where(Appointment.clinic_id == clinic.id, Appointment.status == "scheduled",
                                         Appointment.starts_at > now, Appointment.starts_at < end)
        for appt in db.scalars(stmt):
            yield appt, f"same_day:{appt.id}:{appt.starts_at.timestamp():.0f}", min(appt.starts_at, send_at + GRACE)
        return
    # Cobrança só de sessão já marcada como realizada (ou falta cobrada).
    stmt = select(Payment).where(Payment.clinic_id == clinic.id, Payment.status == "pending", Payment.amount_cents > 0,
                                 Payment.due_date <= today - timedelta(days=rule.days_after))
    for payment in db.scalars(stmt):
        elapsed = (today - payment.due_date).days - rule.days_after
        number, rest = divmod(elapsed, rule.repeat_days or 7)
        if rest == 0 and number < rule.max_sends and payment.appointment.status in ("completed", "no_show"):
            yield payment.appointment, f"payment:{payment.id}:{number}", send_at + GRACE


def allowed(patient: Patient, channel: str) -> bool:
    if not patient.notifications_enabled or patient.status != "active":
        return False
    return (patient.whatsapp_consent and bool(patient.whatsapp)) if channel == "whatsapp" else \
           (patient.email_consent and bool(patient.email))


def channel_ready(db: Session, clinic: Clinic, rule: ReminderRule, channel: str) -> bool:
    """Canal sem configuração não entra na fila: a tela de lembretes já mostra o que falta."""
    if channel == "email":
        return bool(settings.smtp_host)
    return (is_ready(load_config(db, clinic, "whatsapp"), "whatsapp") and rule.whatsapp_status == "APPROVED"
            and rule.whatsapp_template == meta_template(rule)[0])


def enqueue_clinic(db: Session, clinic: Clinic, now: datetime) -> int:
    today, total = now.astimezone(ZoneInfo(clinic.timezone)).date(), 0
    rules = db.scalars(select(ReminderRule).where(ReminderRule.clinic_id == clinic.id, ReminderRule.enabled)).all()
    for rule in rules:
        order = used_variables(rule.template)
        channels = [c for c in rule.channels if channel_ready(db, clinic, rule, c)]
        for appt, key, expires in _targets(db, clinic, rule, now):
            values = variable_values(clinic, appt, today)
            for channel in channels:
                if not allowed(appt.patient, channel):
                    continue
                done = db.scalar(insert(ReminderMessage).values(
                    clinic_id=clinic.id, patient_id=appt.patient_id, appointment_id=appt.id, kind=rule.kind,
                    channel=channel, dedupe_key=f"{key}:{channel}", body=render(rule.template, values),
                    params=[values[v] for v in order], status="queued", next_attempt_at=now, expires_at=expires,
                ).on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(ReminderMessage.id))
                total += done is not None
    db.commit()
    return total


def enqueue_due(now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    with system_session() as db:
        subs = db.scalars(select(Subscription)).all()
        ids = [s.clinic_id for s in subs if "reminders" in s.plan.features and subscription_state(s, now) != "blocked"]
    total = 0
    for clinic_id in ids:
        with clinic_session(clinic_id) as db:
            clinic = db.get(Clinic, clinic_id)
            if clinic.suspended:
                continue
            try:
                total += enqueue_clinic(db, clinic, now)
            except Exception:  # uma clínica com problema não para as outras
                log.exception("falha ao gerar lembretes", extra={"data": {"clinic_id": clinic_id}})
    return total


# ------------------------------------------------------------------- envio
class PermanentError(Exception):
    pass


def _still_valid(msg: ReminderMessage, appt: Appointment, patient: Patient) -> str | None:
    if not allowed(patient, msg.channel):
        return "O paciente não autoriza mais este canal."
    if msg.kind == "payment":
        return None if appt.payment.status == "pending" else "O pagamento já foi resolvido."
    if appt.status != "scheduled" or f":{appt.starts_at.timestamp():.0f}:" not in msg.dedupe_key:
        return "A sessão foi alterada ou cancelada."
    return None


def _send_whatsapp(db: Session, clinic: Clinic, msg: ReminderMessage, patient: Patient) -> str | None:
    config = load_config(db, clinic, "whatsapp")
    if not is_ready(config, "whatsapp"):
        raise PermanentError("O WhatsApp ainda não foi configurado em Configurações > Integrações.")
    rule = db.scalar(select(ReminderRule).where(ReminderRule.clinic_id == clinic.id, ReminderRule.kind == msg.kind))
    name, _ = meta_template(rule)
    if rule.whatsapp_template != name or rule.whatsapp_status != "APPROVED":
        raise PermanentError("O modelo desta mensagem ainda não foi aprovado pela Meta.")
    payload = {"messaging_product": "whatsapp", "to": patient.whatsapp, "type": "template",
               "template": {"name": name, "language": {"code": "pt_BR"}, "components": [
                   {"type": "body", "parameters": [{"type": "text", "text": p} for p in msg.params or []]}]}}
    with http.client() as client:
        res = client.post(f"https://graph.facebook.com/{settings.whatsapp_api_version}/{config['phone_number_id']}/messages",
                          json=payload, headers={"Authorization": f"Bearer {config['access_token']}"})
    if res.status_code == 429 or res.status_code >= 500:
        raise ConnectionError(f"WhatsApp indisponível ({res.status_code}).")
    if res.status_code >= 400:
        detail = res.json().get("error", {}).get("message", "") if "json" in res.headers.get("content-type", "") else ""
        raise PermanentError(f"O WhatsApp recusou o envio: {detail[:300]}")
    return res.json()["messages"][0]["id"]


def deliver(message_id, clinic_id) -> None:
    now = datetime.now(UTC)
    with clinic_session(clinic_id) as db:
        clinic, msg = db.get(Clinic, clinic_id), db.get(ReminderMessage, message_id)
        appt, patient = db.get(Appointment, msg.appointment_id), db.get(Patient, msg.patient_id)
        reason = "O horário de envio passou." if msg.expires_at < now else _still_valid(msg, appt, patient)
        if reason:
            msg.status, msg.error = "skipped", reason
            db.commit()
            return
        msg.attempts += 1
        try:
            if msg.channel == "whatsapp":
                msg.provider_id = _send_whatsapp(db, clinic, msg, patient)
            else:
                send_email(patient.email, SUBJECTS.get(msg.kind, "Lembrete da sua sessão"), msg.body,
                           from_name=clinic.name, reply_to=clinic.email)
            msg.status, msg.sent_at, msg.error = "sent", now, None
        except (PermanentError, MailNotConfigured, httpx.ReadTimeout, smtplib.SMTPRecipientsRefused) as exc:
            # Tempo esgotado na leitura pode ter entregado: repetir arriscaria duplicar.
            msg.status, msg.error = "failed", str(exc) or "O provedor não respondeu; confira se a mensagem chegou."
        except (OSError, httpx.HTTPError, smtplib.SMTPException) as exc:
            msg.status = "queued" if msg.attempts < MAX_ATTEMPTS else "failed"
            msg.error = str(exc)[:300] or type(exc).__name__
            msg.next_attempt_at = now + timedelta(minutes=2 ** msg.attempts)
        if msg.status == "failed":
            notify(db, clinic_id, "Um lembrete não foi enviado", f"{patient.full_name}: {msg.error}", "/lembretes",
                   roles=("admin",))
        db.commit()


def send_queued(limit: int = 50) -> int:
    now = datetime.now(UTC)
    with system_session() as db:
        # Processo interrompido no meio do envio: não dá para saber se saiu, então não repete.
        db.execute(update(ReminderMessage).where(ReminderMessage.status == "sending",
                                                 ReminderMessage.next_attempt_at < now - timedelta(minutes=10))
                   .values(status="failed", error="Envio interrompido; confira se a mensagem chegou."))
        rows = db.scalars(select(ReminderMessage).where(
            ReminderMessage.status == "queued", ReminderMessage.next_attempt_at <= now)
            .order_by(ReminderMessage.next_attempt_at).limit(limit).with_for_update(skip_locked=True, of=ReminderMessage)).all()
        batch = [(r.id, r.clinic_id) for r in rows]
        for row in rows:
            row.status, row.next_attempt_at = "sending", now
        db.commit()
    for message_id, clinic_id in batch:
        try:
            deliver(message_id, clinic_id)
        except Exception:
            log.exception("falha inesperada no envio", extra={"data": {"message_id": message_id}})
    return len(batch)


# ------------------------------------------------------- aprovação na Meta
def submit_whatsapp_template(db: Session, clinic: Clinic, rule: ReminderRule) -> None:
    config = load_config(db, clinic, "whatsapp")
    if not is_ready(config, "whatsapp"):
        raise AppError(422, "integration_missing", "Configure o WhatsApp em Configurações > Integrações primeiro.")
    name, body = meta_template(rule)
    today = datetime.now(UTC).date()
    sample = {"Nome do paciente": "Maria", "Quando": "amanhã", "Horário": "14:00", "Data": br_date(today),
              "Modalidade": "Online", "Profissional": "Ana Souza", "Consultório": clinic.name, "Valor": "R$ 150,00",
              "Link": "https://exemplo.com/sala"}
    component = {"type": "BODY", "text": body}
    if order := used_variables(rule.template):
        component["example"] = {"body_text": [[sample[v] for v in order]]}
    base = f"https://graph.facebook.com/{settings.whatsapp_api_version}/{config['waba_id']}/message_templates"
    headers = {"Authorization": f"Bearer {config['access_token']}"}
    try:
        with http.client(headers=headers) as client:
            found = client.get(base, params={"name": name, "fields": "name,status"})
            match = [t for t in found.json().get("data", []) if t["name"] == name] if found.is_success else []
            if match:
                status = match[0]["status"]
            else:
                res = client.post(base, json={"name": name, "language": "pt_BR", "category": "UTILITY",
                                              "components": [component]})
                if not res.is_success:
                    raise AppError(502, "provider_error", "A Meta recusou o modelo: "
                                   + res.json().get("error", {}).get("message", "erro desconhecido")[:300])
                status = res.json().get("status", "PENDING")
    except httpx.HTTPError as exc:
        raise AppError(502, "provider_error", "Não foi possível falar com a Meta. Tente de novo em instantes.") from exc
    rule.whatsapp_template, rule.whatsapp_status = name, status
