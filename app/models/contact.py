from app.extensions import db


class ContactMessage(db.Model):
    """Message envoyé depuis le formulaire de la page Contact."""

    __tablename__ = "contact_messages"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=True)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="new")  # new, read, done
    # Renseigné si l'expéditeur était connecté.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    handled_at = db.Column(db.DateTime(timezone=True), nullable=True)

    user = db.relationship("User")
