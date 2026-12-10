#!/usr/bin/env python3
"""Génère une illustration SVG par leçon (originales, dessinées en code) et le fichier de correspondance.

Sorties :
  - frontend/public/illustrations/NN-slug.svg
  - backend/courses/illustration_map.py   (titre de leçon -> URL de l'image)

Usage : python3 scripts/generate_illustrations.py
"""
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "frontend" / "public" / "illustrations"
MAP_FILE = ROOT / "backend" / "courses" / "illustration_map.py"

# Dégradés (haut-gauche, bas-droit) : tous assez foncés pour du blanc dessus.
THEMES = {
    "info": ("#2563eb", "#1e3a8a"),
    "free": ("#7c3aed", "#4c1d95"),
    "import": ("#ea580c", "#9a3412"),
    "remote": ("#0d9488", "#115e59"),
    "trading": ("#16a34a", "#14532d"),
    "intro": ("#9333ea", "#581c87"),
    "bases": ("#4f46e5", "#312e81"),
    "comeup": ("#db2777", "#831843"),
    "fiverr": ("#059669", "#064e3b"),
    "upwork": ("#0891b2", "#164e63"),
    "prospect": ("#d97706", "#78350f"),
    "client": ("#7e22ce", "#3b0764"),
    "paiement": ("#0f766e", "#134e4a"),
    "ressources": ("#475569", "#0f172a"),
}

W = 'fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"'
F = 'fill="#fff" fill-opacity=".22" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"'

# Pictogrammes dessinés dans une boîte 100 x 100.
ICONS = {
    "laptop": f'<rect x="18" y="22" width="64" height="42" rx="5" {F}/><path d="M8 72h84l-6 8H14z" {F}/>',
    "target": f'<circle cx="50" cy="50" r="38" {W}/><circle cx="50" cy="50" r="24" {W}/><circle cx="50" cy="50" r="9" fill="#fff"/><path d="M50 50L84 16M84 16v14M84 16H70" {W}/>',
    "chart": f'<path d="M14 84h76" {W}/><rect x="20" y="56" width="12" height="28" rx="2" {F}/><rect x="42" y="40" width="12" height="44" rx="2" {F}/><rect x="64" y="22" width="12" height="62" rx="2" {F}/><path d="M18 40l22-16 16 8 26-20" {W}/>',
    "wallet": f'<rect x="12" y="26" width="76" height="52" rx="8" {F}/><path d="M12 40h76" {W}/><circle cx="72" cy="58" r="6" fill="#fff"/>',
    "coins": f'<ellipse cx="38" cy="30" rx="24" ry="9" {F}/><path d="M14 30v14c0 5 11 9 24 9s24-4 24-9V30" {W}/><ellipse cx="62" cy="62" rx="24" ry="9" {F}/><path d="M38 62v14c0 5 11 9 24 9s24-4 24-9V62" {W}/>',
    "chat": f'<path d="M12 18h50a6 6 0 016 6v28a6 6 0 01-6 6H34L20 70V58h-8a6 6 0 01-6-6V24a6 6 0 016-6z" {F}/><path d="M74 40h14a6 6 0 016 6v24a6 6 0 01-6 6h-4v12L70 76H48a6 6 0 01-6-6v-4" {W}/>',
    "magnifier": f'<circle cx="42" cy="42" r="26" {F}/><path d="M62 62l26 26" stroke="#fff" stroke-width="8" stroke-linecap="round"/>',
    "document": f'<path d="M24 10h38l18 18v62H24z" {F}/><path d="M62 10v18h18" {W}/><path d="M34 46h36M34 58h36M34 70h24" {W}/>',
    "shield": f'<path d="M50 8l36 12v26c0 22-15 38-36 46C29 84 14 68 14 46V20z" {F}/><path d="M32 50l13 13 24-26" {W}/>',
    "bulb": f'<path d="M50 10a28 28 0 00-16 51c3 3 5 6 5 10h22c0-4 2-7 5-10A28 28 0 0050 10z" {F}/><path d="M40 82h20M44 92h12" {W}/>',
    "star": f'<path d="M50 8l12 26 28 4-20 20 5 28-25-14-25 14 5-28L10 38l28-4z" {F}/>',
    "user": f'<circle cx="50" cy="32" r="18" {F}/><path d="M14 90c0-22 16-34 36-34s36 12 36 34z" {F}/>',
    "folder": f'<path d="M8 24a6 6 0 016-6h22l8 10h42a6 6 0 016 6v44a6 6 0 01-6 6H14a6 6 0 01-6-6z" {F}/><path d="M8 38h84" {W}/>',
    "envelope": f'<rect x="8" y="22" width="84" height="58" rx="7" {F}/><path d="M10 28l40 30 40-30" {W}/>',
    "globe": f'<circle cx="50" cy="50" r="40" {F}/><ellipse cx="50" cy="50" rx="17" ry="40" {W}/><path d="M10 50h80M16 30h68M16 70h68" {W}/>',
    "clock": f'<circle cx="50" cy="50" r="40" {F}/><path d="M50 26v26l18 10" {W}/>',
    "box": f'<path d="M50 10l36 18v44L50 90 14 72V28z" {F}/><path d="M14 28l36 18 36-18M50 46v44" {W}/>',
    "warning": f'<path d="M50 10L92 84H8z" {F}/><path d="M50 38v22" {W}/><circle cx="50" cy="72" r="3.5" fill="#fff"/>',
    "image": f'<rect x="10" y="18" width="80" height="62" rx="7" {F}/><circle cx="32" cy="40" r="7" fill="#fff"/><path d="M12 72l24-22 16 14 14-12 22 20" {W}/>',
    "play": f'<rect x="8" y="22" width="84" height="56" rx="9" {F}/><path d="M42 36l24 14-24 14z" fill="#fff"/>',
    "calculator": f'<rect x="20" y="8" width="60" height="84" rx="7" {F}/><rect x="30" y="18" width="40" height="16" rx="3" {W}/><path d="M32 48h6M47 48h6M62 48h6M32 62h6M47 62h6M62 62h6M32 76h6M47 76h6M62 76h6" {W}/>',
    "roadmap": f'<path d="M14 84c0-26 22-8 36-24s-8-28 18-36" stroke="#fff" stroke-width="4" stroke-dasharray="2 9" fill="none" stroke-linecap="round"/><circle cx="14" cy="84" r="7" fill="#fff"/><path d="M72 28V8M72 8l18 6-18 6" {W}/>',
    "lock": f'<rect x="20" y="42" width="60" height="46" rx="8" {F}/><path d="M32 42V30a18 18 0 0136 0v12" {W}/><circle cx="50" cy="64" r="5" fill="#fff"/>',
    "calendar": f'<rect x="10" y="18" width="80" height="72" rx="8" {F}/><path d="M10 40h80M32 8v18M68 8v18" {W}/><path d="M26 54h8M46 54h8M66 54h8M26 70h8M46 70h8" {W}/>',
    "rocket": f'<path d="M50 8c16 10 24 28 20 52H30C26 36 34 18 50 8z" {F}/><circle cx="50" cy="38" r="8" {W}/><path d="M30 60l-14 16 16-4M70 60l14 16-16-4M42 72l8 20 8-20" {W}/>',
    "check": f'<circle cx="50" cy="50" r="40" {F}/><path d="M30 52l14 14 28-32" stroke="#fff" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "pencil": f'<path d="M14 86l6-22L68 16l16 16-48 48z" {F}/><path d="M60 24l16 16M14 86l22-6" {W}/>',
    "monitor": f'<rect x="8" y="14" width="84" height="56" rx="6" {F}/><path d="M36 84h28M50 70v14" {W}/>',
    "toolbox": f'<rect x="8" y="34" width="84" height="52" rx="7" {F}/><path d="M34 34V22a5 5 0 015-5h22a5 5 0 015 5v12M8 56h84" {W}/><rect x="42" y="50" width="16" height="12" rx="2" fill="#fff"/>',
}

# (titre exact de la leçon, pictogramme, thème, étiquette)
LESSONS = [
    # Initiation à l'informatique
    ("Les éléments d'un ordinateur", "monitor", "info", "INFORMATIQUE"),
    ("Allumer, utiliser et éteindre correctement", "clock", "info", "INFORMATIQUE"),
    ("Organiser ses fichiers et dossiers", "folder", "info", "INFORMATIQUE"),
    ("Naviguer sur Internet et se protéger", "shield", "info", "INFORMATIQUE"),
    # Démarrer comme freelance
    ("Freelance : avantages et réalités", "laptop", "free", "FREELANCE"),
    ("Choisir et formuler son offre", "target", "free", "FREELANCE"),
    ("Créer un profil et un portfolio", "user", "free", "FREELANCE"),
    ("Prospecter et fixer ses prix", "magnifier", "free", "FREELANCE"),
    # Introduction à l'importation
    ("Les étapes d'une importation", "roadmap", "import", "IMPORTATION"),
    ("Choisir un produit et un fournisseur", "box", "import", "IMPORTATION"),
    ("Calculer le coût de revient", "calculator", "import", "IMPORTATION"),
    ("Prix de vente et marge", "chart", "import", "IMPORTATION"),
    # Réussir en télétravail
    ("Créer son espace et sa routine", "laptop", "remote", "TÉLÉTRAVAIL"),
    ("Gérer son temps et ses priorités", "calendar", "remote", "TÉLÉTRAVAIL"),
    ("Bien communiquer à distance", "chat", "remote", "TÉLÉTRAVAIL"),
    ("Repérer les offres frauduleuses", "warning", "remote", "TÉLÉTRAVAIL"),
    # Trading
    ("Qu'est-ce que le trading ?", "chart", "trading", "TRADING"),
    ("Lire un graphique en chandeliers", "magnifier", "trading", "TRADING"),
    ("La règle du risque par position", "shield", "trading", "TRADING"),
    ("S'entraîner sur compte démo et rester discipliné", "target", "trading", "TRADING"),
    # Online Business Academy
    ("APERÇU - CRÉATION PROFIL FIVERR", "user", "intro", "APERÇU"),
    ("APERÇU 2 - UPWORK", "laptop", "intro", "APERÇU"),
    ("REMARQUE", "bulb", "intro", "REMARQUE"),
    ("0.1 Bienvenue & feuille de route", "roadmap", "bases", "BASES & FONDATIONS"),
    ("0.2 Le Mindset du Freelance rentable", "bulb", "bases", "BASES & FONDATIONS"),
    ("0.3 Choisir sa compétence monétisable", "target", "bases", "BASES & FONDATIONS"),
    ("0.4 Vendre des micro-services en 2027", "box", "bases", "BASES & FONDATIONS"),
    ("0.4 Les travaux en ligne prometteurs en 2027", "globe", "bases", "BASES & FONDATIONS"),
    ("1.1 Comprendre le fonctionnement de ComeUp", "laptop", "comeup", "COMEUP"),
    ("1.2 Création & validation du profil vendeur", "user", "comeup", "COMEUP"),
    ("1.4 Créer une vignette de service captivante", "image", "comeup", "COMEUP"),
    ("1.5 Décrocher ses 3 premières commandes", "rocket", "comeup", "COMEUP"),
    ("2.1 Fonctionnement de l'algorithme Fiverr", "chart", "fiverr", "FIVERR"),
    ("2.2 Configuration du profil vendeur optimisé", "user", "fiverr", "FIVERR"),
    ("2.4 Optimiser sa miniature et vidéo de présentation", "play", "fiverr", "FIVERR"),
    ("3.1 Présentation d'Upwork & système de Connects", "coins", "upwork", "UPWORK"),
    ("3.2 Construire un profil attractif et compétitif", "star", "upwork", "UPWORK"),
    ("3.3 Filtrer les clients sérieux, éviter les arnaques", "warning", "upwork", "UPWORK"),
    ("3.4 Cover Letter : proposition gagnante", "document", "upwork", "UPWORK"),
    ("4.1 Pourquoi prospecter hors plateformes", "magnifier", "prospect", "PROSPECTION"),
    ("4.2 Optimiser son profil LinkedIn en parallèle", "user", "prospect", "PROSPECTION"),
    ("4.3 Trouver ses clients sur LinkedIn", "globe", "prospect", "PROSPECTION"),
    ("4.4 Scripts de prospection à froid (DM & Email)", "envelope", "prospect", "PROSPECTION"),
    ("4.5 Relances stratégiques & closing", "check", "prospect", "PROSPECTION"),
    ("5.1 Cadrer le brief et l'onboarding client", "document", "client", "GESTION CLIENT"),
    ("5.2 Livrer impeccablement & obtenir 5 étoiles", "star", "client", "GESTION CLIENT"),
    ("5.3 Transformer un client en contrat mensuel", "calendar", "client", "GESTION CLIENT"),
    ("5.4 Gérer les litiges avec professionnalisme", "chat", "client", "GESTION CLIENT"),
    ("6.1 Encaisser depuis Madagascar : les options", "wallet", "paiement", "PAIEMENTS"),
    ("6.2 Créer et configurer son compte PayPal / Payoneer", "lock", "paiement", "PAIEMENTS"),
    ("6.3 Lier Upwork, Fiverr et ComeUp à PayPal / Payoneer", "coins", "paiement", "PAIEMENTS"),
    ("6.4 Rapatrier son argent : banque & Mobile Money", "wallet", "paiement", "PAIEMENTS"),
    ("6.5 Conseils de gestion financière", "calculator", "paiement", "PAIEMENTS"),
    ("Templates de Cover Letters", "pencil", "ressources", "RESSOURCES"),
    ("Modèles de scripts de prospection", "envelope", "ressources", "RESSOURCES"),
    ("Modèles de devis, factures et contrats", "document", "ressources", "RESSOURCES"),
    ("Boîte à outils gratuits", "toolbox", "ressources", "RESSOURCES"),
]


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[-\s]+", "-", re.sub(r"[^\w\s-]", "", text).strip().lower())[:60].strip("-")


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_svg(icon, theme, label, uid):
    c1, c2 = THEMES[theme]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 320" role="img" aria-label="{esc(label)}">
<defs>
<linearGradient id="g{uid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
</defs>
<rect width="800" height="320" fill="url(#g{uid})"/>
<circle cx="700" cy="40" r="150" fill="#fff" fill-opacity=".07"/>
<circle cx="90" cy="300" r="120" fill="#fff" fill-opacity=".07"/>
<circle cx="610" cy="270" r="60" fill="#fff" fill-opacity=".06"/>
<circle cx="400" cy="160" r="112" fill="#fff" fill-opacity=".12"/>
<g transform="translate(300 60) scale(2)">{ICONS[icon]}</g>
<rect x="28" y="266" width="{22 + 11 * len(label)}" height="30" rx="15" fill="#fff" fill-opacity=".2"/>
<text x="{28 + (22 + 11 * len(label)) / 2}" y="286" fill="#fff" font-family="Arial, Helvetica, sans-serif" font-size="14" font-weight="700" letter-spacing="1.5" text-anchor="middle">{esc(label)}</text>
</svg>
"""


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.svg"):
        old.unlink()
    mapping = {}
    for index, (title, icon, theme, label) in enumerate(LESSONS, start=1):
        name = f"{index:02d}-{slugify(title)}.svg"
        (OUT_DIR / name).write_text(build_svg(icon, theme, label, index), encoding="utf-8")
        mapping[title] = f"/illustrations/{name}"
    lines = ['"""Fichier généré par scripts/generate_illustrations.py : titre de leçon -> image."""', "", "ILLUSTRATIONS = {"]
    lines += [f"    {title!r}: {url!r}," for title, url in mapping.items()]
    lines += ["}", ""]
    MAP_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(mapping)} illustrations générées dans {OUT_DIR}")


if __name__ == "__main__":
    main()
