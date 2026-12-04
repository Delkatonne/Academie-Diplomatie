"""Création de notifications (l'appelant fait le commit)."""
from sqlalchemy import select

from app.extensions import db
from app.models import Notification, Role, User
from app.services.roles import ROLE_ADMIN


def _safe_link(link):
    """Seuls les chemins internes sont acceptés (pas de lien vers un site externe)."""
    if link and link.startswith("/") and not link.startswith("//") and "\\" not in link:
        return link[:500]
    return None


def notify(user, title, message="", link=None, kind="info"):
    if kind not in ("info", "success", "warning"):
        kind = "info"
    notification = Notification(
        user_id=user.id if hasattr(user, "id") else user,
        title=title[:150],
        message=message or "",
        link=_safe_link(link),
        kind=kind,
    )
    db.session.add(notification)
    return notification


def notify_many(user_ids, title, message="", link=None, kind="info"):
    for user_id in user_ids:
        notify(user_id, title, message, link, kind)
    return len(user_ids)


def notify_admins(title, message="", link=None, kind="info"):
    """Notifie tous les comptes administrateurs actifs."""
    admin_ids = db.session.scalars(
        select(User.id).where(User.is_active.is_(True), User.roles.any(Role.name == ROLE_ADMIN))
    ).all()
    return notify_many(admin_ids, title, message, link, kind)
