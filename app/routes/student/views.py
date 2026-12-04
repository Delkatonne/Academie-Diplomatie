from datetime import datetime, timezone
from flask import flash, redirect, render_template, url_for, abort, request
from flask_login import login_required, current_user
from sqlalchemy import select, func
from app.extensions import db
from app.models import Course, Enrollment, Lesson, LessonProgress, Notification
from app.routes.student import bp
from app.routes.student.forms import ProfileForm, PasswordForm
from app.services.notifications import notify, notify_admins

@bp.get("/espace-apprenant")
@login_required
def espace():
    enrollments = db.session.scalars(select(Enrollment).where(Enrollment.user_id == current_user.id).order_by(Enrollment.enrolled_at.desc())).all()
    stats = {}
    for enrollment in enrollments:
        lessons = [lesson for module in enrollment.course.modules for lesson in module.lessons]
        done = db.session.scalar(select(func.count(LessonProgress.id)).where(LessonProgress.user_id == current_user.id, LessonProgress.lesson_id.in_([l.id for l in lessons]), LessonProgress.completed.is_(True))) if lessons else 0
        stats[enrollment.course_id] = (done or 0, len(lessons))
    recent_notifications = db.session.scalars(select(Notification).where(Notification.user_id == current_user.id).order_by(Notification.created_at.desc(), Notification.id.desc()).limit(5)).all()
    return render_template("espace-apprenant.html", enrollments=enrollments, stats=stats, recent_notifications=recent_notifications)


@bp.post("/formations/<int:course_id>/demande-inscription")
@login_required
def request_enrollment(course_id):
    course = db.session.get(Course, course_id)
    if not course or not course.published: abort(404)
    existing = db.session.scalar(select(Enrollment).where(Enrollment.user_id == current_user.id, Enrollment.course_id == course.id))
    if existing:
        flash("Votre demande ou inscription existe déjà.", "info")
        return redirect(url_for("public.course_detail", slug=course.slug))
    status = "active" if course.price_cfa == 0 else "pending"
    enrollment = Enrollment(user_id=current_user.id, course_id=course.id, status=status)
    if status == "active": enrollment.activated_at = datetime.now(timezone.utc)
    db.session.add(enrollment); db.session.flush()
    if status == "active":
        notify(current_user, "Inscription confirmée", f"Vous avez accès à « {course.title} ».", link=url_for("student.learn_course", slug=course.slug), kind="success")
    else:
        notify(current_user, "Demande d'inscription reçue", f"Votre demande pour « {course.title} » est en attente. L'accès sera activé après validation du paiement.", link=url_for("student.espace"), kind="info")
        notify_admins("Nouvelle demande d'inscription", f"{current_user.full_name} → {course.title}", link=url_for("admin.enrollments", statut="pending"), kind="warning")
    db.session.commit()
    flash("Inscription confirmée !" if status == "active" else "Votre demande est enregistrée. L'accès sera activé après validation du paiement.", "success" if status == "active" else "info")
    return redirect(url_for("student.espace"))


def _require_enrollment(course):
    enrollment = db.session.scalar(select(Enrollment).where(Enrollment.user_id == current_user.id, Enrollment.course_id == course.id, Enrollment.status == "active"))
    if not enrollment: abort(403)
    return enrollment

@bp.get("/apprendre/<slug>")
@login_required
def learn_course(slug):
    course = db.session.scalar(select(Course).where(Course.slug == slug, Course.published.is_(True)))
    if not course: abort(404)
    _require_enrollment(course)
    lesson_ids = [lesson.id for module in course.modules for lesson in module.lessons]
    completed = db.session.scalars(select(LessonProgress.lesson_id).where(LessonProgress.user_id == current_user.id, LessonProgress.lesson_id.in_(lesson_ids), LessonProgress.completed.is_(True))).all() if lesson_ids else []
    return render_template("apprendre.html", course=course, completed_ids=set(completed))

@bp.get("/lecon/<int:lesson_id>")
@login_required
def lesson_detail(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson: abort(404)
    course = lesson.module.course
    _require_enrollment(course)
    lesson_list = [l for m in course.modules for l in m.lessons]
    index = lesson_list.index(lesson)
    prev_lesson = lesson_list[index-1] if index > 0 else None
    next_lesson = lesson_list[index+1] if index < len(lesson_list)-1 else None
    progress = db.session.scalar(select(LessonProgress).where(LessonProgress.user_id == current_user.id, LessonProgress.lesson_id == lesson.id))
    return render_template("lecon.html", course=course, lesson=lesson, prev_lesson=prev_lesson, next_lesson=next_lesson, progress=progress)

@bp.post("/lecon/<int:lesson_id>/terminer")
@login_required
def complete_lesson(lesson_id):
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson: abort(404)
    _require_enrollment(lesson.module.course)
    progress = db.session.scalar(select(LessonProgress).where(LessonProgress.user_id == current_user.id, LessonProgress.lesson_id == lesson.id))
    if not progress:
        progress = LessonProgress(user_id=current_user.id, lesson_id=lesson.id)
        db.session.add(progress)
    progress.completed = True
    progress.completed_at = datetime.now(timezone.utc)
    db.session.commit()
    flash("Leçon marquée comme terminée.", "success")
    return redirect(url_for("student.lesson_detail", lesson_id=lesson.id))


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@bp.get("/notifications")
@login_required
def notifications():
    page = request.args.get("page", 1, type=int)
    stmt = select(Notification).where(Notification.user_id == current_user.id).order_by(Notification.created_at.desc(), Notification.id.desc())
    pagination = db.paginate(stmt, page=page, per_page=20, error_out=False)
    return render_template("notifications.html", pagination=pagination)


@bp.get("/notifications/<int:notification_id>/ouvrir")
@login_required
def notification_open(notification_id):
    item = db.session.get(Notification, notification_id)
    if not item or item.user_id != current_user.id: abort(404)
    if item.read_at is None:
        item.read_at = datetime.now(timezone.utc)
        db.session.commit()
    return redirect(item.link or url_for("student.notifications"))


@bp.post("/notifications/tout-lire")
@login_required
def notifications_read_all():
    now = datetime.now(timezone.utc)
    for item in db.session.scalars(select(Notification).where(Notification.user_id == current_user.id, Notification.read_at.is_(None))).all():
        item.read_at = now
    db.session.commit()
    flash("Toutes les notifications sont marquées comme lues.", "success")
    return redirect(url_for("student.notifications"))


# ---------------------------------------------------------------------------
# Profil
# ---------------------------------------------------------------------------
@bp.get("/mon-profil")
@login_required
def profile():
    return render_template("mon-profil.html", profile_form=ProfileForm(obj=current_user), password_form=PasswordForm())


@bp.post("/mon-profil")
@login_required
def profile_update():
    form = ProfileForm()
    if form.validate_on_submit():
        current_user.full_name = form.full_name.data
        current_user.phone = form.phone.data or None
        db.session.commit()
        flash("Vos informations ont été mises à jour.", "success")
        return redirect(url_for("student.profile"))
    return render_template("mon-profil.html", profile_form=form, password_form=PasswordForm()), 400


@bp.post("/mon-profil/mot-de-passe")
@login_required
def password_update():
    form = PasswordForm()
    if form.validate_on_submit():
        current_user.set_password(form.new_password.data)
        notify(current_user, "Mot de passe modifié", "Votre mot de passe vient d'être changé. Si ce n'est pas vous, contactez-nous immédiatement.", link=url_for("public.contact"), kind="warning")
        db.session.commit()
        flash("Votre mot de passe a été modifié.", "success")
        return redirect(url_for("student.profile"))
    return render_template("mon-profil.html", profile_form=ProfileForm(obj=current_user), password_form=form), 400
