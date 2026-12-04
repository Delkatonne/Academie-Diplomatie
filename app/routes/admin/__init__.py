from flask import Blueprint

bp = Blueprint("admin", __name__, url_prefix="/admin")

from app.routes.admin import views  # noqa: E402,F401
from app.routes.admin import inbox  # noqa: E402,F401
