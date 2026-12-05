import os
from datetime import timedelta

from dotenv import load_dotenv
from sqlalchemy import URL

load_dotenv()


def _database_uri():
    """URL de la base PostgreSQL.

    Priorité à DATABASE_URL (variable standard sur Render, Neon, Supabase...).
    Sinon, on reconstruit l'URL à partir de DB_HOST / DB_USER / etc. (usage local).
    """
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        # Render/Heroku donnent "postgres://..." ; SQLAlchemy + psycopg 3
        # attend "postgresql+psycopg://...".
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    host = os.getenv("DB_HOST", "localhost")
    is_local = host in ("localhost", "127.0.0.1", "::1")
    # SSL obligatoire pour une base distante ; "prefer" en local.
    sslmode = os.getenv("DB_SSLMODE", "prefer" if is_local else "require")

    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("DB_USER", "academie_app"),
        password=os.getenv("DB_PASSWORD", ""),
        host=host,
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "academie_diplomatie"),
        query={"sslmode": sslmode},
    ).render_as_string(hide_password=False)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        # Teste la connexion avant usage (évite les connexions mortes).
        "pool_pre_ping": True,
        "pool_recycle": 280,
        # Sans ce délai, une base injoignable bloque le worker jusqu'au
        # WORKER TIMEOUT de gunicorn. Ici on obtient une erreur claire.
        # (modifiable avec DB_CONNECT_TIMEOUT ; Neon peut mettre quelques secondes
        # à se réveiller quand la base est en veille).
        "connect_args": {"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "20"))},
    }

    # Cookies de session et "Se souvenir de moi"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_DURATION = timedelta(days=30)

    # Coordonnées affichées sur la page Contact et dans le pied de page.
    # Renseignez-les dans les variables d'environnement ; celles qui sont vides ne s'affichent pas.
    CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "").strip()
    CONTACT_PHONE = os.getenv("CONTACT_PHONE", "").strip()
    CONTACT_WHATSAPP = os.getenv("CONTACT_WHATSAPP", "").strip()  # format international : +229...
    CONTACT_ADDRESS = os.getenv("CONTACT_ADDRESS", "").strip()

    # Adresse publique du site, utilisée dans les liens des e-mails (ex. https://academie-diplomatie.onrender.com).
    SITE_URL = os.getenv("SITE_URL", "").strip().rstrip("/")

    # E-mails envoyés avec l'API Brevo (HTTPS : fonctionne sur l'offre gratuite de Render,
    # qui bloque le SMTP). Si BREVO_API_KEY est vide, aucun e-mail n'est envoyé.
    BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
    MAIL_SENDER_EMAIL = os.getenv("MAIL_SENDER_EMAIL", "").strip()   # expéditeur validé dans Brevo
    MAIL_SENDER_NAME = os.getenv("MAIL_SENDER_NAME", "Académie de Diplomatie").strip()
    PASSWORD_RESET_MAX_AGE = int(os.getenv("PASSWORD_RESET_MAX_AGE", "3600"))  # validité du lien, en secondes

    # Le jeton CSRF expire avec la session (évite les erreurs sur une page restée ouverte)
    WTF_CSRF_TIME_LIMIT = None
