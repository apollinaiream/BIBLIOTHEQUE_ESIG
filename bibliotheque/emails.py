"""
Envoi RÉEL des e-mails transactionnels (SMTP configuré par variables d'environnement).

Chaque message contient une version texte ET une version HTML aux couleurs d'ESIG Global Success,
avec le logo officiel intégré au message (pièce jointe en ligne : aucun hébergement d'image requis).
Toute erreur d'envoi lève `EmailEnvoiErreur` (journalisée, sans jamais afficher d'identifiants).
"""
import logging
from email.mime.image import MIMEImage
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .tokens import activation_token_generator

logger = logging.getLogger(__name__)
NOM_SITE = "ESIG Global Success"


class EmailEnvoiErreur(Exception):
    """L'e-mail n'a pas pu être remis au serveur d'envoi."""


def url_absolue(request, chemin):
    """Construit une URL complète : SITE_URL si défini, sinon l'adresse de la requête."""
    if settings.SITE_URL:
        return settings.SITE_URL + chemin
    if request is not None:
        return request.build_absolute_uri(chemin)
    return chemin


def _logo_mime():
    chemin = finders.find('images/logo_esig.png') or str(Path(settings.BASE_DIR) / 'static/images/logo_esig.png')
    try:
        donnees = Path(chemin).read_bytes()
    except OSError:
        return None
    image = MIMEImage(donnees, _subtype='png')
    image.add_header('Content-ID', '<logo_esig>')
    image.add_header('Content-Disposition', 'inline', filename='logo_esig.png')
    return image


def envoyer_email(sujet, modele, contexte, destinataire):
    """Rend `emails/<modele>.txt` et `emails/<modele>.html` puis envoie réellement le message."""
    contexte = dict(contexte, NOM_SITE=NOM_SITE, SOUS_TITRE="École Supérieure d'Informatique et de Gestion")
    texte = render_to_string(f'emails/{modele}.txt', contexte)
    html = render_to_string(f'emails/{modele}.html', contexte)
    message = EmailMultiAlternatives(
        subject=sujet, body=texte, to=[destinataire],
        reply_to=[settings.EMAIL_REPLY_TO] if settings.EMAIL_REPLY_TO else None,
    )
    message.attach_alternative(html, 'text/html')
    message.mixed_subtype = 'related'  # permet l'image en ligne (cid:logo_esig)
    logo = _logo_mime()
    if logo is not None:
        message.attach(logo)
    try:
        envoyes = message.send(fail_silently=False)
    except Exception as exc:  # SMTPException, OSError, délai dépassé, authentification refusée...
        logger.error("Échec d'envoi de l'e-mail '%s' à %s : %s: %s",
                     modele, destinataire, type(exc).__name__, exc)
        raise EmailEnvoiErreur(str(exc)) from exc
    if not envoyes:
        logger.error("Aucun message envoyé ('%s' à %s).", modele, destinataire)
        raise EmailEnvoiErreur("Le serveur d'envoi n'a accepté aucun message.")
    logger.info("E-mail '%s' remis au serveur d'envoi pour %s.", modele, destinataire)


def lien_activation(request, utilisateur):
    chemin = reverse('bibliotheque:activation', kwargs={
        'uidb64': urlsafe_base64_encode(force_bytes(utilisateur.pk)),
        'token': activation_token_generator.make_token(utilisateur),
    })
    return url_absolue(request, chemin)


def envoyer_email_activation(request, utilisateur):
    """E-mail de confirmation de création de compte (contient le lien d'activation)."""
    envoyer_email(
        f"Confirmez votre inscription - {NOM_SITE}", 'activation',
        {
            'utilisateur': utilisateur,
            'lien': lien_activation(request, utilisateur),
            'validite_jours': max(1, settings.ACTIVATION_TIMEOUT // 86400),
        },
        utilisateur.email,
    )


def envoyer_email_bienvenue(request, utilisateur):
    envoyer_email(
        f"Bienvenue à la bibliothèque virtuelle - {NOM_SITE}", 'bienvenue',
        {'utilisateur': utilisateur, 'lien': url_absolue(request, reverse('bibliotheque:accueil'))},
        utilisateur.email,
    )


def envoyer_email_reinitialisation(contexte, destinataire):
    """Utilisé par le formulaire « mot de passe oublié » (le lien est déjà dans `contexte`)."""
    minutes = settings.PASSWORD_RESET_TIMEOUT // 60
    contexte = dict(contexte, validite=f"{minutes // 60} heure(s)" if minutes % 60 == 0 else f"{minutes} minutes")
    envoyer_email(f"Réinitialisation de votre mot de passe - {NOM_SITE}", 'reinitialisation', contexte, destinataire)


def envoyer_email_test(destinataire):
    envoyer_email(f"Test d'envoi - {NOM_SITE}", 'test', {}, destinataire)
