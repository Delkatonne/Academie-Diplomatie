import csv, io, re, unicodedata
from datetime import datetime, timedelta, timezone
from flask import render_template, redirect, url_for, flash, abort, request, Response
from flask_login import current_user
from sqlalchemy import func, or_, select
from app.extensions import db
from app.models import User, Role, Course, CourseModule, Lesson, Enrollment, LessonProgress, ContactMessage
from app.routes.admin import bp
from app.routes.admin.forms import CourseForm, ModuleForm, LessonForm, EnrollmentStatusForm
from app.services.notifications import notify
from app.services.roles import ROLE_ADMIN, ROLE_STUDENT
from app.services.security import roles_required


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

# ---------------------------------------------------------------------------
# Outils communs (affichage, recherche, export CSV)
# ---------------------------------------------------------------------------
BENIN_TZ = timezone(timedelta(hours=1))  # Bénin : UTC+1, pas d'heure d'été
PER_PAGE = 25
_PHONE_RE = re.compile(r"^\+?[0-9 ().-]{6,30}$")
STATUS_LABELS = {"pending": "En attente", "active": "Actif", "rejected": "Refusé"}


@bp.app_template_filter("bj")
def bj_datetime(value, fmt="%d/%m/%Y %H:%M"):
    """Affiche une date/heure en heure du Bénin."""
    if not value:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BENIN_TZ).strftime(fmt)


@bp.app_template_filter("wa_digits")
def whatsapp_digits(phone):
    """Numéro international (chiffres seuls) pour un lien WhatsApp, sinon chaîne vide."""
    if phone and phone.strip().startswith("+"):
        return re.sub(r"\D", "", phone)
    return ""


def _like(term):
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _csv_safe(value):
    """Neutralise les cellules qui seraient interprétées comme formules par Excel."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "@", "\t", "\r") or (text[:1] in ("+", "-") and not _PHONE_RE.match(text)):
        return "'" + text
    return text


def _csv_response(filename, header, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_csv_safe(cell) for cell in row])
    stamp = datetime.now(BENIN_TZ).strftime("%Y-%m-%d")
    # utf-8-sig : Excel affiche correctement les accents
    return Response(
        buffer.getvalue().encode("utf-8-sig"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}-{stamp}.csv"'},
    )


def _users_query(q, status, role):
    stmt = select(User)
    if q:
        like = _like(q)
        stmt = stmt.where(or_(
            User.full_name.ilike(like, escape="\\"),
            User.email.ilike(like, escape="\\"),
            User.phone.ilike(like, escape="\\"),
        ))
    if status == "actif":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "suspendu":
        stmt = stmt.where(User.is_active.is_(False))
    if role in (ROLE_ADMIN, ROLE_STUDENT):
        stmt = stmt.where(User.roles.any(Role.name == role))
    return stmt.order_by(User.created_at.desc(), User.id.desc())


def _enrollments_query(q, status, course_id):
    stmt = select(Enrollment).join(User, Enrollment.user_id == User.id).join(Course, Enrollment.course_id == Course.id)
    if q:
        like = _like(q)
        stmt = stmt.where(or_(
            User.full_name.ilike(like, escape="\\"),
            User.email.ilike(like, escape="\\"),
            User.phone.ilike(like, escape="\\"),
            Course.title.ilike(like, escape="\\"),
        ))
    if status in STATUS_LABELS:
        stmt = stmt.where(Enrollment.status == status)
    if course_id:
        stmt = stmt.where(Enrollment.course_id == course_id)
    return stmt.order_by(Enrollment.enrolled_at.desc(), Enrollment.id.desc())


def _count(stmt):
    return db.session.scalar(stmt) or 0


# ---------------------------------------------------------------------------
# Tableau de bord
# ---------------------------------------------------------------------------
@bp.get("/")
@roles_required(ROLE_ADMIN)
def dashboard():
    now = datetime.now(timezone.utc)
    stats = {
        "users": _count(select(func.count(User.id))),
        "students": _count(select(func.count(User.id)).where(User.roles.any(Role.name == ROLE_STUDENT))),
        "new_7": _count(select(func.count(User.id)).where(User.created_at >= now - timedelta(days=7))),
        "new_30": _count(select(func.count(User.id)).where(User.created_at >= now - timedelta(days=30))),
        "courses": _count(select(func.count(Course.id))),
        "published": _count(select(func.count(Course.id)).where(Course.published.is_(True))),
        "pending": _count(select(func.count(Enrollment.id)).where(Enrollment.status == "pending")),
        "active": _count(select(func.count(Enrollment.id)).where(Enrollment.status == "active")),
        "rejected": _count(select(func.count(Enrollment.id)).where(Enrollment.status == "rejected")),
        "messages_new": _count(select(func.count(ContactMessage.id)).where(ContactMessage.status == "new")),
        "messages_total": _count(select(func.count(ContactMessage.id))),
    }
    recent_messages = db.session.scalars(select(ContactMessage).order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc()).limit(5)).all()
    users = db.session.scalars(select(User).order_by(User.created_at.desc()).limit(10)).all()
    pending_list = db.session.scalars(
        select(Enrollment).where(Enrollment.status == "pending").order_by(Enrollment.enrolled_at.desc()).limit(10)
    ).all()
    top_courses = db.session.execute(
        select(Course.title, func.count(Enrollment.id).label("n"))
        .join(Enrollment, Enrollment.course_id == Course.id)
        .group_by(Course.id, Course.title)
        .order_by(func.count(Enrollment.id).desc())
        .limit(5)
    ).all()
    return render_template("admin-tableau-de-bord.html", stats=stats, users=users, pending_list=pending_list, top_courses=top_courses, recent_messages=recent_messages)


# ---------------------------------------------------------------------------
# Utilisateurs (inscrits) : liste, export, fiche, suspension
# ---------------------------------------------------------------------------
@bp.get("/utilisateurs")
@roles_required(ROLE_ADMIN)
def users():
    q = request.args.get("q", "").strip()
    status = request.args.get("statut", "")
    role = request.args.get("role", "")
    page = request.args.get("page", 1, type=int)
    pagination = db.paginate(_users_query(q, status, role), page=page, per_page=PER_PAGE, error_out=False)
    # Nombre d'inscriptions par utilisateur de la page (une seule requête)
    ids = [u.id for u in pagination.items]
    counts = dict(db.session.execute(
        select(Enrollment.user_id, func.count(Enrollment.id)).where(Enrollment.user_id.in_(ids)).group_by(Enrollment.user_id)
    ).all()) if ids else {}
    return render_template("admin-utilisateurs.html", pagination=pagination, counts=counts, q=q, status=status, role=role)


@bp.get("/utilisateurs/export.csv")
@roles_required(ROLE_ADMIN)
def users_export():
    q = request.args.get("q", "").strip()
    status = request.args.get("statut", "")
    role = request.args.get("role", "")
    rows = []
    for u in db.session.scalars(_users_query(q, status, role)).all():
        rows.append([
            u.full_name, u.email, u.phone or "",
            "Actif" if u.is_active else "Suspendu",
            ", ".join(sorted(r.name for r in u.roles)),
            len(u.enrollments),
            bj_datetime(u.created_at),
        ])
    return _csv_response(
        "utilisateurs",
        ["Nom complet", "E-mail", "Téléphone", "Statut du compte", "Rôles", "Nb inscriptions", "Inscrit le (heure du Bénin)"],
        rows,
    )


@bp.get("/utilisateurs/<int:user_id>")
@roles_required(ROLE_ADMIN)
def user_detail(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    rows = []
    for enrollment in sorted(user.enrollments, key=lambda e: e.enrolled_at, reverse=True):
        total = _count(
            select(func.count(Lesson.id)).join(CourseModule, Lesson.module_id == CourseModule.id)
            .where(CourseModule.course_id == enrollment.course_id)
        )
        done = _count(
            select(func.count(LessonProgress.id))
            .join(Lesson, LessonProgress.lesson_id == Lesson.id)
            .join(CourseModule, Lesson.module_id == CourseModule.id)
            .where(LessonProgress.user_id == user.id, LessonProgress.completed.is_(True), CourseModule.course_id == enrollment.course_id)
        )
        rows.append({"enrollment": enrollment, "total": total, "done": done, "percent": round(done * 100 / total) if total else 0})
    last_activity = db.session.scalar(select(func.max(LessonProgress.completed_at)).where(LessonProgress.user_id == user.id))
    return render_template("admin-utilisateur-detail.html", user=user, rows=rows, last_activity=last_activity)


@bp.post("/utilisateurs/<int:user_id>/statut")
@roles_required(ROLE_ADMIN)
def user_toggle_active(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash("Vous ne pouvez pas suspendre votre propre compte.", "warning")
    else:
        user.is_active = not user.is_active
        db.session.commit()
        flash("Compte réactivé." if user.is_active else "Compte suspendu : la personne ne peut plus se connecter.", "success" if user.is_active else "info")
    return redirect(url_for("admin.user_detail", user_id=user.id))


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
    q = request.args.get("q", "").strip()
    status = request.args.get("statut", "")
    course_id = request.args.get("formation", type=int)
    page = request.args.get("page", 1, type=int)
    pagination = db.paginate(_enrollments_query(q, status, course_id), page=page, per_page=PER_PAGE, error_out=False)
    courses_list = db.session.scalars(select(Course).order_by(Course.title)).all()
    return render_template("admin-inscriptions.html", pagination=pagination, courses=courses_list, q=q, status=status, course_id=course_id, labels=STATUS_LABELS)


@bp.get("/inscriptions/export.csv")
@roles_required(ROLE_ADMIN)
def enrollments_export():
    q = request.args.get("q", "").strip()
    status = request.args.get("statut", "")
    course_id = request.args.get("formation", type=int)
    rows = []
    for e in db.session.scalars(_enrollments_query(q, status, course_id)).all():
        rows.append([
            e.user.full_name, e.user.email, e.user.phone or "",
            e.course.title, e.course.price_cfa,
            STATUS_LABELS.get(e.status, e.status),
            bj_datetime(e.enrolled_at),
            bj_datetime(e.activated_at) if e.activated_at else "",
        ])
    return _csv_response(
        "inscriptions",
        ["Nom complet", "E-mail", "Téléphone", "Formation", "Prix (FCFA)", "Statut", "Demande le (heure du Bénin)", "Activée le (heure du Bénin)"],
        rows,
    )


@bp.post("/inscriptions/<int:enrollment_id>/statut")
@roles_required(ROLE_ADMIN)
def enrollment_status(enrollment_id):
    record=db.session.get(Enrollment,enrollment_id)
    if not record: abort(404)
    form=EnrollmentStatusForm()
    if form.validate_on_submit():
        previous=record.status
        record.status=form.status.data
        record.activated_at=datetime.now(timezone.utc) if record.status == "active" else None
        if record.status != previous:
            if record.status == "active":
                notify(record.user_id, "Accès activé", f"Votre accès à « {record.course.title} » est activé. Bon apprentissage !", link=url_for("student.learn_course", slug=record.course.slug), kind="success")
            elif record.status == "rejected":
                notify(record.user_id, "Demande non validée", f"Votre demande pour « {record.course.title} » n'a pas été validée. Contactez-nous pour en savoir plus.", link=url_for("public.contact"), kind="warning")
        db.session.commit(); flash("Statut d'inscription mis à jour.", "success")
    else: flash("Statut invalide.", "warning")
    return redirect(url_for("admin.enrollments", **{k: v for k, v in request.args.items() if k in ("q", "statut", "formation", "page")}))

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
