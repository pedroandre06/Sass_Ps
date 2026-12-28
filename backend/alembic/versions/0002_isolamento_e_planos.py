"""isolamento entre clínicas (RLS), permissões do papel da API e planos

Revision ID: 0002
Revises: 0001
"""
from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import settings

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "subscriptions", "users", "refresh_sessions", "one_time_tokens", "professionals", "patients",
    "consents", "appointments", "appointment_events", "change_requests", "payments", "reminder_rules",
    "reminder_messages", "notifications", "record_entries", "record_versions", "record_grants",
    "integrations", "audit_logs",
]
APPEND_ONLY = ["audit_logs", "consents", "record_versions", "appointment_events"]


def upgrade() -> None:
    app_role = make_url(settings.database_url).username
    op.execute(f'grant usage on schema public to "{app_role}"')
    op.execute(f'grant select, insert, update, delete on all tables in schema public to "{app_role}"')
    op.execute(f'grant usage, select on all sequences in schema public to "{app_role}"')
    op.execute(f'revoke all on alembic_version from "{app_role}"')
    for table in APPEND_ONLY:
        op.execute(f'revoke update, delete on {table} from "{app_role}"')

    system = "current_setting('app.system', true) = 'on'"
    clinic = "nullif(current_setting('app.clinic_id', true), '')::uuid"
    for table, column in [("clinics", "id"), *((t, "clinic_id") for t in TENANT_TABLES)]:
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"create policy tenant on {table} using ({system} or {column} = {clinic}) "
                   f"with check ({system} or {column} = {clinic})")

    # Valores iniciais: ajuste no painel da plataforma antes de vender.
    op.execute("""
        insert into plans (code, name, description, price_cents, max_professionals, max_patients, features, position) values
        ('basico', 'Básico', 'Para quem está começando o consultório.', 4900, 1, 50, '{}', 1),
        ('profissional', 'Profissional', 'Para o consultório com agenda cheia.', 8900, 1, null,
         '{reminders,reports,portal,online_payments,google_calendar}', 2),
        ('clinica', 'Clínica', 'Para equipes que dividem agenda e recepção.', 19900, null, null,
         '{reminders,reports,portal,online_payments,google_calendar,team}', 3)
    """)


def downgrade() -> None:
    for table in ["clinics", *TENANT_TABLES]:
        op.execute(f"drop policy if exists tenant on {table}")
        op.execute(f"alter table {table} disable row level security")
    op.execute("delete from plans")
