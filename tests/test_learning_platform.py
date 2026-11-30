from datetime import datetime, timezone
from app.extensions import db
from app.models import User, Course, CourseModule, Lesson, Enrollment, LessonProgress
from app.services.roles import ROLE_ADMIN, ROLE_STUDENT, get_or_create_role

REGISTER_DATA = {
    "full_name": "Awa Dossou", "email": "awa@example.com", "phone": "",
    "password": "motdepasse1", "password_confirm": "motdepasse1",
}

def register_login(client):
    return client.post("/inscription", data=REGISTER_DATA)

def create_course(title="Formation test", slug="formation-test", price=0, published=True):
    course=Course(title=title, slug=slug, category="Relations internationales", short_description="Description test", description="Contenu de présentation", price_cfa=price, level="Débutant", published=published)
    db.session.add(course); db.session.flush()
    module=CourseModule(course_id=course.id,title="Module 1",description="",position=1)
    db.session.add(module); db.session.flush()
    lesson=Lesson(module_id=module.id,title="Leçon test",content="Contenu de leçon",duration_minutes=5,position=1)
    db.session.add(lesson); db.session.commit()
    return course, lesson

def test_course_catalog_detail_and_filters(client, app):
    with app.app_context():
        course, _=create_course()
        slug=course.slug
    assert client.get("/formations").status_code == 200
    assert client.get(f"/formations/{slug}").status_code == 200
    assert client.get("/formations/slug-absent").status_code == 404

def test_free_enrollment_and_progress(client, app):
    with app.app_context():
        course, lesson=create_course()
        course_id, slug, lesson_id = course.id, course.slug, lesson.id
    register_login(client)
    request=client.post(f"/formations/{course_id}/demande-inscription")
    assert request.status_code == 302
    with app.app_context():
        enrollment=db.session.query(Enrollment).one()
        assert enrollment.status == "active"
    assert client.get(f"/apprendre/{slug}").status_code == 200
    assert client.get(f"/lecon/{lesson_id}").status_code == 200
    assert client.post(f"/lecon/{lesson_id}/terminer").status_code == 302
    with app.app_context():
        progress=db.session.query(LessonProgress).one()
        assert progress.completed and progress.completed_at
    assert client.get("/espace-apprenant").status_code == 200

def test_paid_course_access_waits_for_admin_approval(client, app):
    with app.app_context():
        course, lesson=create_course(price=25000)
        course_id, slug, lesson_id = course.id, course.slug, lesson.id
    register_login(client)
    client.post(f"/formations/{course_id}/demande-inscription")
    with app.app_context():
        enrollment=db.session.query(Enrollment).one()
        assert enrollment.status == "pending"
    assert client.get(f"/apprendre/{slug}").status_code == 403
    assert client.get(f"/lecon/{lesson_id}").status_code == 403

def test_admin_course_content_and_enrollment_controls(client, app):
    register_login(client)
    with app.app_context():
        user=db.session.query(User).one()
        user.roles.append(get_or_create_role(ROLE_ADMIN))
        course, _=create_course(price=15000)
        course_id, slug = course.id, course.slug
    assert client.get("/admin/").status_code == 200
    assert client.get("/admin/formations").status_code == 200
    assert client.get(f"/admin/formations/{course_id}/modifier").status_code == 200
    client.post(f"/formations/{course_id}/demande-inscription")
    assert client.get("/admin/inscriptions").status_code == 200
    with app.app_context():
        enrollment=db.session.query(Enrollment).one()
        enrollment.status="active"
        enrollment.activated_at=datetime.now(timezone.utc)
        db.session.commit()
    assert client.get(f"/apprendre/{slug}").status_code == 200
