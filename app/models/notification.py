from app.extensions import db


class Notification(db.Model):
    """Notification affichée dans l'espace personnel d'un utilisateur."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False, default="")
    link = db.Column(db.String(500), nullable=True)  # chemin interne, ex. /espace-apprenant
    kind = db.Column(db.String(20), nullable=False, default="info")  # info, success, warning
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    read_at = db.Column(db.DateTime(timezone=True), nullable=True)

    user = db.relationship("User", backref=db.backref("notifications", cascade="all, delete-orphan", lazy="dynamic"))
