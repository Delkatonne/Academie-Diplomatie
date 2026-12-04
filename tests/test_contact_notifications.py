from flask import g

from app.extensions import db
from app.models import ContactMessage, Enrollment, Notification, User
from tests.test_admin_space import login, make_user
from tests.test_learning_platform import create_course


def fresh_login_state():
    # Le contexte d'application du test est partagé entre les requêtes : on vide l'utilisateur mis en cache.
    g.pop("_login_user", None)


CONTACT = {"full_name": "Marie Visiteur", "email": "marie@example.com", "phone": "+22990000001",
           "subject": "Question sur une formation", "message": "Bonjour, quel est le programme de la formation ?", "website": ""}


def test_public_pages_are_separate(client, app):
    for url in ("/", "/a-propos", "/formations", "/contact"):
        assert client.get(url).status_code == 200, url
    home = client.get("/").get_data(as_text=True)
    assert "/a-propos" in home and "/contact" in home
    assert "Comprendre le monde" in client.get("/a-propos").get_data(as_text=True)


def test_contact_form_stores_message_and_notifies_admin(client, app):
    with app.app_context():
        admin_id = make_user("Admin", "admin@example.com", admin=True)
    resp = client.post("/contact", data=CONTACT)
    assert resp.status_code == 302
    with app.app_context():
        message = db.session.query(ContactMessage).one()
        assert message.status == "new" and message.email == "marie@example.com"
        notif = db.session.query(Notification).filter_by(user_id=admin_id).one()
        assert "Marie Visiteur" in notif.title and notif.link == f"/admin/messages/{message.id}"


def test_contact_form_validation_honeypot_and_rate_limit(client, app):
    bad = client.post("/contact", data={**CONTACT, "email": "pas-un-email", "message": "court"})
    assert bad.status_code == 400
    with app.app_context():
        assert db.session.query(ContactMessage).count() == 0
    # robot : succès apparent mais rien d'enregistré
    assert client.post("/contact", data={**CONTACT, "website": "http://spam"}).status_code == 302
    with app.app_context():
        assert db.session.query(ContactMessage).count() == 0
    for _ in range(3):
        assert client.post("/contact", data=CONTACT).status_code == 302
    assert client.post("/contact", data=CONTACT).status_code == 429
    with app.app_context():
        assert db.session.query(ContactMessage).count() == 3


def test_contact_prefills_logged_in_user(client, app):
    with app.app_context():
        make_user("Awa Dossou", "awa@example.com", "+22990000000")
    login(client, "awa@example.com")
    html = client.get("/contact").get_data(as_text=True)
    assert "Awa Dossou" in html and "awa@example.com" in html


def test_admin_messages_inbox(client, app):
    with app.app_context():
        make_user("Admin", "admin@example.com", admin=True)
        make_user("Awa", "awa@example.com")
    client.post("/contact", data=CONTACT)
    assert client.get("/admin/messages").status_code in (302, 401)  # non connecté
    login(client, "awa@example.com")
    assert client.get("/admin/messages").status_code == 403
    fresh_login_state()
    client.post("/deconnexion")
    fresh_login_state()
    login(client, "admin@example.com")
    fresh_login_state()
    page = client.get("/admin/messages").get_data(as_text=True)
    assert "Marie Visiteur" in page and "marie@example.com" in page
    assert "Marie" in client.get("/admin/messages?q=programme").get_data(as_text=True)
    assert "Marie Visiteur" not in client.get("/admin/messages?q=introuvable").get_data(as_text=True)
    with app.app_context():
        message_id = db.session.query(ContactMessage).one().id
        assert db.session.get(ContactMessage, message_id).status == "new"
    assert client.get(f"/admin/messages/{message_id}").status_code == 200
    with app.app_context():
        assert db.session.get(ContactMessage, message_id).status == "read"
    client.post(f"/admin/messages/{message_id}/statut", data={"status": "done"})
    with app.app_context():
        done = db.session.get(ContactMessage, message_id)
        assert done.status == "done" and done.handled_at
    client.post(f"/admin/messages/{message_id}/supprimer")
    with app.app_context():
        assert db.session.query(ContactMessage).count() == 0
    assert client.get("/admin/messages/9999").status_code == 404
    assert client.get("/admin/").status_code == 200  # tableau de bord avec la section messages


def test_registration_welcome_and_enrollment_notifications(client, app):
    with app.app_context():
        make_user("Admin", "admin@example.com", admin=True)
        course, _ = create_course(price=25000)
        course_id, slug = course.id, course.slug
    resp = client.post("/inscription", data={"full_name": "Nouvel Apprenant", "email": "new@example.com", "phone": "", "password": "motdepasse1", "password_confirm": "motdepasse1"})
    assert resp.status_code == 302
    with app.app_context():
        user = db.session.query(User).filter_by(email="new@example.com").one()
        assert [n.title for n in user.notifications] == ["Bienvenue à l'Académie !"]
        user_id = user.id
    client.post(f"/formations/{course_id}/demande-inscription")
    with app.app_context():
        titles = {n.title for n in db.session.query(Notification).filter_by(user_id=user_id)}
        assert "Demande d'inscription reçue" in titles
        admin = db.session.query(User).filter_by(email="admin@example.com").one()
        assert any(n.title == "Nouvelle demande d'inscription" for n in admin.notifications)
        enrollment_id = db.session.query(Enrollment).one().id
    # l'admin active l'accès -> l'apprenant est notifié
    fresh_login_state()
    other = client  # même client : on se reconnecte en admin
    client.post("/deconnexion")
    fresh_login_state()
    login(other, "admin@example.com")
    fresh_login_state()
    client.post(f"/admin/inscriptions/{enrollment_id}/statut", data={"status": "active"})
    with app.app_context():
        assert any(n.title == "Accès activé" and n.link == f"/apprendre/{slug}" for n in db.session.query(Notification).filter_by(user_id=user_id))
    # changer vers le même statut ne renvoie pas de notification
    client.post(f"/admin/inscriptions/{enrollment_id}/statut", data={"status": "active"})
    with app.app_context():
        assert db.session.query(Notification).filter_by(user_id=user_id, title="Accès activé").count() == 1


def test_notifications_page_open_and_read_all(client, app):
    with app.app_context():
        awa = make_user("Awa", "awa@example.com")
        koffi = make_user("Koffi", "koffi@example.com")
        from app.services.notifications import notify
        a1 = notify(awa, "Un", "msg", link="/formations")
        a2 = notify(awa, "Deux", "msg", link="https://evil.example.com")
        k1 = notify(koffi, "Privée", "msg")
        db.session.commit()
        ids = (a1.id, a2.id, k1.id)
        assert a2.link is None  # lien externe refusé
    login(client, "awa@example.com")
    page = client.get("/notifications").get_data(as_text=True)
    assert "Un" in page and "Privée" not in page
    resp = client.get(f"/notifications/{ids[0]}/ouvrir")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/formations")
    assert client.get(f"/notifications/{ids[2]}/ouvrir").status_code == 404  # celle d'un autre
    with app.app_context():
        assert db.session.get(Notification, ids[0]).read_at is not None
        assert db.session.get(Notification, ids[1]).read_at is None
    client.post("/notifications/tout-lire")
    with app.app_context():
        assert db.session.get(Notification, ids[1]).read_at is not None
        assert db.session.get(Notification, ids[2]).read_at is None  # celle de Koffi intacte


def test_admin_announcements(client, app):
    with app.app_context():
        make_user("Admin", "admin@example.com", admin=True)
        awa = make_user("Awa", "awa@example.com")
        koffi = make_user("Koffi", "koffi@example.com")
        course, _ = create_course(price=25000)
        db.session.add(Enrollment(user_id=awa, course_id=course.id, status="active"))
        db.session.add(Enrollment(user_id=koffi, course_id=course.id, status="pending"))
        db.session.commit()
        course_id = course.id
    login(client, "admin@example.com")
    fresh_login_state()
    assert client.get("/admin/annonces").status_code == 200
    base = {"title": "Rentrée", "message": "La session commence lundi.", "kind": "info", "link": "/formations"}
    client.post("/admin/annonces", data={**base, "audience": f"course:{course_id}"})
    with app.app_context():
        assert db.session.query(Notification).filter_by(title="Rentrée").count() == 1  # seul l'inscrit actif
    client.post("/admin/annonces", data={**base, "audience": "all", "title": "Pour tous"})
    with app.app_context():
        assert db.session.query(Notification).filter_by(title="Pour tous").count() == 2  # Awa + Koffi, pas l'admin
    bad = client.post("/admin/annonces", data={**base, "audience": "all", "title": "Piège", "link": "https://evil.example.com"})
    assert bad.status_code == 400
    with app.app_context():
        assert db.session.query(Notification).filter_by(title="Piège").count() == 0
        awa_id = db.session.query(User).filter_by(email="awa@example.com").one().id
    client.post(f"/admin/utilisateurs/{awa_id}/notifier", data={"title": "Bonjour Awa", "message": "Message direct"})
    with app.app_context():
        assert db.session.query(Notification).filter_by(user_id=awa_id, title="Bonjour Awa").count() == 1


def test_profile_update_and_password_change(client, app):
    with app.app_context():
        make_user("Awa Dossou", "awa@example.com", "+22990000000")
        make_user("Koffi", "koffi@example.com", "+22991111111")
    login(client, "awa@example.com")
    assert client.get("/mon-profil").status_code == 200
    client.post("/mon-profil", data={"full_name": "Awa D. Dossou", "phone": "+22992222222"})
    with app.app_context():
        user = db.session.query(User).filter_by(email="awa@example.com").one()
        assert user.full_name == "Awa D. Dossou" and user.phone == "+22992222222"
    taken = client.post("/mon-profil", data={"full_name": "Awa", "phone": "+22991111111"})
    assert taken.status_code == 400
    wrong = client.post("/mon-profil/mot-de-passe", data={"current_password": "mauvais", "new_password": "nouveaumdp1", "new_password_confirm": "nouveaumdp1"})
    assert wrong.status_code == 400
    ok = client.post("/mon-profil/mot-de-passe", data={"current_password": "motdepasse1", "new_password": "nouveaumdp1", "new_password_confirm": "nouveaumdp1"})
    assert ok.status_code == 302
    with app.app_context():
        user = db.session.query(User).filter_by(email="awa@example.com").one()
        assert user.check_password("nouveaumdp1")
