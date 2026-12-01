import csv
import io

from app.extensions import db
from app.models import User, Enrollment
from app.services.roles import ROLE_ADMIN, ROLE_STUDENT, get_or_create_role
from tests.test_learning_platform import create_course


def make_user(name, email, phone=None, admin=False, password="motdepasse1"):
    user = User(full_name=name, email=email, phone=phone)
    user.set_password(password)
    user.roles.append(get_or_create_role(ROLE_ADMIN if admin else ROLE_STUDENT))
    db.session.add(user)
    db.session.commit()
    return user.id


def login(client, email, password="motdepasse1"):
    return client.post("/connexion", data={"email": email, "password": password})


def seed(app):
    with app.app_context():
        admin_id = make_user("Admin", "admin@example.com", admin=True)
        awa = make_user("Awa Dossou", "awa@example.com", "+22990000000")
        make_user("Koffi Test", "koffi@example.com", "97000000")
        course, _ = create_course(price=25000)
        db.session.add(Enrollment(user_id=awa, course_id=course.id, status="pending"))
        db.session.commit()
        return admin_id, awa


def test_admin_pages_require_admin(client, app):
    seed(app)
    for url in ("/admin/", "/admin/utilisateurs", "/admin/utilisateurs/export.csv", "/admin/inscriptions", "/admin/inscriptions/export.csv"):
        assert client.get(url).status_code in (302, 401)  # non connecté
    login(client, "awa@example.com")
    for url in ("/admin/", "/admin/utilisateurs", "/admin/utilisateurs/export.csv", "/admin/inscriptions", "/admin/inscriptions/export.csv"):
        assert client.get(url).status_code == 403  # apprenant simple


def test_admin_dashboard_users_and_detail(client, app):
    _, awa = seed(app)
    login(client, "admin@example.com")
    assert client.get("/admin/").status_code == 200
    page = client.get("/admin/utilisateurs")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "awa@example.com" in html and "+22990000000" in html and "wa.me/22990000000" in html
    assert "wa.me/97000000" not in html  # pas de WhatsApp sans indicatif
    found = client.get("/admin/utilisateurs?q=koffi").get_data(as_text=True)
    assert "koffi@example.com" in found and "awa@example.com" not in found
    assert client.get("/admin/utilisateurs?q=%25").status_code == 200  # '%' traité comme texte
    assert client.get("/admin/utilisateurs?page=99").status_code == 200
    assert client.get(f"/admin/utilisateurs/{awa}").status_code == 200
    assert client.get("/admin/utilisateurs/9999").status_code == 404


def test_users_csv_export(client, app):
    seed(app)
    login(client, "admin@example.com")
    resp = client.get("/admin/utilisateurs/export.csv")
    assert resp.status_code == 200
    assert resp.mimetype == "text/csv"
    text = resp.data.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert rows[0][:3] == ["Nom complet", "E-mail", "Téléphone"]
    by_email = {r[1]: r for r in rows[1:]}
    assert by_email["awa@example.com"][2] == "+22990000000"  # le '+' d'un numéro n'est pas altéré
    assert len(rows) == 4


def test_csv_neutralises_formulas(client, app):
    with app.app_context():
        make_user("Admin", "admin@example.com", admin=True)
        make_user("=HYPERLINK(\"http://x\")", "evil@example.com")
    login(client, "admin@example.com")
    text = client.get("/admin/utilisateurs/export.csv").data.decode("utf-8-sig")
    assert "'=HYPERLINK" in text


def test_enrollments_filter_status_change_and_export(client, app):
    seed(app)
    login(client, "admin@example.com")
    assert "Awa Dossou" in client.get("/admin/inscriptions?statut=pending").get_data(as_text=True)
    assert "Awa Dossou" not in client.get("/admin/inscriptions?statut=active").get_data(as_text=True)
    with app.app_context():
        enrollment_id = db.session.query(Enrollment).one().id
    resp = client.post(f"/admin/inscriptions/{enrollment_id}/statut?statut=pending", data={"status": "active"})
    assert resp.status_code == 302 and "statut=pending" in resp.headers["Location"]
    with app.app_context():
        record = db.session.get(Enrollment, enrollment_id)
        assert record.status == "active" and record.activated_at
    text = client.get("/admin/inscriptions/export.csv").data.decode("utf-8-sig")
    assert "Awa Dossou" in text and "Actif" in text and "25000" in text


def test_suspend_user_blocks_login_and_session(client, app):
    admin_id, awa = seed(app)
    login(client, "admin@example.com")
    assert client.post(f"/admin/utilisateurs/{awa}/statut").status_code == 302
    with app.app_context():
        assert db.session.get(User, awa).is_active is False
    # un admin ne peut pas se suspendre lui-même
    client.post(f"/admin/utilisateurs/{admin_id}/statut")
    with app.app_context():
        assert db.session.get(User, admin_id).is_active is True
    # la personne suspendue ne peut plus se connecter...
    # (le contexte d'application du test est partagé : on vide l'utilisateur mis en cache)
    from flask import g
    g.pop("_login_user", None)
    assert login(app.test_client(), "awa@example.com").status_code == 401
    # ...et une session déjà ouverte n'est plus reconnue
    with app.app_context():
        from app.models.user import load_user
        assert load_user(str(awa)) is None
    # réactivation (on vide à nouveau l'utilisateur mis en cache par le contexte partagé)
    g.pop("_login_user", None)
    client.post(f"/admin/utilisateurs/{awa}/statut")
    with app.app_context():
        assert db.session.get(User, awa).is_active is True
