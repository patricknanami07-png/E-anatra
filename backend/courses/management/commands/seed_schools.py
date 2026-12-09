from django.core.management.base import BaseCommand
from django.utils.text import slugify

from courses.models import Category, School

DISCLAIMER_TRADING = (
    "Le trading comporte un risque élevé de perte en capital. Les formations sont strictement pédagogiques : "
    "elles ne constituent pas des conseils financiers personnalisés et ne garantissent aucun profit."
)
DISCLAIMER_IMPORT = (
    "Les informations réglementaires, douanières et fiscales varient selon les pays : "
    "vérifiez-les auprès des autorités compétentes avant toute commande."
)
DISCLAIMER_REMOTE = (
    "Les plateformes de missions, leurs conditions d'accès, leurs méthodes de paiement et leur disponibilité "
    "dépendent de votre pays : vérifiez-les avant de vous inscrire."
)

SCHOOLS = [
    {
        "name": "École de Trading", "icon": "trending-up", "disclaimer": DISCLAIMER_TRADING,
        "description": "Apprenez les bases et les méthodes d'analyse des marchés financiers, avec simulations pédagogiques.",
        "categories": [
            "Introduction au trading", "Forex", "Cryptomonnaies", "Analyse technique", "Analyse fondamentale",
            "Chandeliers japonais", "Supports et résistances", "Indicateurs techniques", "Gestion du capital",
            "Gestion des risques", "Psychologie du trading", "Stratégies de trading", "Analyse de graphiques",
            "Entraînement sur compte démo",
        ],
    },
    {
        "name": "École de Freelance", "icon": "briefcase", "disclaimer": "",
        "description": "Travaillez en indépendant : profil, prospection, négociation, gestion des clients et des missions.",
        "categories": [
            "Comprendre le freelance", "Création de profil professionnel", "Fiverr", "Upwork", "Prospection de clients",
            "Négociation commerciale", "Gestion des clients", "Gestion de projets", "Data Entry / opérateur de saisie",
            "Assistante virtuelle", "Community Manager", "Social Media Manager", "Transcription audio", "Service client",
            "Création de portfolio", "Rédaction de propositions commerciales", "Facturation et organisation professionnelle",
        ],
    },
    {
        "name": "École d'Importation et Commerce international", "icon": "globe", "disclaimer": DISCLAIMER_IMPORT,
        "description": "Trouvez des fournisseurs, négociez, calculez vos coûts et vos marges, maîtrisez la logistique.",
        "categories": [
            "Introduction à l'importation", "Recherche de fournisseurs", "Alibaba", "1688", "Vérification des fournisseurs",
            "Négociation commerciale", "Commandes internationales", "Transport international", "Logistique",
            "Douanes et formalités", "Calcul des coûts", "Calcul des marges", "Vente et distribution", "Gestion des stocks",
        ],
    },
    {
        "name": "École de Télétravail et Micro-tâches", "icon": "laptop", "disclaimer": DISCLAIMER_REMOTE,
        "description": "Découvrez les métiers à distance et les petites missions numériques, et organisez votre travail.",
        "categories": [
            "Introduction au télétravail", "Transcription audio", "Data Annotation", "Web Research", "Collecte de données",
            "Modération de contenu", "Évaluation de résultats de recherche", "Service client à distance", "Saisie de données",
            "Assistance en ligne", "Organisation du travail à distance", "Gestion du temps",
            "Recherche de plateformes de missions",
        ],
    },
    {
        "name": "École d'Informatique et Bureautique", "icon": "monitor", "disclaimer": "",
        "description": "Acquérez les compétences informatiques essentielles : Windows, Office, Google, sécurité et IA.",
        "categories": [
            "Initiation à l'informatique", "Utilisation de Windows", "Gestion des fichiers et dossiers", "Navigation Internet",
            "Sécurité informatique", "Word", "Excel", "PowerPoint", "Google Docs", "Google Sheets", "Gmail",
            "Outils collaboratifs", "Intelligence artificielle", "Utilisation de ChatGPT", "Productivité numérique",
        ],
    },
]


class Command(BaseCommand):
    help = "Crée les 5 écoles et leurs catégories (idempotent : ne modifie jamais l'existant)."

    def handle(self, *args, **options):
        created_schools = created_categories = 0
        for school_order, data in enumerate(SCHOOLS, start=1):
            school, created = School.objects.get_or_create(
                slug=slugify(data["name"])[:140],
                defaults={
                    "name": data["name"], "icon": data["icon"], "description": data["description"],
                    "disclaimer": data["disclaimer"], "order": school_order,
                },
            )
            created_schools += created
            used = set(school.categories.values_list("slug", flat=True))
            for cat_order, name in enumerate(data["categories"], start=1):
                slug = slugify(name)[:140]
                if slug in used:
                    continue
                Category.objects.create(school=school, name=name, slug=slug, order=cat_order)
                used.add(slug)
                created_categories += 1
        self.stdout.write(self.style.SUCCESS(f"Écoles créées : {created_schools}, catégories créées : {created_categories}"))
