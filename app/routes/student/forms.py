from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import select
from wtforms import PasswordField, StringField
from wtforms.validators import DataRequired, EqualTo, Length, Optional, Regexp, ValidationError

from app.extensions import db
from app.models import User


def _clean(value):
    return value.strip() if value else value


class ProfileForm(FlaskForm):
    full_name = StringField("Nom complet", filters=[_clean], validators=[
        DataRequired("Veuillez saisir votre nom complet."), Length(min=2, max=150, message="Le nom doit contenir entre 2 et 150 caractères.")])
    phone = StringField("Téléphone", filters=[_clean], validators=[
        Optional(), Length(max=30), Regexp(r"^\+?[0-9 ().-]{6,30}$", message="Numéro de téléphone invalide.")])

    def validate_phone(self, field):
        if field.data:
            other = db.session.scalar(select(User.id).where(User.phone == field.data, User.id != current_user.id))
            if other:
                raise ValidationError("Ce numéro de téléphone est déjà utilisé.")


class PasswordForm(FlaskForm):
    current_password = PasswordField("Mot de passe actuel", validators=[DataRequired("Saisissez votre mot de passe actuel.")])
    new_password = PasswordField("Nouveau mot de passe", validators=[
        DataRequired("Choisissez un nouveau mot de passe."), Length(min=8, max=128, message="Le mot de passe doit contenir au moins 8 caractères.")])
    new_password_confirm = PasswordField("Confirmer le nouveau mot de passe", validators=[
        DataRequired("Confirmez le nouveau mot de passe."), EqualTo("new_password", message="Les deux mots de passe ne correspondent pas.")])

    def validate_current_password(self, field):
        if not current_user.check_password(field.data):
            raise ValidationError("Mot de passe actuel incorrect.")
