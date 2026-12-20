"""Logique métier : droit de lecture et paiement simulé."""
from django.db import IntegrityError, transaction

from .models import Livre, Transaction


class PaiementImpossible(Exception):
    """Le livre n'est pas payant."""


class PaiementDejaEffectue(Exception):
    """L'utilisateur a déjà une transaction validée pour ce livre."""


def a_deja_paye(utilisateur, livre):
    return Transaction.objects.filter(
        utilisateur=utilisateur, livre=livre, statut=Transaction.Statut.VALIDEE,
    ).exists()


def peut_lire(utilisateur, livre):
    """Règle d'accès unique, utilisée par la page de lecture ET par la diffusion du PDF."""
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        return False
    if livre.est_gratuit:
        return True
    return a_deja_paye(utilisateur, livre)


def enregistrer_paiement_simule(utilisateur, livre, operateur, telephone):
    """
    SIMULATION académique d'un paiement Flooz / TMoney : aucun argent réel n'est transféré.

    Le montant vient de la base de données, jamais du navigateur. L'opération est atomique
    et protégée contre les doublons (vérification + contrainte d'unicité en base).
    """
    with transaction.atomic():
        livre = Livre.objects.select_for_update().get(pk=livre.pk)  # prix lu en base
        if livre.est_gratuit:
            raise PaiementImpossible("Ce livre est gratuit.")
        if a_deja_paye(utilisateur, livre):
            raise PaiementDejaEffectue("Livre déjà payé.")
        try:
            with transaction.atomic():
                return Transaction.objects.create(
                    utilisateur=utilisateur,
                    livre=livre,
                    operateur=operateur,
                    telephone=telephone,
                    montant=livre.prix,
                    statut=Transaction.Statut.VALIDEE,
                )
        except IntegrityError as exc:  # double clic / requêtes simultanées
            raise PaiementDejaEffectue("Livre déjà payé.") from exc
