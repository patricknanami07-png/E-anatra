"""Crée des formations de démarrage (une par école), publiées et gratuites.

Idempotent : une formation dont le slug existe déjà n'est jamais modifiée.
Lancé au démarrage uniquement si SEED_DEMO_COURSES=1 (voir entrypoint.sh).
Modifiables ou supprimables ensuite depuis /admin/.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from courses.models import Category, Chapter, Course, CourseStatus, Lesson, LessonType, Level, Module

COURSES = [
    {
        "school": "École d'Informatique et Bureautique",
        "category": "Initiation à l'informatique",
        "slug": "initiation-informatique-debutant",
        "title": "Initiation à l'informatique pour débutants",
        "summary": "Comprendre l'ordinateur, le téléphone et Internet, et s'en servir en toute confiance et en sécurité.",
        "description": "Une formation pas à pas pour celles et ceux qui n'ont jamais (ou peu) utilisé un ordinateur. Aucune connaissance préalable n'est nécessaire.",
        "objectives": "- Connaître les éléments d'un ordinateur\n- Organiser ses fichiers et dossiers\n- Naviguer sur Internet et chercher une information\n- Protéger ses comptes avec de bons mots de passe",
        "prerequisites": "Aucun. Avoir accès à un ordinateur ou à un téléphone est un plus.",
        "skills": "Utilisation de base de l'ordinateur, organisation de fichiers, navigation web, hygiène numérique",
        "success_criteria": "Savoir créer, renommer et retrouver un fichier, effectuer une recherche web et créer un mot de passe solide.",
        "level": Level.DEBUTANT,
        "modules": [
            {
                "title": "Découvrir l'ordinateur",
                "chapters": [{
                    "title": "Les bases",
                    "lessons": [
                        ("Les éléments d'un ordinateur", 8, "# Les éléments d'un ordinateur\n\nUn ordinateur est composé de **matériel** (ce que l'on peut toucher) et de **logiciels** (les programmes qui le font fonctionner).\n\n## Le matériel\n\n- **L'unité centrale** (ou le boîtier d'un ordinateur portable) : le « cerveau » qui calcule.\n- **L'écran** : affiche ce que fait l'ordinateur.\n- **Le clavier et la souris** : servent à lui donner des ordres.\n- **Le stockage** (disque dur ou SSD) : conserve vos fichiers même quand l'ordinateur est éteint.\n- **La mémoire (RAM)** : la table de travail temporaire de l'ordinateur.\n\n## Les logiciels\n\nLe **système d'exploitation** (par exemple Windows) est le logiciel principal : il permet de lancer les autres programmes (navigateur, traitement de texte, etc.).\n\n## À retenir\n\nSans logiciel, le matériel ne sert à rien ; sans matériel, les logiciels n'ont nulle part où fonctionner."),
                        ("Allumer, utiliser et éteindre correctement", 7, "# Allumer, utiliser et éteindre correctement\n\n## Allumer\n\n1. Branchez l'ordinateur (ou vérifiez la batterie).\n2. Appuyez une fois sur le bouton d'alimentation.\n3. Attendez l'écran d'accueil et connectez-vous avec votre session.\n\n## Utiliser la souris\n\n- **Clic gauche** : sélectionner ou ouvrir.\n- **Clic droit** : afficher un menu d'actions.\n- **Double-clic** : ouvrir un fichier ou un dossier.\n\n## Éteindre\n\nN'éteignez jamais en débranchant ! Utilisez le menu **Démarrer**, puis **Arrêter**. Cela permet à l'ordinateur d'enregistrer ses données et évite les pannes.\n\n## Exercice\n\nAllumez votre ordinateur, ouvrez puis refermez trois programmes, puis éteignez-le correctement."),
                    ],
                }],
            },
            {
                "title": "Fichiers, Internet et sécurité",
                "chapters": [{
                    "title": "Se débrouiller au quotidien",
                    "lessons": [
                        ("Organiser ses fichiers et dossiers", 10, "# Organiser ses fichiers et dossiers\n\nUn **fichier** est un document (lettre, photo, vidéo…). Un **dossier** est une boîte qui range des fichiers.\n\n## Bonnes habitudes\n\n- Donnez des noms clairs : *Facture-electricite-janvier* plutôt que *Document1*.\n- Créez un dossier par thème : Travail, Photos, Études.\n- Évitez de tout laisser sur le Bureau.\n\n## Actions de base\n\n1. **Créer un dossier** : clic droit > Nouveau > Dossier.\n2. **Renommer** : clic droit > Renommer.\n3. **Copier / coller** : Ctrl+C puis Ctrl+V.\n4. **Rechercher** : utilisez la barre de recherche de l'explorateur de fichiers.\n\n## Sauvegarde\n\nFaites régulièrement une copie de vos fichiers importants sur une clé USB ou un service en ligne : un ordinateur peut tomber en panne à tout moment."),
                        ("Naviguer sur Internet et se protéger", 12, "# Naviguer sur Internet et se protéger\n\n## Chercher une information\n\nOuvrez un navigateur (Chrome, Edge, Firefox) puis tapez vos mots-clés dans la barre de recherche. Comparez plusieurs sources avant de croire une information.\n\n## Reconnaître les pièges\n\n- Méfiez-vous des messages qui promettent de l'argent facile ou vous pressent d'agir.\n- Ne donnez **jamais** votre mot de passe ou un code reçu par SMS à quelqu'un d'autre.\n- Vérifiez l'adresse du site avant de saisir des informations personnelles.\n\n## Un bon mot de passe\n\n- Au moins 12 caractères.\n- Un mot de passe différent pour chaque compte important.\n- Mélangez lettres, chiffres et symboles, ou utilisez une phrase longue facile à retenir pour vous.\n- Activez la **validation en deux étapes** quand elle existe.\n\n## À retenir\n\nLa sécurité repose surtout sur de bonnes habitudes : prudence, mises à jour et mots de passe solides."),
                    ],
                }],
            },
        ],
    },
    {
        "school": "École de Freelance",
        "category": "Comprendre le freelance",
        "slug": "demarrer-comme-freelance",
        "title": "Démarrer comme freelance",
        "summary": "Comprendre le métier d'indépendant, choisir un service à vendre et trouver ses premiers clients.",
        "description": "Cette formation présente les fondamentaux du travail en freelance : définir son offre, construire un profil crédible, prospecter et fixer ses prix.",
        "objectives": "- Comprendre ce que signifie travailler en indépendant\n- Choisir et formuler une offre de service claire\n- Créer un profil et un portfolio convaincants\n- Trouver ses premiers clients et fixer un tarif",
        "prerequisites": "Une compétence à proposer (rédaction, saisie, design, traduction, assistance…) et un accès à Internet.",
        "skills": "Positionnement, prospection, communication client, gestion de tarifs",
        "success_criteria": "Avoir une offre rédigée en une phrase, un profil prêt à publier et une liste de 10 clients potentiels.",
        "level": Level.DEBUTANT,
        "modules": [
            {
                "title": "Bien se préparer",
                "chapters": [{
                    "title": "Comprendre le freelance",
                    "lessons": [
                        ("Freelance : avantages et réalités", 8, "# Freelance : avantages et réalités\n\nÊtre freelance, c'est vendre un service à plusieurs clients, sans être salarié d'une seule entreprise.\n\n## Avantages\n\n- Liberté d'organiser son temps et ses clients.\n- Possibilité de travailler à distance.\n- Revenus qui peuvent évoluer avec votre expérience.\n\n## Réalités à connaître\n\n- Les revenus ne sont **pas réguliers** au début : prévoyez une réserve.\n- Vous gérez tout : prospection, travail, facturation, relation client.\n- Il faut construire sa réputation, ce qui prend du temps.\n\n## Question à vous poser\n\nQuel service puis-je proposer dès maintenant, même simple, et à qui pourrait-il être utile ?"),
                        ("Choisir et formuler son offre", 10, "# Choisir et formuler son offre\n\nUne offre claire se comprend en une phrase.\n\n## La formule\n\n**J'aide [type de client] à [obtenir un résultat] grâce à [mon service].**\n\nExemple : *J'aide les petites boutiques en ligne à gagner du temps grâce à la saisie rapide et fiable de leurs fiches produits.*\n\n## Étapes\n\n1. Listez vos compétences (même scolaires ou personnelles).\n2. Repérez celles pour lesquelles des gens paieraient.\n3. Choisissez **une seule** offre pour démarrer.\n4. Rédigez-la avec la formule ci-dessus.\n\n## Exercice\n\nÉcrivez trois versions de votre offre et gardez la plus claire."),
                    ],
                }],
            },
            {
                "title": "Trouver des clients",
                "chapters": [{
                    "title": "Profil, prospection et prix",
                    "lessons": [
                        ("Créer un profil et un portfolio", 10, "# Créer un profil et un portfolio\n\n## Un profil efficace\n\n- Une photo nette et sobre.\n- Un titre qui dit exactement ce que vous faites.\n- Une description centrée sur **le bénéfice pour le client**, pas sur vous.\n- Des preuves : exemples de travaux, témoignages, résultats.\n\n## Pas d'expérience ? Créez vos preuves\n\n- Réalisez 2 ou 3 exemples fictifs ou bénévoles pour des proches.\n- Présentez-les dans un petit portfolio (un dossier en ligne ou un document PDF).\n\n## À éviter\n\nNe copiez jamais le travail d'un autre et n'inventez pas d'expériences : votre crédibilité est votre principal atout."),
                        ("Prospecter et fixer ses prix", 12, "# Prospecter et fixer ses prix\n\n## Prospecter\n\n1. Dressez une liste de 10 clients potentiels.\n2. Écrivez un message court : qui vous êtes, ce que vous proposez, ce que cela leur apporte, et une proposition simple (un échantillon, un appel).\n3. Relancez poliment après quelques jours.\n\n## Fixer son prix\n\nTrois repères :\n\n- le temps nécessaire au travail,\n- la valeur du résultat pour le client,\n- les prix pratiqués pour des services comparables.\n\nPour calculer un tarif horaire minimum, partez de votre revenu mensuel souhaité, ajoutez vos charges, et divisez par le nombre d'heures réellement facturables (souvent moins que les heures travaillées).\n\n## Bonne pratique\n\nConfirmez toujours par écrit le contenu, le délai et le prix avant de commencer."),
                    ],
                }],
            },
        ],
    },
    {
        "school": "École d'Importation et Commerce international",
        "category": "Introduction à l'importation",
        "slug": "introduction-importation",
        "title": "Introduction à l'importation",
        "summary": "Les étapes d'une importation, du choix du produit à la livraison, et comment calculer son coût réel.",
        "description": "Une première approche structurée du commerce international pour les personnes qui veulent importer des produits et les revendre.",
        "objectives": "- Comprendre le parcours d'une importation\n- Choisir un produit et évaluer la demande\n- Calculer le coût de revient et la marge\n- Éviter les erreurs fréquentes avec les fournisseurs",
        "prerequisites": "Aucun. Des notions de calcul (pourcentages) sont utiles.",
        "skills": "Sourcing, calcul de coûts, évaluation de risques",
        "success_criteria": "Savoir calculer le coût de revient complet d'un produit et en déduire un prix de vente et une marge.",
        "level": Level.DEBUTANT,
        "modules": [
            {
                "title": "Comprendre l'importation",
                "chapters": [{
                    "title": "Le parcours d'une commande",
                    "lessons": [
                        ("Les étapes d'une importation", 9, "# Les étapes d'une importation\n\n1. **Choisir le produit** et vérifier qu'il se vend dans votre marché.\n2. **Trouver des fournisseurs** et comparer les offres.\n3. **Vérifier le fournisseur** (références, avis, échantillon).\n4. **Négocier** prix, quantité minimale, délais, conditions de paiement.\n5. **Commander** et suivre la production.\n6. **Transporter** la marchandise (maritime ou aérien).\n7. **Dédouaner** : formalités, droits et taxes.\n8. **Recevoir, stocker et vendre.**\n\n## Important\n\nLes règles (produits interdits, taxes, documents) **varient selon les pays** : renseignez-vous toujours auprès des autorités ou d'un transitaire avant de commander."),
                        ("Choisir un produit et un fournisseur", 11, "# Choisir un produit et un fournisseur\n\n## Choisir un produit\n\n- Un besoin réel et régulier dans votre zone.\n- Un produit facile à transporter et peu fragile au début.\n- Une marge suffisante après tous les frais.\n\n## Comparer les fournisseurs\n\nDemandez à **au moins trois** fournisseurs : prix, quantité minimale (MOQ), délai, qualité, conditions de paiement.\n\n## Vérifier avant de payer\n\n- Commandez d'abord un **échantillon**.\n- Méfiez-vous d'un prix très inférieur aux autres.\n- Gardez toutes les conversations et confirmations écrites.\n- Évitez de payer de grosses sommes sans garantie ni moyen de paiement protégé."),
                    ],
                }],
            },
            {
                "title": "Coûts et marges",
                "chapters": [{
                    "title": "Calculer pour décider",
                    "lessons": [
                        ("Calculer le coût de revient", 10, "# Calculer le coût de revient\n\nLe prix de l'usine n'est qu'une partie du coût.\n\n## Additionnez tout\n\n- Prix d'achat du produit\n- Transport international\n- Droits de douane et taxes\n- Frais de transitaire / dédouanement\n- Transport local, stockage\n- Frais de paiement et de change\n\n**Coût de revient total ÷ nombre d'unités = coût de revient unitaire.**\n\n## Exemple simplifié\n\n- Achat : 500 unités à 2 000 Ar = 1 000 000 Ar\n- Transport + taxes + frais : 400 000 Ar\n- Total : 1 400 000 Ar, soit **2 800 Ar par unité**\n\n(Les chiffres sont fictifs, uniquement pour illustrer le calcul.)"),
                        ("Prix de vente et marge", 8, "# Prix de vente et marge\n\n## Formules\n\n- **Marge brute** = prix de vente − coût de revient.\n- **Taux de marge** = marge ÷ coût de revient × 100.\n\n## Exemple\n\nCoût de revient unitaire : 2 800 Ar. Prix de vente : 4 200 Ar.\n\nMarge = 1 400 Ar ; taux de marge = 1 400 ÷ 2 800 × 100 = **50 %**.\n\n## Pensez aussi à\n\n- Les invendus et les pertes.\n- Vos frais de vente (publicité, déplacements).\n- Votre trésorerie : l'argent est immobilisé tant que le stock n'est pas vendu.\n\nCommencez par une **petite commande test** avant d'investir davantage."),
                    ],
                }],
            },
        ],
    },
    {
        "school": "École de Télétravail et Micro-tâches",
        "category": "Introduction au télétravail",
        "slug": "reussir-teletravail",
        "title": "Réussir en télétravail",
        "summary": "S'organiser, rester productif et communiquer efficacement quand on travaille à distance.",
        "description": "Les bonnes pratiques pour travailler depuis chez soi : espace de travail, gestion du temps, communication et repérage de missions fiables.",
        "objectives": "- Aménager un espace et une routine de travail\n- Gérer son temps et ses priorités\n- Communiquer clairement à distance\n- Repérer les offres fiables et éviter les arnaques",
        "prerequisites": "Un appareil connecté à Internet.",
        "skills": "Organisation, gestion du temps, communication écrite, prudence en ligne",
        "success_criteria": "Disposer d'un planning hebdomadaire réaliste et savoir reconnaître au moins cinq signes d'offre frauduleuse.",
        "level": Level.DEBUTANT,
        "modules": [
            {
                "title": "S'organiser à distance",
                "chapters": [{
                    "title": "Espace, temps et priorités",
                    "lessons": [
                        ("Créer son espace et sa routine", 8, "# Créer son espace et sa routine\n\n## L'espace\n\n- Un endroit calme, éclairé, avec une chaise confortable.\n- Séparez autant que possible l'espace de travail de l'espace de repos.\n\n## La routine\n\n- Fixez des **horaires** de début et de fin.\n- Prévoyez des pauses régulières.\n- Préparez votre journée la veille : trois tâches importantes maximum.\n\n## Équipement minimum\n\nUne connexion stable, un chargeur ou une solution de secours en cas de coupure d'électricité, et un casque si vous participez à des appels."),
                        ("Gérer son temps et ses priorités", 10, "# Gérer son temps et ses priorités\n\n## La méthode simple\n\n1. Notez toutes vos tâches.\n2. Classez-les : **urgent/important**, **important**, **secondaire**.\n3. Traitez d'abord ce qui est à la fois urgent et important.\n4. Regroupez les tâches courtes.\n\n## Travailler par blocs\n\nTravaillez 25 à 50 minutes sans distraction, puis faites 5 à 10 minutes de pause. Coupez les notifications pendant les blocs.\n\n## Faire le bilan\n\nChaque fin de semaine, notez ce qui a fonctionné et ce que vous allez changer la semaine suivante."),
                    ],
                }],
            },
            {
                "title": "Communiquer et se protéger",
                "chapters": [{
                    "title": "Travailler avec les autres, en sécurité",
                    "lessons": [
                        ("Bien communiquer à distance", 9, "# Bien communiquer à distance\n\nÀ distance, **l'écrit** remplace les conversations de couloir.\n\n## Règles utiles\n\n- Soyez précis : qui, quoi, pour quand.\n- Reformulez les consignes pour vérifier que vous avez bien compris.\n- Prévenez **tôt** en cas de retard ou de difficulté.\n- Confirmez par écrit les décisions importantes.\n\n## Modèle de message\n\n*Bonjour, je confirme que je vous envoie le document finalisé jeudi avant 17 h. Dites-moi si vous souhaitez un autre format. Cordialement.*"),
                        ("Repérer les offres frauduleuses", 10, "# Repérer les offres frauduleuses\n\nLe travail en ligne attire malheureusement des arnaqueurs.\n\n## Signaux d'alerte\n\n- On vous demande de **payer** pour obtenir un emploi ou « débloquer » un compte.\n- Des gains énormes pour très peu d'effort.\n- Recrutement uniquement par messagerie, sans entreprise identifiable.\n- On vous demande de recevoir de l'argent et de le renvoyer.\n- Pression pour agir vite ou garder le secret.\n\n## Réflexes\n\n- Cherchez l'entreprise, son site officiel et des avis indépendants.\n- Ne communiquez jamais vos codes, mots de passe ou pièces d'identité sans certitude.\n- En cas de doute, demandez l'avis d'une personne de confiance.\n\nLes plateformes et leurs conditions dépendent de votre pays : vérifiez-les avant de vous inscrire."),
                    ],
                }],
            },
        ],
    },
    {
        "school": "École de Trading",
        "category": "Introduction au trading",
        "slug": "introduction-trading-pedagogique",
        "title": "Introduction au trading : les bases et les risques",
        "summary": "Comprendre comment fonctionnent les marchés, lire un graphique simple et surtout gérer le risque.",
        "description": "Formation strictement pédagogique : elle présente le vocabulaire, le fonctionnement des marchés et la gestion du risque. Elle ne constitue pas un conseil financier et ne promet aucun gain.",
        "objectives": "- Comprendre ce qu'est un marché financier et un ordre\n- Lire un graphique en chandeliers de base\n- Mesurer et limiter le risque d'une position\n- S'entraîner sans argent réel sur un compte démo",
        "prerequisites": "Aucun. Des notions de pourcentage sont utiles.",
        "skills": "Vocabulaire des marchés, lecture de graphiques, gestion du risque",
        "success_criteria": "Savoir calculer la taille d'une position pour risquer au maximum un pourcentage fixé de son capital.",
        "level": Level.DEBUTANT,
        "modules": [
            {
                "title": "Les fondations",
                "chapters": [{
                    "title": "Comprendre les marchés",
                    "lessons": [
                        ("Qu'est-ce que le trading ?", 9, "# Qu'est-ce que le trading ?\n\nLe trading consiste à acheter et vendre des instruments financiers (devises, actions, cryptomonnaies…) dans le but de profiter des variations de prix.\n\n## Vocabulaire de base\n\n- **Actif** : ce que l'on échange (une paire de devises, une action…).\n- **Achat (long)** : on espère que le prix monte.\n- **Vente (short)** : on espère que le prix baisse.\n- **Ordre** : instruction d'acheter ou de vendre.\n- **Spread** : différence entre le prix d'achat et de vente, c'est un coût.\n- **Levier** : permet de prendre une position plus grande que son capital, il **amplifie aussi les pertes**.\n\n## Avertissement\n\nLe trading comporte un risque élevé de perte en capital. Une grande partie des débutants perdent de l'argent. N'investissez jamais de l'argent dont vous avez besoin pour vivre."),
                        ("Lire un graphique en chandeliers", 11, "# Lire un graphique en chandeliers\n\nChaque chandelier résume une période (une minute, une heure, un jour…).\n\n## Ses quatre informations\n\n- **Ouverture** : prix au début de la période.\n- **Clôture** : prix à la fin.\n- **Plus haut** et **plus bas** : les extrêmes atteints (les « mèches »).\n\nLe **corps** relie ouverture et clôture. Sa couleur indique si le prix a monté ou baissé sur la période.\n\n## Supports et résistances\n\n- **Support** : niveau où le prix a souvent cessé de baisser.\n- **Résistance** : niveau où il a souvent cessé de monter.\n\nCe sont des repères d'observation, pas des garanties : le prix peut les franchir."),
                    ],
                }],
            },
            {
                "title": "Gérer le risque",
                "chapters": [{
                    "title": "Protéger son capital",
                    "lessons": [
                        ("La règle du risque par position", 10, "# La règle du risque par position\n\nLa première priorité est de **ne pas perdre son capital**.\n\n## La règle\n\nDécidez à l'avance du pourcentage maximum de votre capital que vous acceptez de perdre sur une seule position (beaucoup de formateurs citent 1 % à 2 %).\n\n## Calcul\n\nCapital : 1 000 ; risque accepté : 1 % = **10** par position.\n\nSi votre arrêt de perte (stop-loss) est à 20 points du prix d'entrée, la taille de position doit être telle qu'une perte de 20 points coûte au plus 10.\n\n## Le stop-loss\n\nC'est un ordre qui ferme la position si le prix atteint un niveau défini. Placez-le **avant** d'entrer, et ne le déplacez pas pour « éviter la perte ».\n\nRappel : cela réduit le risque, cela ne l'élimine pas."),
                        ("S'entraîner sur compte démo et rester discipliné", 9, "# S'entraîner sur compte démo et rester discipliné\n\n## Le compte démo\n\nIl permet de s'exercer avec de l'argent virtuel. Utilisez-le pendant plusieurs semaines pour apprendre l'interface et tester vos idées **sans risque réel**.\n\n## Tenir un journal\n\nPour chaque position, notez : la raison de l'entrée, le prix, le stop-loss, le résultat, et ce que vous avez appris.\n\n## Les pièges psychologiques\n\n- Vouloir « se refaire » après une perte.\n- Augmenter la taille des positions après un gain.\n- Suivre des promesses de gains faciles ou des « signaux garantis » : **aucun gain n'est garanti**.\n\nLa discipline compte plus que n'importe quelle stratégie."),
                    ],
                }],
            },
        ],
    },
]


class Command(BaseCommand):
    help = "Crée des formations de démarrage publiées (idempotent : ne modifie jamais l'existant)."

    @transaction.atomic
    def handle(self, *args, **options):
        instructor = (
            User.objects.filter(role=Role.SUPER_ADMIN).order_by("id").first()
            or User.objects.filter(role=Role.ADMIN).order_by("id").first()
        )
        if instructor is None:
            self.stdout.write(self.style.WARNING("Aucun administrateur : formations non créées."))
            return

        created = 0
        for data in COURSES:
            if Course.objects.filter(slug=data["slug"]).exists():
                continue
            category = Category.objects.filter(school__name=data["school"], name=data["category"]).first()
            if category is None:
                self.stdout.write(self.style.WARNING(f"Catégorie introuvable : {data['category']}"))
                continue
            total = sum(minutes for m in data["modules"] for c in m["chapters"] for _, minutes, _ in c["lessons"])
            course = Course.objects.create(
                category=category, instructor=instructor, title=data["title"], slug=data["slug"],
                summary=data["summary"], description=data["description"], objectives=data["objectives"],
                prerequisites=data["prerequisites"], skills=data["skills"], success_criteria=data["success_criteria"],
                level=data["level"], duration_minutes=total, language="fr", is_premium=False, price=0,
                status=CourseStatus.PUBLISHED, published_at=timezone.now(),
            )
            for m_order, m in enumerate(data["modules"], start=1):
                module = Module.objects.create(course=course, title=m["title"], order=m_order, is_free_preview=(m_order == 1))
                for c_order, c in enumerate(m["chapters"], start=1):
                    chapter = Chapter.objects.create(module=module, title=c["title"], order=c_order)
                    for l_order, (title, minutes, content) in enumerate(c["lessons"], start=1):
                        Lesson.objects.create(
                            chapter=chapter, title=title, lesson_type=LessonType.TEXT, content=content,
                            duration_minutes=minutes, order=l_order, is_free=True,
                        )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Formations de démarrage créées : {created}"))
