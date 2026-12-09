# Académie – Plateforme de formation en ligne

Site web (React) + API (Django) + base PostgreSQL. **Tout est dans ce dépôt.**

## 🚀 Mettre en ligne en 15 minutes (Render + Neon, région Singapour)

1. **GitHub** : créez un dépôt et envoyez-y tout ce dossier (`git init && git add . && git commit -m "Académie" && git push`). L'onglet *Actions* lance automatiquement les tests.
2. **Neon** (base de données gratuite) : créez un projet sur neon.tech, région **Asie-Pacifique (Singapour)**, puis copiez la chaîne de connexion **« Pooled »** (elle commence par `postgresql://…`).
3. **Render** : *New → Blueprint*, choisissez votre dépôt (Render lit `render.yaml`, région Singapour). Renseignez :
   - `DATABASE_URL` = la chaîne Neon,
   - `DJANGO_SUPERADMIN_EMAIL` et `DJANGO_SUPERADMIN_PASSWORD` (10 caractères minimum) = votre compte Super administrateur.
4. Attendez la fin du déploiement (5 à 10 min la première fois) : le site s'ouvre sur `https://academie-xxxx.onrender.com`.
5. **Évitez les lenteurs** : l'offre gratuite de Render s'endort après 15 min sans visite (premier chargement ≈ 1 min). Solutions : offre *Starter* (7 $/mois, aucun endormissement, disque persistant), ou un ping gratuit toutes les 5 min (uptimerobot.com sur `/api/health/`).
6. **Fichiers envoyés** (vidéos, PDF, photos) : sur l'offre gratuite ils sont **effacés à chaque redéploiement**. Pour les conserver : offre Starter + disque monté sur `/data` + variable `DATA_DIR=/data`.
7. **E-mails** (réinitialisation de mot de passe) : sans réglage, ils s'affichent dans les journaux. Pour de vrais e-mails, créez un compte gratuit Brevo (300 e-mails/jour) et renseignez `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST=smtp-relay.brevo.com`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`.

## 🧭 Premiers pas (après la mise en ligne)

Connectez-vous sur **`/admin/`** avec votre compte Super administrateur : c'est le **back-office** de l'académie.

| Je veux… | Où |
|---|---|
| Voir/ajuster les 5 écoles et leurs catégories | *Écoles*, *Catégories* (créées automatiquement) |
| Créer une formation | *Formations → Ajouter* (modules en bas ; cliquez un module pour ses chapitres, puis un chapitre pour ses leçons, puis une leçon pour ses vidéos/PDF) puis action **Publier** |
| Créer un compte formateur / admin | *Utilisateurs → Ajouter* (choisir le rôle) |
| Créer un quiz / un examen | *Évaluations* (questions et choix en dessous), cocher **Publié** |
| Configurer les moyens de paiement (MVola, Orange Money…) | *Moyens de paiement* |
| Valider les paiements | *Transactions* → cocher → action **Confirmer** (active l'accès) ou **Refuser** |
| Créer des offres d'abonnement | *Offres d'abonnement* |
| Nom, logo, couleurs, textes légaux, inscriptions | *Paramètres du site* |
| FAQ, témoignages | *FAQ*, *Témoignages* |
| Certificats (critères, modèle) | *Critères de certificat*, *Modèles de certificat* |

## ✅ Ce qui est prêt / ❌ ce qui reste

**Prêt** : tout le serveur (comptes, formations, quiz et examens, correction, paiements manuels, abonnements, certificats PDF avec QR, gamification, communauté, modération, sanctions, paramètres) et le site pour l'étudiant (accueil, catalogue, fiche formation, inscription/connexion, tableau de bord, lecture des leçons et vidéos, évaluations chronométrées, certificats, paiement, profil, notifications, progression et badges).
**À venir** : l'interface React de la communauté, du formateur (studio) et de l'administrateur (aujourd'hui : back-office `/admin/` ci-dessus et l'API).
**Important** : le code a été écrit sans pouvoir être exécuté dans l'environnement de génération. L'onglet *Actions* de GitHub exécute les 250 tests : si une étape est rouge, envoyez-moi le message d'erreur et je corrige.

---

# Documentation technique (phases 1 à 6)
Backend Django + Django REST Framework, PostgreSQL, Docker Compose, Nginx.
Phase 1 : comptes, 4 rôles, connexion sécurisée, gestion des utilisateurs, journal d'audit, sauvegardes.
Phase 2 : écoles, catégories, formations, modules, chapitres, leçons, fichiers protégés, catalogue, inscriptions, favoris, accès Premium, validation des formations.

## 1. Démarrage (Docker)

```bash
cp .env.example .env          # puis modifiez : clé secrète, mot de passe PostgreSQL, super admin
docker compose up -d --build
docker compose logs -f backend
```

Au premier démarrage, le conteneur applique les migrations et crée le Super administrateur
(variables `DJANGO_SUPERADMIN_EMAIL` / `DJANGO_SUPERADMIN_PASSWORD`, mot de passe de 10 caractères minimum).

Vérification : http://localhost/api/health/ doit répondre `{"status": "ok"}`.

Vérifier que les migrations livrées correspondent aux modèles (doit afficher « No changes detected ») :

```bash
docker compose exec backend python manage.py makemigrations --check --dry-run
```

## 2. Tests automatisés

Rapide, sans PostgreSQL (SQLite) :

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows : .venv\Scripts\activate
pip install -r requirements.txt
DJANGO_DB=sqlite python manage.py test -v 2           # Windows PowerShell : $env:DJANGO_DB="sqlite"
```

Avec PostgreSQL (dans Docker) :

```bash
docker compose exec backend python manage.py test -v 2
```

## 3. Rôles et droits

| Rôle | Droits (phase 1) |
|---|---|
| SUPER_ADMIN | Tout : crée/modifie/désactive n'importe quel compte, attribue tous les rôles |
| ADMIN | Gère uniquement les FORMATEUR et ÉTUDIANT ; ne peut pas toucher aux admins |
| FORMATEUR | Compte personnel (ses droits de création de formations arrivent en phase 2) |
| ÉTUDIANT | Compte personnel |

Règles de sécurité appliquées côté backend : une inscription publique crée toujours un ÉTUDIANT ;
on ne peut pas changer son propre rôle ni se désactiver ; le dernier Super admin actif est protégé.

## 4. Endpoints

| Méthode | URL | Description |
|---|---|---|
| POST | `/api/auth/register/` | Inscription (email, first_name, last_name, password, accept_terms) |
| POST | `/api/auth/login/` | Connexion → `access`, `refresh`, `user` |
| POST | `/api/auth/refresh/` | Renouveler le jeton (rotation + liste noire) |
| POST | `/api/auth/logout/` | Révoquer le `refresh` |
| GET/PATCH | `/api/auth/me/` | Profil (photo : multipart `avatar`) |
| GET | `/api/auth/me/export/` | Export de mes données |
| POST | `/api/auth/me/delete/` | Supprimer mon compte (mot de passe requis, anonymisation) |
| POST | `/api/auth/change-password/` | Changer de mot de passe |
| POST | `/api/auth/password-reset/` | Demander un e-mail de réinitialisation |
| POST | `/api/auth/password-reset/confirm/` | Valider (uid, token, new_password) |
| GET/POST | `/api/admin/users/` | Lister (`?role=`, `?is_active=`, `?q=`) / créer |
| GET/PATCH | `/api/admin/users/{id}/` | Détail / modifier |
| POST | `/api/admin/users/{id}/deactivate/` `activate/` `unlock/` `send-password-reset/` | Actions |
| GET | `/api/admin/audit-logs/` | Journal d'audit (`?action=`, `?q=`) |

Authentification : en-tête `Authorization: Bearer <access>`. Jeton d'accès : 15 min. Jeton de rafraîchissement : 7 jours.

## 4 bis. Phase 2 – Pédagogie

Les 5 écoles et leurs catégories sont créées automatiquement au démarrage (`seed_schools`, sans écraser vos modifications).

**Catalogue public** (sans connexion) : `GET /api/catalog/schools/`, `/api/catalog/categories/?school=`, `/api/catalog/instructors/`,
`/api/catalog/courses/` avec filtres `school`, `category`, `level`, `access=free|premium`, `q`, `price_min`, `price_max`, `ordering=recent|title|price|-price|popular`,
et `/api/catalog/courses/{slug}/` (programme complet **sans** le contenu des leçons ; avertissements de l'école inclus).

**Étudiant** : `POST /api/catalog/courses/{slug}/enroll/` · `POST|DELETE /api/catalog/courses/{slug}/favorite/` ·
`GET /api/me/enrollments/` · `GET /api/me/favorites/` · `GET /api/learn/lessons/{id}/` (contenu) ·
`GET /api/learn/resources/{id}/link/` → lien signé temporaire (4 h) vers `/api/files/{jeton}/`.

**Formateur et admin (Studio)** : `/api/studio/courses|modules|chapters|lessons|resources/` (CRUD ; `?course=`, `?module=`, `?chapter=`, `?lesson=` pour filtrer).
Un formateur ne voit et ne modifie que ses formations. Fichiers envoyés en `multipart/form-data` (champs `lesson`, `kind`, `title`, `file`).
Actions sur une formation : `POST .../submit/` (formateur) puis, côté admin, `.../publish/`, `.../reject/` (champ `note` obligatoire), `.../unpublish/`.
Suppression : `DELETE ...?confirm=true` (refusée s'il y a des inscrits : dépublier à la place).

**Admin** : `/api/admin/schools/`, `/api/admin/categories/` (suppression : `?confirm=true`, refusée si elles contiennent des formations),
`/api/admin/access-grants/` (+ `POST {id}/revoke/`) pour accorder ou révoquer un accès Premium/exceptionnel.

Règles importantes (appliquées côté backend) :
- Seul l'admin définit Premium/gratuit, les prix, les leçons gratuites (`is_free`) et modules en aperçu libre (`is_free_preview`).
- Une formation Premium exige un accès actif (`access-grants`) ; les paiements validés en créeront en phase 4.
- Un formateur ne peut pas publier : il soumet, l'admin valide. Une formation « en validation » est verrouillée pour le formateur.
- Fichiers : extension, taille et **signature réelle** vérifiées (PDF, MP4/WebM, images, documents Office). Stockés hors du dossier public,
  jamais exposés directement ; chaque lecture revérifie les droits. Nginx les sert via `X-Accel-Redirect` (lecture vidéo en continu).
- Limites : vidéo 500 Mo, PDF/documents 50 Mo, images 5 Mo (et `client_max_body_size 600m` dans Nginx).

Notes : en développement sans Nginx (`USE_X_ACCEL=0`) les vidéos sont servies sans lecture partielle (Range) — normal, la production utilise Nginx.
Le contenu texte des leçons doit être **nettoyé à l'affichage** par le frontend (ne jamais injecter du HTML brut).
Les exercices, quiz et examens arrivent en phase 3 ; `is_downloadable=false` sert pour l'instant seulement à afficher en ligne plutôt que télécharger.

## 4 ter. Phase 3 – Espace étudiant

**Progression** : `POST|DELETE /api/learn/lessons/{id}/complete/` (terminer / annuler) · `GET /api/learn/courses/{slug}/progress/` (pourcentage, modules, prochaine leçon).
Une formation est « terminée » quand toutes ses leçons sont terminées **et** que ses évaluations obligatoires sont réussies.

**Évaluations** (quiz, exercices, examens) :
`GET /api/learn/courses/{slug}/assessments/` · `GET /api/learn/assessments/{id}/` · `POST .../{id}/start/` ·
`GET /api/learn/attempts/{id}/` · `PUT .../answers/` (réponses) · `POST .../files/` (fichier : `question` + `file`) · `POST .../submit/` ·
`GET /api/me/attempts/` (historique).
- Types de questions : choix unique, choix multiples (points partiels), réponse courte (réponses acceptées, sans tenir compte des accents/majuscules), réponse rédigée et dépôt de fichier (correction manuelle).
- Examens chronométrés : l'échéance est contrôlée côté serveur (+15 s de tolérance) ; une tentative expirée est soumise automatiquement.
  Planifiez aussi `docker compose exec -T backend python manage.py close_expired_attempts` toutes les 5 minutes (cron) pour clôturer celles abandonnées.
- Règles configurables par évaluation : seuil de réussite, durée, nombre maximal de tentatives, délai avant de repasser, caractère obligatoire,
  affichage des corrections (`NONE`, `AFTER_SUBMIT`, `AFTER_PASS`). Un examen réussi ne peut pas être repassé ; on ne peut pas démarrer une tentative tant qu'une autre attend sa correction.
- Les bonnes réponses ne sont jamais envoyées pendant la tentative. Le contenu d'une évaluation ne peut plus être modifié dès qu'une tentative existe.

**Formateur / admin** : `/api/studio/assessments/`, `/api/studio/questions/` (choix imbriqués), `GET /api/studio/attempts/?status=SUBMITTED` puis
`POST /api/studio/attempts/{id}/grade/` (`answers: [{question, points, feedback}]`, `feedback`) ; `GET /api/studio/courses/{id}/students/` et `/stats/`.
Fichiers d'étudiants : `GET /api/answers/{id}/link/` (propriétaire ou formateur de la formation) → lien signé temporaire.

**Tableau de bord et récompenses** : `GET /api/me/dashboard/` (progression, « continuer », formations recommandées) · `GET /api/me/gamification/` (XP, niveau, badges) ·
`GET /api/learn/leaderboard/?period=all|week|month` (seuls les étudiants ayant activé `show_in_leaderboard` dans leur profil apparaissent ; nom abrégé, jamais l'e-mail) ·
`GET /api/learn/challenges/` · admin : `/api/admin/badges/` (nom, icône, récompense XP, activation) et `/api/admin/challenges/`.
XP : leçon 10, quiz 25, exercice 30, examen 100, formation 200, + récompenses de badges et de défis. Chaque gain est unique (journal d'XP) : refaire une action ne rapporte rien.
Niveau = 1 + √(XP ÷ 50) (arrondi inférieur). Seuls les comptes ÉTUDIANT gagnent des XP.

**Notifications** : `GET /api/me/notifications/` (+ `?unread=1`, `unread_count`), `POST .../{id}/read/`, `POST .../read-all/`, `GET|PATCH /api/me/notification-settings/`.
Générées pour : résultats, badges/niveaux/défis, formation terminée ; côté équipe : formation à valider / publiée / refusée, travail à corriger. (E-mails : à venir.)

Pas encore couvert : certificats (phase 5) — le tableau de bord les affichera alors.

## 4 quater. Phase 4 – Paiements, abonnements, Freemium

**Principe** : l'étudiant paie hors plateforme (MVola, Orange Money, virement…), puis déclare le paiement (référence et/ou preuve). **L'accès Premium n'est activé qu'après confirmation par un administrateur** (ou par un webhook vérifié d'un prestataire, voir plus bas).

**Étudiant** : `GET /api/payments/methods/` (page de paiement : nom, bénéficiaire, numéro, instructions, image — lue en base à chaque appel, donc toute modification de l'admin est immédiatement visible ; aucune donnée interne n'est exposée) ·
`GET /api/payments/plans/` (public, page « Tarifs et abonnements ») ·
`POST /api/payments/transactions/` (`course` **ou** `plan`, `method`, `reference`, `payer_name`, `payer_phone`, `note`, `proof` en multipart) ·
`GET /api/payments/transactions/` · `POST .../{id}/proof/` · `POST .../{id}/cancel/` · `GET .../{id}/proof-link/` · `GET /api/payments/subscriptions/`.
- Le **montant est toujours fixé par le serveur** (prix de la formation ou de l'offre) ; il ne peut pas être modifié par le client.
- Preuve : image (JPG/PNG/WEBP) ou PDF, 5 Mo, type réel vérifié ; stockée en privé, lisible seulement par son propriétaire et les administrateurs via un lien signé de 1 heure.
- Refusés d'office (409) : second paiement en attente pour le même achat, **référence déjà utilisée** (même moyen de paiement), accès déjà acquis, abonnement suspendu.

**Administration** (`ADMIN` / `SUPER_ADMIN`) :
- `/api/admin/payment-methods/` : ajouter, modifier, activer/désactiver, supprimer (`?confirm=true`, refusé si des paiements l'utilisent) ; champ `internal_note` jamais montré aux étudiants ; image explicative (QR code…) en multipart.
- `/api/admin/transactions/` (filtres `status`, `kind=course|plan`, `user`, `method`, `q`, `date_from`, `date_to`) puis
  `POST {id}/confirm/` (option `received_amount` : refusé s'il est inférieur au prix ; impossible sans référence ni preuve), `POST {id}/refuse/` (`reason` obligatoire),
  `POST {id}/refund/` (`reason` obligatoire : retire l'accès obtenu grâce à ce paiement), `GET {id}/proof-link/`. Chaque transaction garde son historique (qui, quand, quoi) et un indicateur `duplicate_reference`.
- `/api/admin/plans/` : offres (prix, durée, écoles couvertes — vide = toutes) ; `/api/admin/subscriptions/` : lister, **accorder un accès exceptionnel** (`POST`), `suspend`, `resume` (la suspension ne consomme pas la durée payée), `extend` (`days`), `cancel`.
- Accès exceptionnel à une seule formation : `/api/admin/access-grants/` (phase 2).
- `GET /api/admin/payments/summary/` : transactions par statut, revenus confirmés (par devise), remboursements, abonnements actifs.

**Abonnements** : un abonnement actif donne accès à toutes les formations Premium (ou à celles des écoles de l'offre). Payer à nouveau la même offre pendant qu'elle est active **prolonge** l'abonnement (renouvellement). L'accès s'arrête exactement à l'échéance ; planifiez chaque jour
`docker compose exec -T backend python manage.py expire_subscriptions` (cron) pour marquer les abonnements expirés et envoyer les rappels (3 jours avant).

**Brancher une API de paiement plus tard** (carte Visa/Mastercard, portefeuille international) : voir `backend/payments/providers.py`. On ajoute une classe prestataire qui vérifie la signature du webhook, on l'enregistre, on l'indique dans le champ `provider` du moyen de paiement ; le webhook `POST /api/payments/webhooks/<code>/` passe par la même confirmation que la validation manuelle. Sans prestataire enregistré, ce point d'entrée répond 404.

⚠️ Vérifiez avec votre comptable/avocat les obligations locales (facturation, conservation des justificatifs) : le système conserve les transactions et leur historique, y compris après suppression de compte.

## 4 quinquies. Phase 5 – Certificats, modération, administration

### Certificats (internes)
- **Critères par formation** (`/api/admin/certificate-criteria/`) : modules obligatoires terminés (vide = tous), évaluations obligatoires réussies, note moyenne minimale, examen final réussi (un examen de la formation). Sans critères activés, une formation ne délivre pas de certificat.
- **Délivrance automatique** dès que tous les critères sont remplis (fin de leçon, correction d'une évaluation) ; `POST /api/certificates/claim/{slug}/` pour le réclamer, `GET /api/certificates/eligibility/{slug}/` pour afficher le détail des critères (remplis ou non), `POST .../certificate-criteria/{id}/issue-eligible/` (admin) pour délivrer ceux qui manquent après un changement de critères.
- Contenu : nom de l'étudiant, nom de l'académie, formation, date, **identifiant unique** (`AC-XXXX-XXXX-XXXX`), **QR code** et lien de vérification, mention « certificat interne, sans accréditation officielle externe ».
- `GET /api/certificates/{identifiant}/pdf/` : PDF (titulaire ou administrateur). `GET /api/certificates/mine/`.
- **Vérification publique** : `GET /api/certificates/verify/{identifiant}/` (limitée à 30 requêtes/minute) : n'expose que nom, formation, académie, date et statut — jamais l'e-mail, la note ni le motif d'une révocation. Le lien du QR code est `FRONTEND_URL/verifier/{identifiant}` (page à créer dans le frontend).
- **Modèles** (`/api/admin/certificate-templates/`) : titre, sous-titre, signataire, couleur, mention de bas de page ; un seul modèle par défaut. Le modèle est **figé à la délivrance** : modifier un modèle ne change pas les certificats déjà émis.
- **Révocation** (`POST /api/admin/certificates/{id}/revoke/` avec `reason`, `reinstate` pour annuler) : le certificat devient invalide sur la page publique et le titulaire ne peut plus le télécharger. Tout est journalisé.

### Sanctions et gestion des étudiants
- **3 niveaux** : avertissement, suspension temporaire (durée en jours), suspension définitive (**confirmation explicite `confirm: true` obligatoire**).
- **3 périmètres** : `ACCOUNT` (compte entier : connexion et API refusées immédiatement, sessions révoquées), `COMMUNITY` (communauté uniquement — appliqué par la phase 6), `COURSES` (accès aux formations, inscriptions et évaluations).
- **8 motifs** : insultes, harcèlement, spam, fraude, usurpation d'identité, contenu interdit, perturbation de la communauté, violation du règlement.
- Chaque sanction enregistre l'étudiant, le motif, le niveau, le périmètre, la date, la durée, l'administrateur responsable et reste dans l'historique ; on peut la **lever** (`POST /api/admin/sanctions/{id}/lift/`, motif obligatoire) sans l'effacer. Seuls les comptes étudiants peuvent être sanctionnés. L'étudiant est notifié et consulte `GET /api/me/restrictions/` et `/api/me/sanctions/` (sans les notes internes).
- **Rubrique « Gestion des étudiants »** : `GET /api/admin/students/` (filtres `q`, `status=active|suspended|restricted|warned|inactive`), `GET .../{id}/` (profil, progression, XP, paiements, sanctions, activité récente), `GET .../{id}/activity/` (historique des actions),
  `POST .../{id}/delete-account/` (`confirm: true` + `reason` ; **anonymisation** : paiements, certificats et journaux sont conservés ; refusée s'il reste un paiement en attente).

### Paramètres généraux et contenu public
- `GET|PATCH /api/admin/settings/` : nom, slogan, logo (multipart), couleurs, coordonnées, réseaux sociaux (liens http/https uniquement), langues activées (fr, en, mg) et langue par défaut, conditions générales, politique de confidentialité, règlement intérieur, préférences de notification des administrateurs.
  **Sécurité** (tentatives de connexion avant blocage, durée du blocage, ouverture des inscriptions) : réservée au **Super administrateur**.
- Public : `GET /api/public/settings/`, `/api/public/legal/`, `/api/public/faq/`, `/api/public/testimonials/` (uniquement ceux publiés par l'admin : aucun faux témoignage), `POST /api/public/contact/` (limité à 5/heure, piège anti-robot).
- Admin : `/api/admin/faq/`, `/api/admin/testimonials/`, `/api/admin/contact-messages/` (+ `POST {id}/handle/`).

### Tableau de bord administrateur
`GET /api/admin/dashboard/?days=30` : totaux (étudiants, formateurs, formations par statut, inscriptions, étudiants actifs, formations terminées, certificats, transactions, revenus confirmés), évolution sur la période, éléments en attente (formations à valider, paiements à vérifier, travaux à corriger, messages, suspensions en cours), séries par jour pour les graphiques (inscriptions, inscriptions aux formations, revenus) et activité récente.

## 4 sexies. Phase 6 – Communauté

**Groupes** : `GET /api/community/groups/` (lecture publique), `GET .../{slug}/`, `POST .../{slug}/join/` et `leave/`. Au démarrage, `seed_community` crée « Général », « Annonces » (publication réservée à l'équipe pédagogique) et **un groupe par école**.
Visibilité : `PUBLIC` (lisible par tous, y compris sans compte : la « communauté publique ») ou `MEMBERS` (lisible seulement par les membres, invités par un admin via `POST /api/admin/community/groups/{id}/add-member/`). Publier exige d'être membre (l'équipe pédagogique publie partout).

**Publications** : `GET|POST /api/community/posts/` (filtres `group`, `q`, `author`, `pinned=true`, `ordering=recent|oldest|popular` ; publications épinglées toujours en premier ; pagination), `GET|PATCH|DELETE .../posts/{id}/`.
**Commentaires et réponses** : `GET|POST .../posts/{id}/comments/` (commentaires de premier niveau paginés, réponses imbriquées ; une réponse à une réponse est refusée), `PATCH|DELETE /api/community/comments/{id}/`.
**Réactions** : `POST|DELETE .../react/` sur une publication ou un commentaire (`LIKE`, `LOVE`, `HELPFUL`, `THANKS` ; une seule réaction par personne, modifiable).
**Signalements** : `POST .../report/` (spam, insultes, harcèlement, contenu interdit, usurpation, fraude, autre) ; on ne peut pas signaler son propre contenu ni signaler deux fois. À **3 signalements de personnes différentes**, le contenu est masqué automatiquement en attendant la modération.
**Notifications** : commentaire sur votre publication, réponse à votre commentaire (désactivable : `notify_community` dans `/api/me/notification-settings/`).
**Profils** : `GET /api/community/members/{id}/` (connexion requise). Par défaut un étudiant s'affiche « Prénom N. » ; chacun règle sa confidentialité via `GET|PATCH /api/community/me/profile/` (`show_full_name`, `show_bio`, `show_stats`). Le personnel est toujours identifié par son nom complet, les comptes supprimés apparaissent comme « Compte supprimé ». Les e-mails ne sont jamais exposés.

**Modération (admin)** — `/api/admin/community/` :
- `posts/` et `comments/` (filtres `status=visible|hidden|deleted`, `reported=true`, `author`, `q`, `group`) avec les actions `hide`, `unhide`, `remove` (motif obligatoire, l'auteur est notifié), `restore`, et pour les publications `pin` (3 maximum par groupe), `unpin`, `lock` / `unlock` (ferme les commentaires). Un contenu supprimé n'est jamais effacé de la base : il reste consultable par la modération (preuve en cas de litige).
- `reports/` (par défaut les signalements à traiter) + `POST {id}/resolve/` (`outcome`: `dismissed` | `action_taken`, `note`, `remove_content`) : traite d'un coup tous les signalements sur le même contenu ; un classement sans suite rétablit un contenu masqué automatiquement ; les signaleurs sont remerciés.
- `groups/` : créer, modifier, activer/désactiver, supprimer (`?confirm=true`, refusé si le groupe contient des publications), inviter ou retirer des membres.
- Suspendre un membre perturbateur : sanctions de la phase 5 avec le périmètre `COMMUNITY`. **Un étudiant sanctionné « communauté » n'a plus accès à aucun endpoint de la communauté** (réponse 403 `community_blocked`) ; ses formations restent accessibles.
- Limites anti-abus : 30 publications/heure, 120 commentaires/heure, 20 signalements/heure ; un message identique envoyé deux fois en 10 minutes est refusé.

Le texte des publications est du **texte brut** : le frontend doit l'afficher échappé (jamais en HTML).

## 5. Sécurité en place

- Mots de passe hachés (PBKDF2), 10 caractères minimum, listes de mots de passe courants refusés.
- Verrouillage du compte 15 min après 5 échecs ; limitation de débit sur connexion, inscription et réinitialisation.
- Messages identiques pour « compte inexistant » et « mauvais mot de passe » (pas d'énumération).
- Contrôle des rôles uniquement côté backend ; protection CSRF, XSS (JSON uniquement), injections SQL (ORM).
- Journal d'audit des actions sensibles ; sessions révoquées après changement de mot de passe ou désactivation.
- Nginx : seuls les avatars sont publics ; l'admin Django est en lecture seule (changez `DJANGO_ADMIN_URL`).

## 6. HTTPS

1. Pointez votre nom de domaine vers le serveur.
2. Arrêtez Nginx le temps d'obtenir le certificat : `docker compose stop nginx && sudo certbot certonly --standalone -d votre-domaine.com`
3. Remplacez `nginx/conf.d/default.conf` par `nginx/https.conf.example` (adaptez le domaine).
4. Décommentez le volume `/etc/letsencrypt` dans `docker-compose.yml`, mettez `DJANGO_HTTPS=1` et `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://votre-domaine.com` dans `.env`.
5. `docker compose up -d`

## 7. Sauvegarde et restauration

```bash
./scripts/backup.sh                                              # base + médias dans ./backups
./scripts/restore.sh backups/db_AAAA-MM-JJ_HHMM.dump backups/media_AAAA-MM-JJ_HHMM.tar.gz
```

Planifier une sauvegarde quotidienne : `crontab -e` puis `0 3 * * * /chemin/academie/scripts/backup.sh`.
Copiez aussi `./backups` hors du serveur régulièrement.

## 8. Déménager vers un autre serveur

1. Sur l'ancien serveur : `./scripts/backup.sh`.
2. Sur le nouveau : installer Docker, copier le dossier du projet **et votre `.env`**, copier les fichiers de `backups/` (ils contiennent la base, les images et les fichiers de cours).
3. `docker compose up -d db` puis `./scripts/restore.sh <dump> <media>`, puis `docker compose up -d`.

## 9. Feuille de route

1. ✅ Fondations
2. ✅ Pédagogie : écoles, catégories, formations, modules, leçons, catalogue
3. ✅ Espace étudiant : progression, quiz, examens, gamification, notifications
4. ✅ Paiements manuels, abonnements et Freemium
5. ✅ Administration avancée : sanctions, certificats PDF + QR, paramètres, tableau de bord
6. ✅ Communauté (publications, groupes, signalements)
7. Frontend React (site public, espaces étudiant / formateur / admin), déploiement final

## Limites connues de la phase 1

- Pas de vérification d'e-mail à l'inscription (prévue avec le frontend).
- Les e-mails s'affichent dans les logs tant que `EMAIL_BACKEND` n'est pas configuré en SMTP.
- Code écrit sans pouvoir l'exécuter dans l'environnement de génération : lancez les tests (section 2) et signalez toute erreur.
