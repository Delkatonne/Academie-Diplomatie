from flask import current_app, render_template, send_from_directory, abort
from sqlalchemy import select
from app.extensions import db
from app.models import Course
from app.routes.public import bp

@bp.route("/healthz", methods=["GET", "HEAD"])
def healthz():
    # Sans accès base de données : sert au contrôle de santé de Render.
    return "ok", 200


@bp.get("/")
def index():
    courses = db.session.scalars(select(Course).where(Course.published.is_(True)).order_by(Course.created_at.desc()).limit(3)).all()
    return render_template("index.html", courses=courses)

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