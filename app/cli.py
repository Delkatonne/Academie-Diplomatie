import click
from sqlalchemy import select
from app.extensions import db
from app.models import User
from app.services.roles import DEFAULT_ROLES, ROLE_ADMIN, get_or_create_role


def register_cli(app):
    @app.cli.command("seed-roles")
    def seed_roles():
        """Crée les rôles de base (apprenant, admin)."""
        for name, description in DEFAULT_ROLES.items():
            get_or_create_role(name, description)
        db.session.commit()
        click.echo("Rôles créés : " + ", ".join(DEFAULT_ROLES))

    @app.cli.command("create-admin")
    @click.option("--email", prompt="Adresse e-mail")
    @click.option("--name", "full_name", prompt="Nom complet")
    @click.password_option(confirmation_prompt=True)
    def create_admin(email, full_name, password):
        """Crée un compte administrateur (ou donne le rôle admin à un compte existant)."""
        email = email.strip().lower()
        if len(password) < 8:
            raise click.ClickException("Le mot de passe doit contenir au moins 8 caractères.")
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(full_name=full_name.strip(), email=email)
            user.set_password(password)
            db.session.add(user)
        admin_role = get_or_create_role(ROLE_ADMIN)
        if admin_role not in user.roles:
            user.roles.append(admin_role)
        db.session.commit()
        click.echo(f"Administrateur prêt : {email}")

    @app.cli.command("seed-catalog")
    def seed_catalog():
        """Ajoute trois formations d'exemple et un petit programme initial."""
        from app.models import Course, CourseModule, Lesson
        samples = [
            {
                "title": "Introduction aux Relations internationales",
                "slug": "introduction-relations-internationales",
                "category": "Relations internationales",
                "short_description": "Comprendre les acteurs, les concepts et les dynamiques du système international.",
                "description": "Un parcours introductif pour acquérir les repères fondamentaux des Relations internationales et commencer à analyser les événements mondiaux.",
                "price_cfa": 0, "level": "Débutant",
                "modules": [
                    {"title": "Repères fondamentaux", "description": "Définitions, champs et acteurs", "lessons": [
                        ("Définir les Relations internationales", "Les Relations internationales étudient les interactions entre acteurs de la scène internationale : États, organisations, entreprises, ONG et individus. Elles couvrent les enjeux politiques, économiques, sécuritaires, juridiques, culturels et environnementaux. Elles ne se limitent pas aux guerres ou aux relations entre présidents.", 15),
                        ("Les acteurs internationaux", "Les États sont des acteurs centraux. Les organisations intergouvernementales, ONG, entreprises transnationales, mouvements et individus peuvent aussi influencer les affaires internationales. Leurs ressources, mandats et capacités sont différents.", 20),
                        ("Le système international", "Le système international est composé d'acteurs, d'interactions, de règles, d'institutions et de rapports de force. Le concept d'anarchie décrit l'absence d'autorité mondiale supérieure aux États; il ne signifie pas nécessairement chaos.", 20),
                    ]},
                    {"title": "Interactions et analyse", "description": "Coopération, compétition et conflit", "lessons": [
                        ("Coopération internationale", "La coopération désigne des actions coordonnées pour atteindre des objectifs communs. Elle peut prendre la forme d'accords, de projets, de partage d'informations ou de mécanismes de coordination.", 15),
                        ("Compétition et conflit", "La compétition correspond à une recherche d'avantage ou d'influence. Le conflit apparaît lorsque des intérêts ou objectifs s'opposent et peut aller de tensions à des affrontements. Un État peut coopérer avec un autre sur un dossier et rivaliser sur un autre.", 20),
                        ("Analyser un événement", "Pour analyser un événement : identifier les faits, le contexte, les acteurs, leurs intérêts, leurs moyens, les règles applicables, les conséquences, les options et les incertitudes. Séparer les faits vérifiés des interprétations.", 25),
                    ]},
                ]
            },
            {
                "title": "Les fondamentaux de la Diplomatie", "slug": "fondamentaux-diplomatie", "category": "Diplomatie",
                "short_description": "Découvrir les fonctions, les outils et les pratiques de la diplomatie.",
                "description": "Ce parcours présente la diplomatie comme un instrument de représentation, de communication, de négociation et de gestion pacifique des relations extérieures.",
                "price_cfa": 0, "level": "Débutant",
                "modules": [
                    {"title": "Comprendre la diplomatie", "description": "Définition et fonctions", "lessons": [
                        ("Qu'est-ce que la diplomatie ?", "La diplomatie est la conduite des relations extérieures par la représentation, la communication, la négociation et les autres moyens pacifiques. Elle est un instrument de politique étrangère et ne se limite pas au protocole.", 15),
                        ("Les missions diplomatiques", "Les missions représentent l'État, protègent les intérêts dans le cadre légal, négocient, observent et rapportent, et favorisent les relations amicales. Les fonctions consulaires ont des missions spécifiques envers les ressortissants et les services consulaires.", 20),
                        ("Les outils diplomatiques", "Les outils comprennent rencontres, démarches, notes, communiqués, visites, accords, médiation, conférences, diplomatie publique et canaux officiels. Le canal choisi dépend du but, du niveau et du contexte.", 20),
                    ]},
                    {"title": "Pratique et protocole", "description": "Communication et règles", "lessons": [
                        ("Protocole et préséance", "Le protocole organise les interactions officielles et manifeste le respect. Les titres, rangs, ordre de parole, accueil et usages doivent être vérifiés selon les règles institutionnelles et le contexte.", 15),
                        ("Communication diplomatique", "Une communication diplomatique est précise, mesurée et adaptée au destinataire. Elle doit éviter les ambiguïtés involontaires, vérifier les faits et préserver le canal de dialogue.", 20),
                        ("Préparer une rencontre", "Préparer objectif, participants, ordre du jour, messages clés, questions, documents, protocole, contraintes et suivi. Après la réunion, consigner les décisions, tâches et échéances.", 20),
                    ]},
                ]
            },
            {
                "title": "Les bases de la Géopolitique", "slug": "bases-geopolitique", "category": "Géopolitique",
                "short_description": "Analyser territoires, ressources, puissances, intérêts et rapports de force.",
                "description": "Une initiation à la géopolitique et à la géostratégie, à l'analyse de puissance et à la méthode pour examiner une situation internationale.",
                "price_cfa": 0, "level": "Débutant",
                "modules": [
                    {"title": "Espaces et enjeux", "description": "Territoires et ressources", "lessons": [
                        ("Définition de la géopolitique", "La géopolitique analyse les rapports de pouvoir liés aux espaces, aux territoires, aux frontières, aux ressources et aux positions. Elle doit s'appuyer sur des faits et des sources et éviter les simplifications.", 15),
                        ("Géographie et dépendances", "Les accès maritimes, corridors, infrastructures, ressources, frontières et positions géographiques peuvent créer des opportunités, contraintes et dépendances. La géographie ne détermine pas à elle seule les choix politiques.", 20),
                        ("Géopolitique et géostratégie", "La géopolitique examine les enjeux de pouvoir associés aux espaces. La géostratégie étudie les choix stratégiques associés à ces enjeux, notamment la manière d'utiliser les ressources et positions pour atteindre des objectifs.", 20),
                    ]},
                    {"title": "Puissance et méthode", "description": "Outils de puissance et analyse", "lessons": [
                        ("Les formes de puissance", "La puissance peut être militaire, économique, diplomatique, technologique, culturelle ou institutionnelle. Hard power désigne les moyens de contrainte; soft power l'attraction; smart power une combinaison adaptée.", 20),
                        ("Rapports de force", "Analyser les ressources, capacités, alliances, dépendances, objectifs, contraintes, règles et perceptions des acteurs. Ne pas confondre ressources disponibles et capacité réelle de les mobiliser.", 20),
                        ("Construire une analyse", "Une analyse structurée présente la question, le contexte, les acteurs, les intérêts, les moyens, les rapports de force, les règles, les conséquences, les scénarios et les limites. Les scénarios sont des possibilités, pas des certitudes.", 25),
                    ]},
                ]
            },
        ]
        created = 0
        for sample in samples:
            if db.session.scalar(select(Course.id).where(Course.slug == sample["slug"])):
                continue
            course = Course(title=sample["title"], slug=sample["slug"], category=sample["category"], short_description=sample["short_description"], description=sample["description"], price_cfa=sample["price_cfa"], level=sample["level"], published=True)
            db.session.add(course)
            db.session.flush()
            for module_index, module_data in enumerate(sample["modules"], 1):
                module = CourseModule(course_id=course.id, title=module_data["title"], description=module_data["description"], position=module_index)
                db.session.add(module)
                db.session.flush()
                for lesson_index, (lesson_title, lesson_content, duration) in enumerate(module_data["lessons"], 1):
                    db.session.add(Lesson(module_id=module.id, title=lesson_title, content=lesson_content, duration_minutes=duration, position=lesson_index))
            created += 1
        db.session.commit()
        click.echo(f"Catalogue de démonstration prêt : {created} formation(s) ajoutée(s).")
