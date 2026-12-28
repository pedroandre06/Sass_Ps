"""Modelo relacional. Valores monetários em centavos; datas/horas em UTC."""
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, LargeBinary,
    MetaData, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID, ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

TS = DateTime(timezone=True)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(column_0_N_label)s", "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s", "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"})


def pk():
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))


def fk(target: str, nullable=False, ondelete="RESTRICT", index=True):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete),
                         nullable=nullable, index=index)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


# --------------------------------------------------------------- plataforma
class Plan(Base):
    __tablename__ = "plans"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text, server_default="")
    price_cents: Mapped[int] = mapped_column(Integer)
    max_professionals: Mapped[int | None] = mapped_column(Integer)
    max_patients: Mapped[int | None] = mapped_column(Integer)
    features: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")
    position: Mapped[int] = mapped_column(Integer, server_default="0")


class Clinic(Base, Timestamps):
    __tablename__ = "clinics"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(160))
    document: Mapped[str | None] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(60), server_default="America/Sao_Paulo")
    data_key: Mapped[str] = mapped_column(Text)
    default_duration: Mapped[int] = mapped_column(Integer, server_default="50")
    default_price_cents: Mapped[int] = mapped_column(Integer, server_default="0")
    working_hours: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    payment_methods: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")
    charge_no_show: Mapped[bool] = mapped_column(Boolean, server_default="false")
    retention_years: Mapped[int] = mapped_column(Integer, server_default="5")
    suspended: Mapped[bool] = mapped_column(Boolean, server_default="false")
    __table_args__ = (
        CheckConstraint("retention_years >= 5", name="retention_min"),
        CheckConstraint("default_duration between 10 and 480", name="duration_range"))


class Subscription(Base, Timestamps):
    __tablename__ = "subscriptions"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clinics.id", ondelete="CASCADE"), unique=True)
    plan_code: Mapped[str] = mapped_column(ForeignKey("plans.code"))
    status: Mapped[str] = mapped_column(String(20))  # trial | active | past_due | canceled
    trial_ends_at: Mapped[datetime | None] = mapped_column(TS)
    current_period_end: Mapped[datetime | None] = mapped_column(TS)
    provider: Mapped[str | None] = mapped_column(String(20))
    external_customer_id: Mapped[str | None] = mapped_column(String(120))
    external_id: Mapped[str | None] = mapped_column(String(120), index=True)
    plan: Mapped[Plan] = relationship(lazy="joined")
    __table_args__ = (CheckConstraint("status in ('trial','active','past_due','canceled')", name="status"),)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    id: Mapped[uuid.UUID] = pk()
    source: Mapped[str] = mapped_column(String(80))
    event_id: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    __table_args__ = (UniqueConstraint("source", "event_id"),)


class RateLimit(Base):
    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(TS, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, server_default="1")


# ------------------------------------------------------------------ usuários
class User(Base, Timestamps):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID | None] = fk("clinics.id", nullable=True, ondelete="CASCADE")
    role: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(20))
    password_hash: Mapped[str | None] = mapped_column(Text)  # vazio até aceitar o convite
    active: Mapped[bool] = mapped_column(Boolean, server_default="true", default=True)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE", use_alter=True, name="fk_users_patient_id_patients"), unique=True)
    totp_secret: Mapped[bytes | None] = mapped_column(LargeBinary)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false", default=False)
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    failed_logins: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    locked_until: Mapped[datetime | None] = mapped_column(TS)
    last_login_at: Mapped[datetime | None] = mapped_column(TS)
    __table_args__ = (
        CheckConstraint("role in ('admin','psychologist','receptionist','patient','platform')", name="role"),
        CheckConstraint("(role = 'patient') = (patient_id is not null)", name="patient_link"),
        CheckConstraint("(role = 'platform') = (clinic_id is null)", name="platform_link"),
        Index("uq_users_staff_email", text("lower(email)"), unique=True, postgresql_where=text("role <> 'patient'")),
        Index("uq_users_patient_email", text("lower(email)"), "clinic_id", unique=True,
              postgresql_where=text("role = 'patient'")))


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE")
    clinic_id: Mapped[uuid.UUID | None] = fk("clinics.id", nullable=True, ondelete="CASCADE")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    previous_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    rotated_at: Mapped[datetime | None] = mapped_column(TS)
    expires_at: Mapped[datetime] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class OneTimeToken(Base):
    __tablename__ = "one_time_tokens"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE")
    clinic_id: Mapped[uuid.UUID | None] = fk("clinics.id", nullable=True, ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(20))  # invite | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(TS)
    used_at: Mapped[datetime | None] = mapped_column(TS)


class Professional(Base, Timestamps):
    __tablename__ = "professionals"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    crp: Mapped[str] = mapped_column(String(20))
    specialty: Mapped[str | None] = mapped_column(String(160))
    working_hours: Mapped[dict | None] = mapped_column(JSONB)  # vazio = usa o da clínica
    color: Mapped[int] = mapped_column(Integer, server_default="0")
    active: Mapped[bool] = mapped_column(Boolean, server_default="true", default=True)
    google_tokens: Mapped[bytes | None] = mapped_column(LargeBinary)
    google_calendar_id: Mapped[str | None] = mapped_column(String(254))
    user: Mapped[User] = relationship(lazy="joined")
    __table_args__ = (UniqueConstraint("clinic_id", "crp"),)


# ----------------------------------------------------------------- pacientes
class Patient(Base, Timestamps):
    __tablename__ = "patients"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    professional_id: Mapped[uuid.UUID] = fk("professionals.id")
    full_name: Mapped[str] = mapped_column(String(160))
    cpf: Mapped[bytes | None] = mapped_column(LargeBinary)
    cpf_index: Mapped[str | None] = mapped_column(String(64))
    birth_date: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(String(20))
    whatsapp: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[bytes | None] = mapped_column(LargeBinary)
    admin_notes: Mapped[bytes | None] = mapped_column(LargeBinary)
    price_cents: Mapped[int] = mapped_column(Integer, server_default="0")
    frequency: Mapped[str] = mapped_column(String(20), server_default="weekly")
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    data_consent: Mapped[bool] = mapped_column(Boolean, server_default="false")
    whatsapp_consent: Mapped[bool] = mapped_column(Boolean, server_default="false")
    email_consent: Mapped[bool] = mapped_column(Boolean, server_default="false")
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    professional: Mapped[Professional] = relationship(lazy="joined")
    __table_args__ = (
        UniqueConstraint("clinic_id", "cpf_index"),
        CheckConstraint("status in ('active','inactive')", name="status"),
        CheckConstraint("frequency in ('weekly','biweekly','monthly','sporadic')", name="frequency"),
        Index("ix_patients_clinic_name", "clinic_id", "full_name"),
        Index("ix_patients_clinic_created", "clinic_id", "created_at"))


class Consent(Base):
    """Histórico imutável das decisões de consentimento."""
    __tablename__ = "consents"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    patient_id: Mapped[uuid.UUID] = fk("patients.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(20))  # data | whatsapp | email
    granted: Mapped[bool] = mapped_column(Boolean)
    source: Mapped[str] = mapped_column(String(30))  # staff | portal | whatsapp
    term_version: Mapped[str] = mapped_column(String(20))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


# -------------------------------------------------------------------- agenda
class Appointment(Base, Timestamps):
    __tablename__ = "appointments"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    patient_id: Mapped[uuid.UUID] = fk("patients.id")
    professional_id: Mapped[uuid.UUID] = fk("professionals.id", index=False)
    starts_at: Mapped[datetime] = mapped_column(TS)
    ends_at: Mapped[datetime] = mapped_column(TS)
    modality: Mapped[str] = mapped_column(String(20))
    meeting_url: Mapped[str | None] = mapped_column(Text)
    price_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), server_default="scheduled", default="scheduled")
    series_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    canceled_at: Mapped[datetime | None] = mapped_column(TS)
    canceled_by: Mapped[str | None] = mapped_column(String(20))  # clinic | patient
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    google_event_id: Mapped[str | None] = mapped_column(String(200))
    google_dirty: Mapped[bool] = mapped_column(Boolean, server_default="true", default=True)
    patient: Mapped[Patient] = relationship(lazy="joined")
    professional: Mapped[Professional] = relationship(lazy="joined")
    payment: Mapped["Payment"] = relationship(back_populates="appointment", lazy="joined", uselist=False)
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="interval"),
        CheckConstraint("status in ('scheduled','completed','canceled','no_show')", name="status"),
        CheckConstraint("modality in ('in_person','online')", name="modality"),
        # Impede no próprio banco duas sessões sobrepostas do mesmo profissional.
        ExcludeConstraint(("professional_id", "="), (text("tstzrange(starts_at, ends_at)"), "&&"),
                          where=text("status <> 'canceled'"), using="gist",
                          name="ex_appointments_overlap", deferrable=True, initially="IMMEDIATE"),
        Index("ix_appointments_clinic_start", "clinic_id", "starts_at"),
        Index("ix_appointments_prof_start", "professional_id", "starts_at"))


class AppointmentEvent(Base):
    """Histórico de criação, reagendamento e mudança de status."""
    __tablename__ = "appointment_events"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    appointment_id: Mapped[uuid.UUID] = fk("appointments.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(20))
    data: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class ChangeRequest(Base):
    """Pedidos de reagendamento e cancelamento feitos no portal."""
    __tablename__ = "change_requests"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    appointment_id: Mapped[uuid.UUID] = fk("appointments.id", ondelete="CASCADE")
    patient_id: Mapped[uuid.UUID] = fk("patients.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(20))  # reschedule | cancel
    preferred_at: Mapped[datetime | None] = mapped_column(TS)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), server_default="pending", default="pending")
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    appointment: Mapped[Appointment] = relationship(lazy="joined")
    __table_args__ = (Index("uq_change_requests_pending", "appointment_id", unique=True,
                            postgresql_where=text("status = 'pending'")),)


# ---------------------------------------------------------------- financeiro
class Payment(Base, Timestamps):
    """Um registro por sessão. "Atrasado" é calculado: pendente com vencimento passado."""
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    appointment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("appointments.id", ondelete="CASCADE"), unique=True)
    patient_id: Mapped[uuid.UUID] = fk("patients.id")
    professional_id: Mapped[uuid.UUID] = fk("professionals.id")
    amount_cents: Mapped[int] = mapped_column(Integer)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), server_default="pending", default="pending")
    method: Mapped[str | None] = mapped_column(String(20))
    paid_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(20))
    external_id: Mapped[str | None] = mapped_column(String(120))
    appointment: Mapped[Appointment] = relationship(back_populates="payment", lazy="joined")
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="amount"),
        CheckConstraint("status in ('pending','paid','canceled','refunded')", name="status"),
        CheckConstraint("status <> 'paid' or paid_on is not null", name="paid_on"),
        CheckConstraint("method is null or method in ('pix','cash','credit_card','debit_card','transfer')", name="method"),
        Index("ix_payments_clinic_status_due", "clinic_id", "status", "due_date"),
        Index("ix_payments_clinic_paid", "clinic_id", "paid_on"))


# ----------------------------------------------------------------- lembretes
class ReminderRule(Base):
    __tablename__ = "reminder_rules"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(20))  # before_long | before_short | same_day | payment
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    channels: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{email}")
    minutes_before: Mapped[int | None] = mapped_column(Integer)
    send_time: Mapped[str | None] = mapped_column(String(5))
    days_after: Mapped[int | None] = mapped_column(Integer)
    repeat_days: Mapped[int | None] = mapped_column(Integer)
    max_sends: Mapped[int] = mapped_column(Integer, server_default="1")
    template: Mapped[str] = mapped_column(Text)
    whatsapp_template: Mapped[str | None] = mapped_column(String(120))
    whatsapp_status: Mapped[str | None] = mapped_column(String(30))
    __table_args__ = (UniqueConstraint("clinic_id", "kind"),)


class ReminderMessage(Base):
    """Fila de envio e histórico. dedupe_key garante que nada sai em dobro."""
    __tablename__ = "reminder_messages"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    patient_id: Mapped[uuid.UUID] = fk("patients.id", ondelete="CASCADE")
    appointment_id: Mapped[uuid.UUID] = fk("appointments.id", ondelete="CASCADE")
    kind: Mapped[str] = mapped_column(String(20))
    channel: Mapped[str] = mapped_column(String(10))
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    body: Mapped[str | None] = mapped_column(Text)
    params: Mapped[list | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), server_default="queued", default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(TS)
    error: Mapped[str | None] = mapped_column(Text)
    provider_id: Mapped[str | None] = mapped_column(String(200), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    patient: Mapped[Patient] = relationship(lazy="joined")
    __table_args__ = (
        CheckConstraint("status in ('queued','sending','sent','delivered','read','failed','skipped')", name="status"),
        Index("ix_reminder_messages_queue", "next_attempt_at", postgresql_where=text("status = 'queued'")),
        Index("ix_reminder_messages_clinic_created", "clinic_id", "created_at"))


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE", index=False)
    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE", index=False)
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, server_default="")
    link: Mapped[str | None] = mapped_column(String(200))
    read_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)


# ---------------------------------------------------------------- prontuário
class RecordEntry(Base):
    __tablename__ = "record_entries"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    patient_id: Mapped[uuid.UUID] = fk("patients.id", index=False)
    author_id: Mapped[uuid.UUID] = fk("professionals.id")
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("appointments.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(20))  # anamnesis | evolution | plan | referral | closing
    # Material restrito (ex.: testes) fica fora do prontuário entregue ao paciente.
    restricted: Mapped[bool] = mapped_column(Boolean, server_default="false")
    occurred_on: Mapped[date] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, server_default="1", default=1)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    author: Mapped[Professional] = relationship(lazy="joined")
    __table_args__ = (Index("ix_record_entries_patient", "patient_id", "occurred_on"),)


class RecordVersion(Base):
    """Cada correção cria uma versão nova; as anteriores continuam guardadas."""
    __tablename__ = "record_versions"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    entry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("record_entries.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    __table_args__ = (UniqueConstraint("entry_id", "version"),)


class RecordGrant(Base):
    """Autorização dada pelo autor para outro profissional ler seus registros."""
    __tablename__ = "record_grants"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE")
    patient_id: Mapped[uuid.UUID] = fk("patients.id", ondelete="CASCADE")
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("professionals.id", ondelete="CASCADE"))
    grantee_id: Mapped[uuid.UUID] = fk("professionals.id", ondelete="CASCADE")
    reason: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


# ---------------------------------------------------- integrações e auditoria
class Integration(Base, Timestamps):
    """Credenciais da clínica (WhatsApp, Mercado Pago, Stripe), cifradas."""
    __tablename__ = "integrations"
    id: Mapped[uuid.UUID] = pk()
    clinic_id: Mapped[uuid.UUID] = fk("clinics.id", ondelete="CASCADE", index=False)
    provider: Mapped[str] = mapped_column(String(20))
    config: Mapped[bytes] = mapped_column(LargeBinary)
    __table_args__ = (UniqueConstraint("clinic_id", "provider"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    user_name: Mapped[str | None] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    ip: Mapped[str | None] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    __table_args__ = (Index("ix_audit_logs_clinic_created", "clinic_id", "created_at"),
                      Index("ix_audit_logs_entity", "entity", "entity_id"))
