"""Admin : messages reçus par le formulaire de contact + notifications envoyées aux apprenants."""
from datetime import datetime, timezone

from flask import abort, flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm
from sqlalchemy import func, or_, select
from wtforms import SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from app.extensions import db
from app.models import ContactMessage, Course, Enrollment, Role, User
from app.routes.admin import bp
from app.routes.admin.views import PER_PAGE, _like
from app.services.notifications import _safe_link, notify, notify_many
from app.services.roles import ROLE_ADMIN, ROLE_STUDENT
from app.services.security import roles_required

MESSAGE_STATUS = {"new": "Nouveau", "read": "Lu", "done": "Traité"}


# ---------------------------------------------------------------------------
# Messages du formulaire de contact
# ---------------------------------------------------------------------------
@bp.get("/messages")
@roles_required(ROLE_ADMIN)
def messages():
    q = request.args.get("q", "").strip()
    status = request.args.get("statut", "")
    page = request.args.get("page", 1, type=int)
    stmt = select(ContactMessage)
    if q:
        like = _like(q)
        stmt = stmt.where(or_(
            ContactMessage.full_name.ilike(like, escape="\\"),
            ContactMessage.email.ilike(like, escape="\\"),
            ContactMessage.subject.ilike(like, escape="\\"),
            ContactMessage.message.ilike(like, escape="\\"),
        ))
    if status in MESSAGE_STATUS:
        stmt = stmt.where(ContactMessage.status == status)
    stmt = stmt.order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc())
    pagination = db.paginate(stmt, page=page, per_page=PER_PAGE, error_out=False)
    return render_template("admin-messages.html", pagination=pagination, q=q, status=status, labels=MESSAGE_STATUS)


@bp.get("/messages/<int:message_id>")
@roles_required(ROLE_ADMIN)
def message_detail(message_id):
    message = db.session.get(ContactMessage, message_id)
    if not message:
        abort(404)
    if message.status == "new":
        message.status = "read"
        db.session.commit()
    return render_template("admin-message-detail.html", message=message, labels=MESSAGE_STATUS)


@bp.post("/messages/<int:message_id>/statut")
@roles_required(ROLE_ADMIN)
def message_status(message_id):
    message = db.session.get(ContactMessage, message_id)
    if not message:
        abort(404)
    new_status = request.form.get("status", "")
    if new_status not in MESSAGE_STATUS:
        flash("Statut invalide.", "warning")
    else:
        message.status = new_status
        message.handled_at = datetime.now(timezone.utc) if new_status == "done" else None
        db.session.commit()
        flash("Statut du message mis à jour.", "success")
    return redirect(url_for("admin.message_detail", message_id=message.id))


@bp.post("/messages/<int:message_id>/supprimer")
@roles_required(ROLE_ADMIN)
def message_delete(message_id):
    message = db.session.get(ContactMessage, message_id)
    if not message:
        abort(404)
    db.session.delete(message)
    db.session.commit()
    flash("Message supprimé.", "info")
    return redirect(url_for("admin.messages"))


# ---------------------------------------------------------------------------
# Annonces : notifications envoyées aux apprenants
# ---------------------------------------------------------------------------
class AnnouncementForm(FlaskForm):
    audience = SelectField("Destinataires", validators=[DataRequired()])
    title = StringField("Titre", validators=[DataRequired("Saisissez un titre."), Length(max=150)])
    message = TextAreaField("Message", validators=[DataRequired("Saisissez un message."), Length(max=2000)])
    link = StringField("Lien (facultatif)", validators=[Optional(), Length(max=500)])
    kind = SelectField("Type", choices=[("info", "Information"), ("success", "Bonne nouvelle"), ("warning", "Important")])


class DirectNotificationForm(FlaskForm):
    title = StringField("Titre", validators=[DataRequired("Saisissez un titre."), Length(max=150)])
    message = TextAreaField("Message", validators=[DataRequired("Saisissez un message."), Length(max=2000)])


def _audience_choices():
    choices = [("all", "Tous les apprenants")]
    courses = db.session.scalars(select(Course).order_by(Course.title)).all()
    choices += [(f"course:{c.id}", f"Inscrits actifs à : {c.title}") for c in courses]
    return choices


def _recipients(audience):
    if audience == "all":
        return db.session.scalars(
            select(User.id).where(User.is_active.is_(True), User.roles.any(Role.name == ROLE_STUDENT))
        ).all()
    if audience.startswith("course:"):
        try:
            course_id = int(audience.split(":", 1)[1])
        except ValueError:
            return []
        return db.session.scalars(
            select(User.id).join(Enrollment, Enrollment.user_id == User.id)
            .where(Enrollment.course_id == course_id, Enrollment.status == "active", User.is_active.is_(True))
        ).all()
    return []


@bp.route("/annonces", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def announcements():
    form = AnnouncementForm()
    form.audience.choices = _audience_choices()
    if form.validate_on_submit():
        link = form.link.data.strip() if form.link.data else None
        if link and not _safe_link(link):
            form.link.errors.append("Le lien doit être une page du site, par exemple /formations.")
        else:
            ids = _recipients(form.audience.data)
            if not ids:
                flash("Aucun destinataire pour ce choix : personne n'a reçu la notification.", "warning")
            else:
                notify_many(ids, form.title.data.strip(), form.message.data.strip(), link, form.kind.data)
                db.session.commit()
                flash(f"Notification envoyée à {len(ids)} personne(s).", "success")
                return redirect(url_for("admin.announcements"))
    return render_template("admin-annonces.html", form=form), (400 if form.errors else 200)


@bp.post("/utilisateurs/<int:user_id>/notifier")
@roles_required(ROLE_ADMIN)
def user_notify(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    form = DirectNotificationForm()
    if form.validate_on_submit():
        notify(user, form.title.data.strip(), form.message.data.strip(), kind="info")
        db.session.commit()
        flash("Notification envoyée.", "success")
    else:
        flash("Veuillez saisir un titre et un message.", "warning")
    return redirect(url_for("admin.user_detail", user_id=user.id))
