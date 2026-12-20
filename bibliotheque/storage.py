"""
Stockage PRIVÉ des PDF.

Les PDF sont écrits dans settings.PRIVATE_MEDIA_ROOT, un dossier hors de MEDIA_ROOT :
aucune URL publique n'y mène. Seule la vue protégée `servir_pdf` les diffuse.
"""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class StockagePrive(FileSystemStorage):
    """Lit PRIVATE_MEDIA_ROOT dynamiquement (utile pour les tests)."""

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        # URL réservée au personnel (voir la vue `fichier_prive_staff`) ; elle permet
        # au lien « Actuellement » de l'administration de fonctionner.
        return '/prive/'


def stockage_prive():
    return StockagePrive()
