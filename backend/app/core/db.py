"""Sessões do banco e isolamento entre clínicas (Row Level Security).

Toda transação começa informando ao PostgreSQL qual clínica está ativa. As
políticas de RLS filtram as tabelas por esse valor; sem ele, nenhuma linha
aparece. Assim, uma consulta que esqueça o filtro não vaza dados.
"""
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


@event.listens_for(SessionLocal, "after_begin")
def _apply_tenant(session, transaction, connection):
    connection.execute(
        text("select set_config('app.clinic_id', :c, true), set_config('app.system', :s, true)"),
        {"c": str(session.info.get("clinic_id") or ""), "s": "on" if session.info.get("system") else ""},
    )


def scope_to_clinic(db: Session, clinic_id) -> None:
    """Restringe a sessão a uma clínica, inclusive a transação já aberta."""
    db.info["clinic_id"], db.info["system"] = clinic_id, False
    if db.in_transaction():
        db.execute(text("select set_config('app.clinic_id', :c, true), set_config('app.system', '', true)"),
                   {"c": str(clinic_id)})


@contextmanager
def system_session():
    """Acesso entre clínicas: login, webhooks, tarefas agendadas e painel da plataforma."""
    db = SessionLocal(info={"system": True})
    try:
        yield db
    finally:
        db.close()


@contextmanager
def clinic_session(clinic_id):
    db = SessionLocal(info={"clinic_id": clinic_id})
    try:
        yield db
    finally:
        db.close()
