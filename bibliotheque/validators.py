"""Validateurs des fichiers téléversés (PDF et images)."""
import os

from django.conf import settings
from django.core.exceptions import ValidationError

EXTENSIONS_IMAGES = ('.jpg', '.jpeg', '.png', '.webp')


def _controler_taille(fichier, max_mo, libelle):
    if fichier.size > max_mo * 1024 * 1024:
        raise ValidationError(f"{libelle} trop volumineux : {max_mo} Mo maximum.")


def valider_pdf(fichier):
    """Extension .pdf, taille maximale et signature « %PDF- » (contenu réel)."""
    if getattr(fichier, '_committed', False):
        return  # fichier déjà enregistré et validé auparavant
    extension = os.path.splitext(fichier.name)[1].lower()
    if extension != '.pdf':
        raise ValidationError("Le fichier doit avoir l'extension .pdf.")
    _controler_taille(fichier, settings.TAILLE_MAX_PDF_MO, "Le PDF est")
    debut = fichier.read(5)
    fichier.seek(0)
    if debut != b'%PDF-':
        raise ValidationError("Ce fichier n'est pas un véritable document PDF.")


def valider_image(fichier):
    """Extension autorisée et taille maximale (Pillow contrôle le contenu via ImageField)."""
    if getattr(fichier, '_committed', False):
        return
    extension = os.path.splitext(fichier.name)[1].lower()
    if extension not in EXTENSIONS_IMAGES:
        raise ValidationError("Formats acceptés pour la couverture : JPG, PNG ou WEBP.")
    _controler_taille(fichier, settings.TAILLE_MAX_IMAGE_MO, "L'image est")
