"""
Charge des données de démonstration : catégories, livres (gratuits et Premium) et comptes.

Usage :  python manage.py charger_demo
La commande est idempotente : on peut la relancer sans créer de doublons.
Les PDF et couvertures sont générés automatiquement (aucun fichier externe requis).
"""
import io
import textwrap

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from bibliotheque.models import Categorie, Livre

User = get_user_model()

CATEGORIES = [
    ("Informatique", "Programmation, réseaux, bases de données."),
    ("Gestion", "Management, comptabilité et finance."),
    ("Droit", "Droit des affaires et droit public."),
    ("Sciences", "Mathématiques, physique et sciences de la vie."),
]

# (titre, auteur, catégorie, statut, prix, couleur RGB)
LIVRES = [
    ("Initiation à Python 3", "Koffi Mensah", "Informatique", "GRATUIT", 0, (0, 74, 173)),
    ("Bases de données relationnelles", "Ama Dossou", "Informatique", "PREMIUM", 3500, (30, 111, 217)),
    ("Réseaux et sécurité", "Yao Agbeko", "Informatique", "PREMIUM", 5000, (0, 52, 122)),
    ("Principes de management", "Afi Lawson", "Gestion", "GRATUIT", 0, (40, 90, 150)),
    ("Comptabilité générale", "Kodjo Adjovi", "Gestion", "PREMIUM", 2500, (20, 100, 190)),
    ("Introduction au droit des affaires", "Esso Tchalla", "Droit", "GRATUIT", 0, (10, 60, 140)),
    ("Droit OHADA : synthèse", "Mawuli Akakpo", "Droit", "PREMIUM", 4000, (50, 120, 200)),
    ("Mathématiques pour l'ingénieur", "Dede Amegah", "Sciences", "GRATUIT", 0, (0, 74, 173)),
    ("Statistiques appliquées", "Kossi Gbeto", "Sciences", "PREMIUM", 3000, (30, 111, 217)),
    ("Méthodologie du mémoire", "Akouavi Segbedji", "Gestion", "GRATUIT", 0, (0, 52, 122)),
]


def _echapper(texte):
    return texte.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def construire_pdf(titre, lignes):
    """Construit un PDF minimal valide (une page A4) sans bibliothèque externe."""
    flux = ["BT", "/F1 22 Tf", "72 760 Td", f"({_echapper(titre)}) Tj"]
    for ligne in lignes:
        flux += ["/F1 12 Tf", "0 -24 Td", f"({_echapper(ligne)}) Tj"]
    flux.append("ET")
    contenu = "\n".join(flux).encode('cp1252', 'replace')
    objets = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(contenu)).encode() + b" >>\nstream\n" + contenu + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    sortie = bytearray(b"%PDF-1.4\n")
    positions = []
    for numero, objet in enumerate(objets, start=1):
        positions.append(len(sortie))
        sortie += f"{numero} 0 obj\n".encode() + objet + b"\nendobj\n"
    debut_xref = len(sortie)
    sortie += f"xref\n0 {len(objets) + 1}\n".encode() + b"0000000000 65535 f \n"
    for position in positions:
        sortie += f"{position:010d} 00000 n \n".encode()
    sortie += (f"trailer\n<< /Size {len(objets) + 1} /Root 1 0 R >>\n"
               f"startxref\n{debut_xref}\n%%EOF\n").encode()
    return bytes(sortie)


def construire_couverture(titre, auteur, couleur):
    """Génère une couverture PNG avec Pillow."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new('RGB', (480, 640), couleur)
    dessin = ImageDraw.Draw(image)
    dessin.rectangle([0, 470, 480, 640], fill=(255, 255, 255))
    try:
        police_titre = ImageFont.load_default(size=36)
        police_auteur = ImageFont.load_default(size=24)
    except TypeError:  # anciennes versions de Pillow
        police_titre = police_auteur = ImageFont.load_default()
    y = 90
    for ligne in textwrap.wrap(titre, width=18):
        dessin.text((40, y), ligne, fill=(255, 255, 255), font=police_titre)
        y += 46
    dessin.text((40, 500), auteur, fill=couleur, font=police_auteur)
    dessin.text((40, 560), "ESIG Global Success", fill=(90, 102, 120), font=police_auteur)
    tampon = io.BytesIO()
    image.save(tampon, format='PNG')
    return tampon.getvalue()


class Command(BaseCommand):
    help = "Charge des catégories, des livres et des comptes de démonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {}
        for nom, description in CATEGORIES:
            categories[nom], _ = Categorie.objects.get_or_create(nom=nom, defaults={'description': description})

        crees = 0
        for titre, auteur, nom_categorie, statut, prix, couleur in LIVRES:
            if Livre.objects.filter(titre=titre).exists():
                continue
            livre = Livre(
                titre=titre, auteur=auteur, categorie=categories[nom_categorie], statut=statut, prix=prix,
                description=(f"{titre} est un support de cours de démonstration rédigé par {auteur}. "
                             "Il présente les notions essentielles, des exemples commentés et des exercices "
                             "corrigés pour accompagner les étudiants d'ESIG Global Success."),
            )
            nom_fichier = f"livre-{Livre.objects.count() + 1}"
            lignes = [
                f"Auteur : {auteur}", f"Catégorie : {nom_categorie}", "",
                "Ce document est un PDF de démonstration généré automatiquement.",
                "Il illustre la lecture protégée dans la bibliothèque virtuelle.",
                "", f"Statut : {statut}" + (f" ({prix} FCFA)" if prix else ""),
            ]
            livre.fichier_pdf.save(f"{nom_fichier}.pdf", ContentFile(construire_pdf(titre, lignes)), save=False)
            try:
                livre.couverture.save(f"{nom_fichier}.png",
                                      ContentFile(construire_couverture(titre, auteur, couleur)), save=False)
            except ImportError:
                self.stdout.write("Pillow absent : livre créé sans couverture.")
            livre.save()
            crees += 1

        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@esig.local', 'Admin@esig2026',
                                          first_name='Admin', last_name='ESIG')
        if not User.objects.filter(username='etudiant').exists():
            User.objects.create_user('etudiant', 'etudiant@esig.local', 'Etudiant@2026',
                                     first_name='Étudiant', last_name='Démo', is_active=True)

        self.stdout.write(self.style.SUCCESS(f"{crees} livre(s) créé(s)."))
        self.stdout.write("Comptes de démonstration :\n"
                          "  Administrateur : admin / Admin@esig2026   (à changer hors démonstration)\n"
                          "  Lecteur        : etudiant / Etudiant@2026")
