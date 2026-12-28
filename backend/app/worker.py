"""Processo em segundo plano: lembretes, Google Calendar e rotinas de retenção.

Pode rodar em mais de uma instância: a fila usa SKIP LOCKED e chaves únicas.
"""
import logging
import signal
import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, text

from app.core.config import settings
from app.core.logging import setup_logging
from app.services import google, reminders

log = logging.getLogger("alento.worker")
stop = threading.Event()


def purge() -> None:
    """Descarta o que não precisa mais ser guardado. Prontuários nunca são apagados por aqui."""
    engine = create_engine(settings.database_owner_url)
    with engine.begin() as db:
        db.execute(text("delete from rate_limits where window_start < now() - interval '1 day'"))
        db.execute(text("delete from one_time_tokens where expires_at < now() - interval '7 days'"))
        db.execute(text("delete from refresh_sessions where expires_at < now() - interval '30 days'"))
        db.execute(text("delete from webhook_events where created_at < now() - interval '90 days'"))
        db.execute(text("delete from notifications where created_at < now() - interval '180 days'"))
        db.execute(text("update reminder_messages set body = null, params = null where body is not null "
                        "and created_at < now() - make_interval(days => :d)"), {"d": settings.message_retention_days})
    engine.dispose()


def tick(last_purge: datetime | None) -> datetime | None:
    now = datetime.now(UTC)
    for name, job in (("enqueue", reminders.enqueue_due), ("send", reminders.send_queued), ("google", google.sync_all)):
        try:
            if done := job():
                log.info(name, extra={"data": {"count": done}})
        except Exception:
            log.exception("falha na tarefa %s", name)
    if last_purge is None or now - last_purge > timedelta(hours=24):
        try:
            purge()
            return now
        except Exception:
            log.exception("falha na retenção")
    return last_purge


def main() -> None:
    setup_logging()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    log.info("worker iniciado")
    last_purge = None
    while not stop.is_set():
        last_purge = tick(last_purge)
        stop.wait(60)


if __name__ == "__main__":
    main()
