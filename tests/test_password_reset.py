import io
import json
import re
import urllib.error

import pytest

from app.extensions import db
from app.models import Notification, User
from app.services import mailer, password_reset
from tests.test_admin_space import login, make_user


@pytest.fixture()
def outbox(monkeypatch):
    sent = []

    def fake_send(to_email, to_name, subject, html, text):
        sent.append({"to": to_email, "subject": subject, "html": html, "text": text})
        return True

    monkeypatch.setattr(password_reset, "send_email", fake_send)
    return sent


def token_from(mail):
    return re.search(r"/reinitialiser-mot-de-passe/([\w.\-]+)", mail["text"]).group(1)


def test_login_page_links_to_forgot_password(client):
    assert "/mot-de-passe-oublie" in client.get("/connexion").get_data(as_text=True)
    assert client.get("/mot-de-passe-oublie").status_code == 200


def test_forgot_password_sends_email_only_for_active_account(client, app, outbox):
    app.config["SITE_URL"] = "https://academie.example.com"
    with app.app_context():
        make_user("Awa", "awa@example.com")
        inactive = make_user("Koffi", "koffi@example.com")
        db.session.get(User, inactive).is_active = False
        db.session.commit()
    for email in ("awa@example.com", "inconnu@example.com", "koffi@example.com"):
        resp = client.post("/mot-de-passe-oublie", data={"email": email})
        assert resp.status_code == 302  # même réponse dans tous les cas
    assert [m["to"] for m in outbox] == ["awa@example.com"]
    mail = outbox[0]
    assert "https://academie.example.com/reinitialiser-mot-de-passe/" in mail["text"]
    assert "Awa" in mail["html"] and "Choisir un nouveau mot de passe" in mail["html"]


def test_forgot_password_cooldown(client, app, outbox):
    with app.app_context():
        make_user("Awa", "awa@example.com")
    for _ in range(3):
        client.post("/mot-de-passe-oublie", data={"email": "awa@example.com"})
    assert len(outbox) == 1


def test_forgot_password_invalid_email(client, outbox):
    assert client.post("/mot-de-passe-oublie", data={"email": "pas-un-email"}).status_code == 400
    assert outbox == []


def test_reset_password_full_flow(client, app, outbox):
    with app.app_context():
        user_id = make_user("Awa", "awa@example.com")
    client.post("/mot-de-passe-oublie", data={"email": "awa@example.com"})
    token = token_from(outbox[0])
    assert client.get(f"/reinitialiser-mot-de-passe/{token}").status_code == 200
    # mots de passe différents / trop court
    assert client.post(f"/reinitialiser-mot-de-passe/{token}", data={"password": "nouveaumdp1", "password_confirm": "autrechose1"}).status_code == 400
    assert client.post(f"/reinitialiser-mot-de-passe/{token}", data={"password": "court", "password_confirm": "court"}).status_code == 400
    ok = client.post(f"/reinitialiser-mot-de-passe/{token}", data={"password": "nouveaumdp1", "password_confirm": "nouveaumdp1"})
    assert ok.status_code == 302
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user.check_password("nouveaumdp1") and not user.check_password("motdepasse1")
        assert db.session.query(Notification).filter_by(user_id=user_id, title="Mot de passe modifié").count() == 1
    assert len(outbox) == 2 and outbox[1]["subject"] == "Votre mot de passe a été modifié"
    # le lien ne marche qu'une fois
    assert client.get(f"/reinitialiser-mot-de-passe/{token}").status_code == 302
    assert client.post(f"/reinitialiser-mot-de-passe/{token}", data={"password": "encoreautre1", "password_confirm": "encoreautre1"}).status_code == 302
    with app.app_context():
        assert db.session.get(User, user_id).check_password("nouveaumdp1")
    # le nouveau mot de passe permet de se connecter
    assert login(client, "awa@example.com", "nouveaumdp1").status_code == 302


def test_reset_token_invalid_expired_or_tampered(client, app, outbox):
    with app.app_context():
        make_user("Awa", "awa@example.com")
    client.post("/mot-de-passe-oublie", data={"email": "awa@example.com"})
    token = token_from(outbox[0])
    assert client.get("/reinitialiser-mot-de-passe/n-importe-quoi").status_code == 302
    assert client.get(f"/reinitialiser-mot-de-passe/{token}x").status_code == 302
    app.config["PASSWORD_RESET_MAX_AGE"] = -1  # tout lien est expiré
    assert client.get(f"/reinitialiser-mot-de-passe/{token}").status_code == 302


def test_suspended_account_cannot_use_existing_link(client, app, outbox):
    with app.app_context():
        user_id = make_user("Awa", "awa@example.com")
    client.post("/mot-de-passe-oublie", data={"email": "awa@example.com"})
    token = token_from(outbox[0])
    with app.app_context():
        db.session.get(User, user_id).is_active = False
        db.session.commit()
    assert client.get(f"/reinitialiser-mot-de-passe/{token}").status_code == 302


class FakeResponse:
    status = 201

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_brevo_request_format(app, monkeypatch):
    app.config.update(BREVO_API_KEY="cle-secrete", MAIL_SENDER_EMAIL="contact@academie.example.com", MAIL_SENDER_NAME="Académie")
    captured = {}

    def fake_urlopen(request, timeout):
        captured.update(url=request.full_url, headers={k.lower(): v for k, v in request.header_items()}, body=json.loads(request.data), timeout=timeout)
        return FakeResponse()

    monkeypatch.setattr(mailer.urllib.request, "urlopen", fake_urlopen)
    assert mailer.send_email("awa@example.com", "Awa", "Sujet", "<p>Bonjour</p>", "Bonjour") is True
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["headers"]["api-key"] == "cle-secrete"
    body = captured["body"]
    assert body["sender"] == {"name": "Académie", "email": "contact@academie.example.com"}
    assert body["to"] == [{"email": "awa@example.com", "name": "Awa"}]
    assert body["subject"] == "Sujet" and body["htmlContent"] == "<p>Bonjour</p>" and body["textContent"] == "Bonjour"
    assert captured["timeout"] == 15


def test_brevo_errors_never_raise(app, monkeypatch, caplog):
    app.config.update(BREVO_API_KEY="cle", MAIL_SENDER_EMAIL="contact@academie.example.com")

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"message":"unrecognised IP address"}'))

    monkeypatch.setattr(mailer.urllib.request, "urlopen", refuse)
    assert mailer.send_email("a@example.com", "A", "S", "<p>x</p>", "x") is False
    assert "401" in caplog.text and "unrecognised IP" in caplog.text

    def boom(request, timeout):
        raise TimeoutError("délai dépassé")

    monkeypatch.setattr(mailer.urllib.request, "urlopen", boom)
    assert mailer.send_email("a@example.com", "A", "S", "<p>x</p>", "x") is False


def test_no_email_when_brevo_not_configured(app, monkeypatch):
    app.config.update(BREVO_API_KEY="", MAIL_SENDER_EMAIL="")
    monkeypatch.setattr(mailer.urllib.request, "urlopen", lambda *a, **k: pytest.fail("ne doit pas appeler Brevo"))
    assert mailer.send_email("a@example.com", "A", "S", "<p>x</p>", "x") is False
