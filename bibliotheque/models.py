"""Modèles : Categorie, Livre, Transaction."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils.text import slugify

from .storage import stockage_prive
from .validators import valider_image, valider_pdf


class Categorie(models.Model):
    nom = models.CharField("nom", max_length=100, unique=True)
    slug = models.SlugField("identifiant (slug)", max_length=110, unique=True, blank=True)
    description = models.TextField("description", blank=True)

    class Meta:
        verbose_name = "catégorie"
        verbose_name_plural = "catégories"
        ordering = ['nom']

    def __str__(self):
        return self.nom

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.nom) or 'categorie'
            slug, n = base, 2
            while Categorie.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{n}"
                n += 1
            self.slug = slug
        super().save(*args, **kwargs)


class Livre(models.Model):
    class Statut(models.TextChoices):
        GRATUIT = 'GRATUIT', 'Gratuit'
        PREMIUM = 'PREMIUM', 'Premium'

    titre = models.CharField("titre", max_length=200)
    auteur = models.CharField("auteur", max_length=150)
    categorie = models.ForeignKey(
        Categorie, verbose_name="catégorie", on_delete=models.PROTECT, related_name='livres',
    )
    description = models.TextField("description")
    couverture = models.ImageField(
        "couverture", upload_to='couvertures/', blank=True, validators=[valider_image],
    )
    fichier_pdf = models.FileField(
        "fichier PDF", upload_to='livres/', storage=stockage_prive, validators=[valider_pdf],
    )
    statut = models.CharField("statut", max_length=10, choices=Statut.choices, default=Statut.GRATUIT)
    prix = models.PositiveIntegerField(
        "prix (FCFA)", default=0, help_text="Obligatoire et supérieur à 0 pour un livre Premium.",
    )
    date_publication = models.DateTimeField("date de publication", auto_now_add=True)

    class Meta:
        verbose_name = "livre"
        verbose_name_plural = "livres"
        ordering = ['-date_publication', 'titre']

    def __str__(self):
        return f"{self.titre} - {self.auteur}"

    @property
    def est_premium(self):
        return self.statut == self.Statut.PREMIUM

    @property
    def est_gratuit(self):
        return self.statut == self.Statut.GRATUIT

    def clean(self):
        """Validation métier : cohérence statut / prix."""
        if self.est_premium and (self.prix is None or self.prix <= 0):
            raise ValidationError({'prix': "Un livre Premium doit avoir un prix supérieur à 0 FCFA."})
        if self.est_gratuit:
            self.prix = 0

    def save(self, *args, **kwargs):
        if self.est_gratuit:
            self.prix = 0
        super().save(*args, **kwargs)


@receiver(post_delete, sender=Livre)
def supprimer_fichiers_du_livre(sender, instance, **kwargs):
    """Supprime les fichiers du disque quand un livre est supprimé."""
    for champ in (instance.fichier_pdf, instance.couverture):
        if champ:
            champ.delete(save=False)


class Transaction(models.Model):
    class Operateur(models.TextChoices):
        FLOOZ = 'FLOOZ', 'Flooz'
        TMONEY = 'TMONEY', 'TMoney'

    class Statut(models.TextChoices):
        VALIDEE = 'VALIDEE', 'Validée'
        ECHOUEE = 'ECHOUEE', 'Échouée'

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="utilisateur",
        on_delete=models.PROTECT, related_name='transactions',
    )
    livre = models.ForeignKey(
        Livre, verbose_name="livre", on_delete=models.PROTECT, related_name='transactions',
    )
    operateur = models.CharField("opérateur", max_length=10, choices=Operateur.choices)
    telephone = models.CharField("numéro de téléphone", max_length=20)
    montant = models.PositiveIntegerField("montant (FCFA)")
    reference = models.UUIDField("référence", default=uuid.uuid4, unique=True, editable=False)
    statut = models.CharField("statut", max_length=10, choices=Statut.choices, default=Statut.VALIDEE)
    date_creation = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        verbose_name = "transaction"
        verbose_name_plural = "transactions"
        ordering = ['-date_creation']
        constraints = [
            # Prévention des doublons : un seul paiement validé par (utilisateur, livre).
            models.UniqueConstraint(
                fields=['utilisateur', 'livre'],
                condition=Q(statut='VALIDEE'),
                name='transaction_validee_unique_par_livre',
            ),
        ]

    def __str__(self):
        return f"{self.reference_courte} - {self.utilisateur} - {self.livre.titre}"

    @property
    def reference_courte(self):
        return str(self.reference)[:8].upper()
