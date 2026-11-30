from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, IntegerField, BooleanField, SelectField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

class CourseForm(FlaskForm):
    title = StringField("Titre", validators=[DataRequired(), Length(max=180)])
    slug = StringField("Slug URL", validators=[DataRequired(), Length(max=200)])
    category = StringField("Thématique", validators=[DataRequired(), Length(max=80)])
    short_description = StringField("Description courte", validators=[DataRequired(), Length(max=500)])
    description = TextAreaField("Description complète", validators=[Optional()])
    price_cfa = IntegerField("Prix (FCFA)", validators=[DataRequired(), NumberRange(min=0, max=100000000)])
    level = SelectField("Niveau", choices=[("Débutant","Débutant"),("Intermédiaire","Intermédiaire"),("Avancé","Avancé")])
    published = BooleanField("Publier la formation")

class ModuleForm(FlaskForm):
    title = StringField("Titre du module", validators=[DataRequired(), Length(max=180)])
    description = TextAreaField("Description", validators=[Optional()])

class LessonForm(FlaskForm):
    title = StringField("Titre de la leçon", validators=[DataRequired(), Length(max=180)])
    content = TextAreaField("Contenu pédagogique", validators=[Optional()])
    video_url = StringField("URL vidéo", validators=[Optional(), Length(max=500)])
    resource_url = StringField("Lien ressource", validators=[Optional(), Length(max=500)])
    duration_minutes = IntegerField("Durée (minutes)", validators=[DataRequired(), NumberRange(min=1, max=1000)])

class EnrollmentStatusForm(FlaskForm):
    status = SelectField("Statut", choices=[("pending","En attente"),("active","Actif"),("rejected","Refusé")], validators=[DataRequired()])
