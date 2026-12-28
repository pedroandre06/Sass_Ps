from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, Professional, User


def notify(db: Session, clinic_id, title: str, body: str = "", link: str | None = None,
           professional_id=None, roles=("admin", "receptionist")) -> None:
    """Avisa a recepção/administração e, se informado, o profissional envolvido."""
    users = set(db.scalars(select(User.id).where(User.clinic_id == clinic_id, User.active, User.role.in_(roles))))
    if professional_id:
        users.add(db.scalar(select(Professional.user_id).where(Professional.id == professional_id)))
    db.add_all(Notification(clinic_id=clinic_id, user_id=u, title=title, body=body, link=link) for u in users)
