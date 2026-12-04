from datetime import datetime, timedelta, timezone

from flask import current_app, render_template, send_from_directory, abort, flash, redirect, url_for
from flask_login import current_user
from sqlalchemy import func, select
from app.extensions import db
from app.models import Course, ContactMessage
from app.routes.public import bp
from app.routes.public.forms import ContactForm
from app.services.notifications import notify_admins

@bp.get("/")
def index():
    courses = db.session.scalars(select(Course).where(Course.published.is_(True)).order_by(Course.created_at.desc()).limit(3)).all()
    return render_template("index.html", courses=courses)

@bp.route("/healthz", methods=["GET", "HEAD"])
def healthz():
    # Sans accès base de données : sert au contrôle de santé de Render.
    return "ok", 200


@bp.get("/a-propos")
def about():
    return render_template("a-propos.html")


MAX_PER_EMAIL_PER_HOUR = 3
MAX_TOTAL_PER_HOUR = 40


@bp.route("/contact", methods=["GET", "POST"])
def contact():
    form = ContactForm()
    if request_is_get():
        if current_user.is_authenticated:
            form.full_name.data = current_user.full_name
            form.email.data = current_user.email
            form.phone.data = current_user.phone
    elif form.validate_on_submit():
        if form.website.data:
            # Robot : on fait comme si tout s'était bien passé, sans rien enregistrer.
            flash("Merci ! Votre message a bien été envoyé.", "success")
            return redirect(url_for("public.contact"))
        since = datetime.now(timezone.utc) - timedelta(hours=1)
        from_email = db.session.scalar(select(func.count(ContactMessage.id)).where(ContactMessage.email == form.email.data, ContactMessage.created_at >= since)) or 0
        total = db.session.scalar(select(func.count(ContactMessage.id)).where(ContactMessage.created_at >= since)) or 0
        if from_email >= MAX_PER_EMAIL_PER_HOUR or total >= MAX_TOTAL_PER_HOUR:
            flash("Vous avez envoyé plusieurs messages récemment. Merci de patienter un peu avant de réessayer.", "warning")
            return render_template("contact.html", form=form), 429
        message = ContactMessage(
            full_name=form.full_name.data, email=form.email.data, phone=form.phone.data or None,
            subject=form.subject.data, message=form.message.data,
            user_id=current_user.id if current_user.is_authenticated else None,
        )
        db.session.add(message)
        db.session.flush()
        notify_admins(f"Nouveau message de {message.full_name}", message.subject, link=url_for("admin.message_detail", message_id=message.id))
        db.session.commit()
        flash("Merci ! Votre message a bien été envoyé. Nous vous répondrons dès que possible.", "success")
        return redirect(url_for("public.contact"))
    return render_template("contact.html", form=form), (400 if form.errors else 200)


def request_is_get():
    from flask import request
    return request.method == "GET"


@bp.get("/formations")
def formations():
    courses = db.session.scalars(select(Course).where(Course.published.is_(True)).order_by(Course.created_at.desc())).all()
    categories = sorted({course.category for course in courses})
    return render_template("formations.html", courses=courses, categories=categories)

@bp.get("/formations/<slug>")
def course_detail(slug):
    course = db.session.scalar(select(Course).where(Course.slug == slug, Course.published.is_(True)))
    if not course: abort(404)
    return render_template("formation-detail.html", course=course)

@bp.get("/css/<path:filename>")
def frontend_css(filename):
    return send_from_directory(current_app.config["FRONTEND_DIR"] / "css", filename)
@bp.get("/js/<path:filename>")
def frontend_js(filename):
    return send_from_directory(current_app.config["FRONTEND_DIR"] / "js", filename)
@bp.get("/images/<path:filename>")
def frontend_images(filename):
    return send_from_directory(current_app.config["FRONTEND_DIR"] / "images", filename)
