"""Envoi d'e-mails transactionnels avec l'API HTTP de Brevo (https://developers.brevo.com).

On utilise l'API (HTTPS, port 443) et non le SMTP : l'offre gratuite de Render bloque les ports SMTP.
Aucune dépendance supplémentaire : uniquement la bibliothèque standard.
"""
import json
import logging
import urllib.error
import urllib.request

from flask import current_app

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
logger = logging.getLogger(__name__)


def mail_configured():
    return bool(current_app.config.get("BREVO_API_KEY") and current_app.config.get("MAIL_SENDER_EMAIL"))


def send_email(to_email, to_name, subject, html, text):
    """Envoie un e-mail. Retourne True si Brevo l'a accepté, False sinon (l'erreur est écrite dans les logs).

    Ne lève jamais d'exception : un problème d'envoi ne doit pas faire planter la page.
    """
    config = current_app.config
    if not mail_configured():
        logger.warning("E-mail non envoyé à %s : BREVO_API_KEY ou MAIL_SENDER_EMAIL n'est pas défini.", to_email)
        return False
    payload = {
        "sender": {"name": config.get("MAIL_SENDER_NAME") or "Académie de Diplomatie", "email": config["MAIL_SENDER_EMAIL"]},
        "to": [{"email": to_email, "name": to_name or to_email}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
    }
    request = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"api-key": config["BREVO_API_KEY"], "accept": "application/json", "content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError as error:
        # Brevo explique la cause dans le corps de la réponse (clé invalide, expéditeur non validé, IP non autorisée...).
        detail = error.read().decode("utf-8", "replace")[:300]
        logger.error("Brevo a refusé l'e-mail (HTTP %s) : %s", error.code, detail)
    except Exception as error:  # réseau, délai dépassé...
        logger.error("Envoi d'e-mail impossible : %s", error)
    return False
