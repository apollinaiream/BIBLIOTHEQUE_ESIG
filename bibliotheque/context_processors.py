"""Variables disponibles dans tous les templates."""
from django.conf import settings


def site(request):
    m = settings.PASSWORD_RESET_TIMEOUT // 60
    return {
        'SITE_NOM': "ESIG Global Success",
        'SITE_SOUS_TITRE': "École Supérieure d'Informatique et de Gestion",
        'RESET_VALIDITE': (f"{m // 60} heure(s)" if m % 60 == 0 else f"{m} minutes"),
        'EMAIL_REEL': settings.EMAIL_REEL_CONFIGURE,
    }
