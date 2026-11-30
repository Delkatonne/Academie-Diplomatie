# Académie de Diplomatie — plateforme de formation (Flask)

Plateforme web de cours en Relations internationales, Diplomatie et Géopolitique.

## Technologies
- Python / Flask
- PostgreSQL, SQLAlchemy, Flask-Migrate
- Flask-Login pour l'authentification
- Flask-WTF / CSRF
- HTML, CSS et JavaScript

## Fonctionnalités codées dans cette version
### Public
- Accueil responsive
- Catalogue dynamique de formations publiées
- Recherche et filtre par catégorie
- Page détail avec programme et prix

### Comptes
- Inscription et connexion
- Hashage des mots de passe
- Se souvenir de moi
- Déconnexion POST protégée CSRF

### Apprenant
- Espace personnel
- Demande d'inscription aux formations
- Inscription automatique aux formations gratuites
- Inscription payante en attente de validation manuelle
- Accès aux cours uniquement si inscription active
- Modules et leçons
- Leçon texte, lien vidéo/ressource
- Marquer une leçon terminée et suivi de progression

### Administrateur
- Tableau de bord et liste des utilisateurs
- Création, modification, publication et suppression de formations
- Ajout, modification et suppression de modules
- Ajout, modification et suppression de leçons
- Gestion des demandes d'inscription : en attente, actif, refusé
- Validation manuelle de l'accès après vérification du paiement

## Installation (Windows, commandes à exécuter dans le dossier du projet)
1. Créer un environnement : `python -m venv venv`
2. Activer : `venv\\Scripts\\activate`
3. Installer : `python -m pip install -r requirements.txt`
4. Copier le modèle de variables : `copy .env.example .env`
5. Remplir localement `SECRET_KEY` et `DB_PASSWORD` dans `.env`. Ne jamais envoyer ce fichier.
6. Migrations : `flask db upgrade`
7. Créer rôles : `flask seed-roles`
8. Créer l'administrateur : `flask create-admin`
9. Lancer le serveur : `python run.py`

## Catalogue d'exemple
Pour créer 3 formations de démonstration avec modules et leçons déjà renseignés :
`flask seed-catalog`

Cette commande est idempotente : elle n'ajoute pas de doublons si les slugs sont déjà présents.

## Routes principales
- `/` : accueil
- `/formations` : catalogue
- `/formations/<slug>` : détail de formation
- `/inscription`, `/connexion`, `/deconnexion` : compte
- `/espace-apprenant` : tableau de bord apprenant
- `/apprendre/<slug>` : programme d'une formation (inscription active requise)
- `/lecon/<id>` : contenu d'une leçon (inscription active requise)
- `/admin/` : administration
- `/admin/formations` : gestion catalogue
- `/admin/inscriptions` : gestion des accès

## Tests
`python -m pip install -r requirements-dev.txt`
`python -m pytest`

Les tests couvrent pages publiques, inscription/connexion, catalogue, demande d'inscription gratuite/payante, protection des leçons et progression, et accès administrateur.

## Limites à terminer avant une mise en production
- Paiement en ligne Mobile Money / carte et webhook de confirmation : pas connecté; les accès payants sont validés manuellement par l'administrateur.
- Quiz et examens en ligne.
- Attestations / certificats.
- Récupération du mot de passe et vérification e-mail.
- Téléversement et téléchargement de documents privés avec contrôle d'accès (le champ lien ressource actuel est un lien externe).
- Protection/streaming vidéo avancé.
- Anti-bruteforce / limitation des tentatives de connexion.
- Tests sur l'environnement Windows/PostgreSQL de l'utilisateur, revue sécurité et déploiement HTTPS.

## Sécurité
- Le `.env` est exclu de l'archive et du dépôt.
- Ne pas partager les secrets de connexion.
- En production : `FLASK_DEBUG=0`, `SESSION_COOKIE_SECURE=1`, HTTPS et serveur WSGI.
