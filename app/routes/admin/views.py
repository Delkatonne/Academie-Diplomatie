import re, unicodedata
from datetime import datetime, timezone
from flask import render_template, redirect, url_for, flash, abort
from sqlalchemy import func, select
from app.extensions import db
from app.models import User, Course, CourseModule, Lesson, Enrollment
from app.routes.admin import bp
from app.routes.admin.forms import CourseForm, ModuleForm, LessonForm, EnrollmentStatusForm
from app.services.roles import ROLE_ADMIN
from app.services.security import roles_required


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

@bp.get("/")
@roles_required(ROLE_ADMIN)
def dashboard():
    users = db.session.scalars(select(User).order_by(User.created_at.desc()).limit(20)).all()
    total_users = db.session.scalar(select(func.count(User.id))) or 0
    total_courses = db.session.scalar(select(func.count(Course.id))) or 0
    pending = db.session.scalar(select(func.count(Enrollment.id)).where(Enrollment.status == "pending")) or 0
    return render_template("admin-tableau-de-bord.html", users=users, total=total_users, total_courses=total_courses, pending=pending)

@bp.get("/formations")
@roles_required(ROLE_ADMIN)
def courses():
    courses = db.session.scalars(select(Course).order_by(Course.created_at.desc())).all()
    return render_template("admin-formations.html", courses=courses)

@bp.route("/formations/nouvelle", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def course_create():
    form = CourseForm()
    if form.validate_on_submit():
        slug = slugify(form.slug.data or form.title.data)
        if db.session.scalar(select(Course.id).where(Course.slug == slug)):
            form.slug.errors.append("Ce slug existe déjà.")
        else:
            course = Course(title=form.title.data.strip(), slug=slug, category=form.category.data.strip(), short_description=form.short_description.data.strip(), description=form.description.data or "", price_cfa=form.price_cfa.data, level=form.level.data, published=form.published.data)
            db.session.add(course); db.session.commit()
            flash("Formation créée.", "success")
            return redirect(url_for("admin.course_edit", course_id=course.id))
    return render_template("admin-formation-form.html", form=form, page_title="Créer une formation", course=None)

@bp.route("/formations/<int:course_id>/modifier", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def course_edit(course_id):
    course = db.session.get(Course, course_id)
    if not course: abort(404)
    form = CourseForm(obj=course)
    if form.validate_on_submit():
        slug = slugify(form.slug.data or form.title.data)
        conflict = db.session.scalar(select(Course.id).where(Course.slug == slug, Course.id != course.id))
        if conflict:
            form.slug.errors.append("Ce slug est déjà utilisé.")
        else:
            course.title=form.title.data.strip(); course.slug=slug; course.category=form.category.data.strip(); course.short_description=form.short_description.data.strip(); course.description=form.description.data or ""; course.price_cfa=form.price_cfa.data; course.level=form.level.data; course.published=form.published.data
            db.session.commit(); flash("Formation mise à jour.", "success")
            return redirect(url_for("admin.course_edit", course_id=course.id))
    return render_template("admin-formation-form.html", form=form, page_title="Modifier la formation", course=course)


@bp.post("/formations/<int:course_id>/supprimer")
@roles_required(ROLE_ADMIN)
def course_delete(course_id):
    course = db.session.get(Course, course_id)
    if not course: abort(404)
    db.session.delete(course); db.session.commit(); flash("Formation supprimée.", "info")
    return redirect(url_for("admin.courses"))

@bp.post("/formations/<int:course_id>/modules/ajouter")
@roles_required(ROLE_ADMIN)
def module_add(course_id):
    course = db.session.get(Course, course_id)
    if not course: abort(404)
    form = ModuleForm()
    if form.validate_on_submit():
        module=CourseModule(course_id=course.id,title=form.title.data.strip(),description=form.description.data or "",position=len(course.modules)+1)
        db.session.add(module); db.session.commit(); flash("Module ajouté.", "success")
    else: flash("Veuillez vérifier le titre du module.", "warning")
    return redirect(url_for("admin.course_edit", course_id=course.id))

@bp.post("/modules/<int:module_id>/lecons/ajouter")
@roles_required(ROLE_ADMIN)
def lesson_add(module_id):
    module = db.session.get(CourseModule, module_id)
    if not module: abort(404)
    form=LessonForm()
    if form.validate_on_submit():
        lesson=Lesson(module_id=module.id,title=form.title.data.strip(),content=form.content.data or "",video_url=form.video_url.data or None,resource_url=form.resource_url.data or None,duration_minutes=form.duration_minutes.data,position=len(module.lessons)+1)
        db.session.add(lesson); db.session.commit(); flash("Leçon ajoutée.", "success")
    else: flash("Veuillez vérifier les champs de la leçon.", "warning")
    return redirect(url_for("admin.course_edit", course_id=module.course_id))

@bp.get("/inscriptions")
@roles_required(ROLE_ADMIN)
def enrollments():
    records=db.session.scalars(select(Enrollment).order_by(Enrollment.enrolled_at.desc())).all()
    return render_template("admin-inscriptions.html", records=records)

@bp.post("/inscriptions/<int:enrollment_id>/statut")
@roles_required(ROLE_ADMIN)
def enrollment_status(enrollment_id):
    record=db.session.get(Enrollment,enrollment_id)
    if not record: abort(404)
    form=EnrollmentStatusForm()
    if form.validate_on_submit():
        record.status=form.status.data
        record.activated_at=datetime.now(timezone.utc) if record.status == "active" else None
        db.session.commit(); flash("Statut d'inscription mis à jour.", "success")
    else: flash("Statut invalide.", "warning")
    return redirect(url_for("admin.enrollments"))

@bp.route("/modules/<int:module_id>/modifier", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def module_edit(module_id):
    module = db.session.get(CourseModule, module_id)
    if not module: abort(404)
    form = ModuleForm(obj=module)
    if form.validate_on_submit():
        module.title = form.title.data.strip()
        module.description = form.description.data or ""
        db.session.commit()
        flash("Module modifié.", "success")
        return redirect(url_for("admin.course_edit", course_id=module.course_id))
    return render_template("admin-module-form.html", form=form, module=module)

@bp.post("/modules/<int:module_id>/supprimer")
@roles_required(ROLE_ADMIN)
def module_delete(module_id):
    module = db.session.get(CourseModule, module_id)
    if not module: abort(404)
    course_id = module.course_id
    db.session.delete(module); db.session.commit()
    flash("Module et ses leçons supprimés.", "info")
    return redirect(url_for("admin.course_edit", course_id=course_id))

@bp.route("/lecons/<int:lesson_id>/modifier", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN)
def lesson_edit(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson: abort(404)
    form = LessonForm(obj=lesson)
    if form.validate_on_submit():
        lesson.title = form.title.data.strip()
        lesson.content = form.content.data or ""
        lesson.video_url = form.video_url.data or None
        lesson.resource_url = form.resource_url.data or None
        lesson.duration_minutes = form.duration_minutes.data
        db.session.commit()
        flash("Leçon mise à jour.", "success")
        return redirect(url_for("admin.course_edit", course_id=lesson.module.course_id))
    return render_template("admin-lecon-form.html", form=form, lesson=lesson)

@bp.post("/lecons/<int:lesson_id>/supprimer")
@roles_required(ROLE_ADMIN)
def lesson_delete(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson: abort(404)
    course_id = lesson.module.course_id
    db.session.delete(lesson); db.session.commit()
    flash("Leçon supprimée.", "info")
    return redirect(url_for("admin.course_edit", course_id=course_id))
