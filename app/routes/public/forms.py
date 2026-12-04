from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Email, Length, Optional, Regexp

SUBJECTS = [
    "Question sur une formation",
    "Inscription ou paiement",
    "Problème technique",
    "Partenariat",
    "Autre demande",
]


def _clean(value):
    return value.strip() if value else value


class ContactForm(FlaskForm):
    full_name = StringField("Nom complet", filters=[_clean], validators=[
        DataRequired("Veuillez saisir votre nom."), Length(min=2, max=150, message="Le nom doit contenir entre 2 et 150 caractères.")])
    email = StringField("Adresse e-mail", filters=[lambda v: v.strip().lower() if v else v], validators=[
        DataRequired("Veuillez saisir votre adresse e-mail."), Email("Adresse e-mail invalide."), Length(max=255)])
    phone = StringField("Téléphone (facultatif)", filters=[_clean], validators=[
        Optional(), Length(max=30), Regexp(r"^\+?[0-9 ().-]{6,30}$", message="Numéro de téléphone invalide.")])
    subject = SelectField("Sujet", choices=[(s, s) for s in SUBJECTS], validators=[DataRequired()])
    message = TextAreaField("Votre message", filters=[_clean], validators=[
        DataRequired("Veuillez écrire votre message."), Length(min=10, max=3000, message="Le message doit contenir entre 10 et 3000 caractères.")])
    # Champ piège : invisible pour les humains, rempli par les robots.
    website = StringField("Site web", validators=[Optional(), Length(max=200)])
