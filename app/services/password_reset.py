"""Jetons de réinitialisation de mot de passe et e-mails associés."""
import hashlib
from html import escape

from flask import current_app, request, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select

from app.extensions import db
from app.models import User
from app.services.mailer import send_email

_SALT = "reinitialisation-mot-de-passe"


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=_SALT)


def _fingerprint(user):
    # Lié à l'ancien mot de passe : le lien cesse de fonctionner dès que le mot de passe change.
    return hashlib.sha256(user.password_hash.encode("utf-8")).hexdigest()[:20]


def make_token(user):
    return _serializer().dumps({"id": user.id, "h": _fingerprint(user)})


def user_from_token(token):
    """Retourne l'utilisateur si le lien est valide, non expiré et pas déjà utilisé ; sinon None."""
    try:
        data = _serializer().loads(token, max_age=current_app.config.get("PASSWORD_RESET_MAX_AGE", 3600))
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("id")) if isinstance(data, dict) else None
    if user is None or not user.is_active or data.get("h") != _fingerprint(user):
        return None
    return user


def _site_url():
    # SITE_URL évite qu'un en-tête « Host » falsifié ne serve à fabriquer de faux liens.
    return current_app.config.get("SITE_URL") or request.url_root.rstrip("/")


def reset_link(user):
    return _site_url() + url_for("auth.reset_password", token=make_token(user))


def _layout(title, body_html):
    return (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:560px;margin:0 auto;color:#1f2d3a">'
        '<div style="background:#0d2a3a;padding:18px 24px;border-radius:10px 10px 0 0">'
        '<span style="color:#fff;font-size:18px;font-weight:bold">Académie de Diplomatie</span></div>'
        '<div style="border:1px solid #e1e8ee;border-top:0;padding:26px 24px;border-radius:0 0 10px 10px;line-height:1.6">'
        f'<h2 style="margin:0 0 14px;font-size:20px">{escape(title)}</h2>{body_html}</div></div>'
    )


def send_reset_email(user):
    link = reset_link(user)
    minutes = max(1, current_app.config.get("PASSWORD_RESET_MAX_AGE", 3600) // 60)
    name = escape(user.full_name)
    html = _layout("Réinitialisation de votre mot de passe", (
        f"<p>Bonjour {name},</p>"
        "<p>Vous avez demandé à réinitialiser le mot de passe de votre compte. Cliquez sur le bouton ci-dessous pour en choisir un nouveau :</p>"
        f'<p style="margin:24px 0"><a href="{escape(link)}" style="background:#16807f;color:#fff;text-decoration:none;padding:12px 22px;border-radius:8px;font-weight:bold;display:inline-block">Choisir un nouveau mot de passe</a></p>'
        f"<p>Ce lien est valable {minutes} minutes et ne peut servir qu'une seule fois.</p>"
        f'<p style="font-size:12px;color:#6b7a88">Si le bouton ne fonctionne pas, copiez ce lien dans votre navigateur :<br>{escape(link)}</p>'
        "<p>Si vous n'êtes pas à l'origine de cette demande, ignorez simplement ce message : votre mot de passe reste inchangé.</p>"
    ))
    text = (
        f"Bonjour {user.full_name},\n\n"
        "Vous avez demandé à réinitialiser le mot de passe de votre compte. Ouvrez ce lien pour en choisir un nouveau :\n"
        f"{link}\n\n"
        f"Ce lien est valable {minutes} minutes et ne peut servir qu'une seule fois.\n"
        "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message : votre mot de passe reste inchangé.\n"
    )
    return send_email(user.email, user.full_name, "Réinitialisation de votre mot de passe", html, text)


def send_password_changed_email(user):
    name = escape(user.full_name)
    html = _layout("Votre mot de passe a été modifié", (
        f"<p>Bonjour {name},</p>"
        "<p>Le mot de passe de votre compte vient d'être modifié.</p>"
        "<p>Si vous êtes à l'origine de ce changement, vous n'avez rien à faire. "
        "Sinon, réinitialisez-le immédiatement depuis la page de connexion (« Mot de passe oublié ») et contactez-nous.</p>"
    ))
    text = (
        f"Bonjour {user.full_name},\n\nLe mot de passe de votre compte vient d'être modifié.\n"
        "Si ce n'est pas vous, réinitialisez-le immédiatement depuis la page de connexion (« Mot de passe oublié ») et contactez-nous.\n"
    )
    return send_email(user.email, user.full_name, "Votre mot de passe a été modifié", html, text)
