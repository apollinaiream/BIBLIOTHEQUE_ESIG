"""
Envoie un VRAI e-mail de test avec la configuration SMTP courante (variables d'environnement / .env).

Usage :  python manage.py tester_email votre.adresse@exemple.com
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from bibliotheque.emails import EmailEnvoiErreur, envoyer_email_test


class Command(BaseCommand):
    help = "Envoie un e-mail de test réel pour valider la configuration SMTP."

    def add_arguments(self, parser):
        parser.add_argument('destinataire')

    def handle(self, *args, **options):
        if not settings.EMAIL_REEL_CONFIGURE:
            raise CommandError(
                "Aucun serveur SMTP configuré (EMAIL_HOST est vide) : les e-mails ne partent pas réellement. "
                "Renseignez le fichier .env (voir .env.example)."
            )
        self.stdout.write(f"Serveur : {settings.EMAIL_HOST}:{settings.EMAIL_PORT} "
                          f"(TLS={settings.EMAIL_USE_TLS}, SSL={settings.EMAIL_USE_SSL}) "
                          f"- expéditeur : {settings.DEFAULT_FROM_EMAIL}")
        try:
            envoyer_email_test(options['destinataire'])
        except EmailEnvoiErreur as exc:
            raise CommandError(f"ÉCHEC de l'envoi : {exc}")
        self.stdout.write(self.style.SUCCESS(
            f"E-mail accepté par le serveur SMTP pour {options['destinataire']}. Vérifiez la boîte de réception "
            "(et les courriers indésirables)."))
