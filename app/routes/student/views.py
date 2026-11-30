from datetime import datetime, timezone
from flask import flash, redirect, render_template, url_for, abort
from flask_login import login_required, current_user
from sqlalchemy import select, func
from app.extensions import db
from app.models import Course, Enrollment, Lesson, LessonProgress
from app.routes.student import bp

@bp.get("/espace-apprenant")
@login_required
def espace():
    enrollments = db.session.scalars(select(Enrollment).where(Enrollment.user_id == current_user.id).order_by(Enrollment.enrolled_at.desc())).all()
    stats = {}
    for enrollment in enrollments:
        lessons = [lesson for module in enrollment.course.modules for lesson in module.lessons]
        done = db.session.scalar(select(func.count(LessonProgress.id)).where(LessonProgress.user_id == current_user.id, LessonProgress.lesson_id.in_([l.id for l in lessons]), LessonProgress.completed.is_(True))) if lessons else 0
        stats[enrollment.course_id] = (done or 0, len(lessons))
    return render_template("espace-apprenant.html", enrollments=enrollments, stats=stats)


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
    db.session.add(enrollment); db.session.commit()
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
