"""
Règles de sécurité sur les comptes (suppression / modification par un administrateur).

Centralisées ici pour être appliquées de la même façon par l'espace de gestion
ET par l'administration Django (/admin/), et pour être testables.
"""
from django.contrib.auth import get_user_model

User = get_user_model()


class ActionRefusee(Exception):
    """Opération interdite : le message est affichable tel quel à l'administrateur."""


def _autres_superutilisateurs_actifs(cible):
    return User.objects.filter(is_superuser=True, is_active=True).exclude(pk=cible.pk).exists()


def _autres_administrateurs_actifs(cible):
    return User.objects.filter(is_staff=True, is_active=True).exclude(pk=cible.pk).exists()


def verifier_suppression(acteur, cible):
    """Lève ActionRefusee si `acteur` ne peut pas supprimer `cible`."""
    if cible.pk == acteur.pk:
        raise ActionRefusee("Vous ne pouvez pas supprimer votre propre compte.")
    if (cible.is_staff or cible.is_superuser) and not acteur.is_superuser:
        raise ActionRefusee("Seul un super-administrateur peut supprimer un compte administrateur.")
    if cible.is_superuser and not _autres_superutilisateurs_actifs(cible):
        raise ActionRefusee("Impossible de supprimer le dernier super-administrateur.")
    if cible.is_staff and not _autres_administrateurs_actifs(cible):
        raise ActionRefusee("Impossible de supprimer le dernier compte administrateur.")
    if cible.transactions.exists():
        raise ActionRefusee(
            "Ce compte possède des paiements enregistrés : il ne peut pas être supprimé afin de "
            "conserver l'historique financier. Vous pouvez le désactiver à la place."
        )


def verifier_modification(acteur, cible, nouvel_actif, nouveau_staff):
    """Contrôle les changements de statut (actif / administrateur) d'un compte."""
    if (cible.is_staff or cible.is_superuser) and not acteur.is_superuser:
        raise ActionRefusee("Seul un super-administrateur peut modifier un compte administrateur.")
    if nouveau_staff and not cible.is_staff and not acteur.is_superuser:
        raise ActionRefusee("Seul un super-administrateur peut attribuer le rôle administrateur.")
    if cible.pk == acteur.pk:
        if not nouvel_actif:
            raise ActionRefusee("Vous ne pouvez pas désactiver votre propre compte.")
        if cible.is_staff and not nouveau_staff:
            raise ActionRefusee("Vous ne pouvez pas retirer votre propre rôle d'administrateur.")
    retire_admin = cible.is_staff and (not nouveau_staff or not nouvel_actif)
    if retire_admin and not _autres_administrateurs_actifs(cible):
        raise ActionRefusee("Il doit toujours rester au moins un administrateur actif.")
    retire_super = cible.is_superuser and not nouvel_actif
    if retire_super and not _autres_superutilisateurs_actifs(cible):
        raise ActionRefusee("Il doit toujours rester au moins un super-administrateur actif.")
