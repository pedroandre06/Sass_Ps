import html
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from app.core.config import settings

log = logging.getLogger("alento.mail")


class MailNotConfigured(Exception):
    pass


def send_email(to: str, subject: str, text: str, *, reply_to: str | None = None, from_name: str | None = None,
               button: tuple[str, str] | None = None) -> None:
    if not settings.smtp_host:
        raise MailNotConfigured("O envio de e-mail não está configurado (SMTP_HOST).")
    msg = EmailMessage()
    default_name, address = parseaddr(settings.smtp_from)
    msg["From"] = formataddr((from_name or default_name, address))
    msg["To"], msg["Subject"] = to, " ".join(subject.split())
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text + (f"\n\n{button[0]}: {button[1]}" if button else ""))
    paragraphs = "".join(f'<p style="margin:0 0 14px">{html.escape(p).replace(chr(10), "<br>")}</p>'
                         for p in text.split("\n\n"))
    link = (f'<p style="margin:24px 0"><a href="{html.escape(button[1], quote=True)}" style="background:#1c5d73;color:#fff;'
            f'padding:12px 20px;border-radius:8px;text-decoration:none">{html.escape(button[0])}</a></p>') if button else ""
    msg.add_alternative(f'<div style="font:16px/1.55 system-ui,sans-serif;color:#17303b;max-width:520px;'
                        f'margin:0 auto;padding:24px">{paragraphs}{link}</div>', subtype="html")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_tls:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


def try_send(*args, **kwargs) -> bool:
    """Para e-mails de conta: a falha vira aviso na tela em vez de derrubar a operação."""
    try:
        send_email(*args, **kwargs)
        return True
    except (MailNotConfigured, OSError, smtplib.SMTPException) as exc:
        log.warning("email não enviado: %s", type(exc).__name__)
        return False
