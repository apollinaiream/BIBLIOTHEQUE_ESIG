"""Formulaires de l'espace de gestion (administrateur)."""
import re

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from .models import Categorie, Livre
from .regles_comptes import ActionRefusee, verifier_modification

User = get_user_model()
PRIX_MAX = 10_000_000
STYLE_CHAMP = {'class': 'champ'}


class PrixField(forms.Field):
    """
    Saisie MANUELLE d'un prix en FCFA (nombre entier).

    Accepte « 3500 », « 3 500 », « 3.500 », « 3 500 FCFA »... Le montant n'est jamais imposé
    par un mécanisme automatique : les boutons +/- du formulaire ne sont qu'un raccourci.
    """
    widget = forms.TextInput(attrs={
        'inputmode': 'numeric', 'autocomplete': 'off', 'placeholder': 'Ex. 3500', 'data-prix': '1',
    })

    def to_python(self, valeur):
        if valeur in self.empty_values:
            return None
        texte = re.sub(r'(?i)f\s*\.?\s*cfa|xof|cfa|francs?', '', str(valeur)).strip()
        texte = re.sub(r'[\s\u00a0\u202f]', '', texte)
        if re.fullmatch(r'\d{1,3}([.,]\d{3})+', texte):  # séparateurs de milliers
            texte = re.sub(r'[.,]', '', texte)
        if not re.fullmatch(r'\d+', texte):
            raise ValidationError("Saisissez un nombre entier de FCFA (ex. 3500).", code='invalide')
        montant = int(texte)
        if montant > PRIX_MAX:
            raise ValidationError(f"Le prix ne peut pas dépasser {PRIX_MAX:,} FCFA.".replace(',', ' '), code='max')
        return montant

    def prepare_value(self, valeur):
        return '' if valeur in (None, '') else str(valeur)


class PrixForm(forms.Form):
    """Modification du seul prix d'un livre Premium."""
    prix = PrixField(label="Prix (FCFA)")

    def clean_prix(self):
        prix = self.cleaned_data['prix']
        if prix is None or prix <= 0:
            raise ValidationError("Un livre Premium doit avoir un prix supérieur à 0 FCFA.")
        return prix


class LivreForm(forms.ModelForm):
    prix = PrixField(label="Prix (FCFA)", required=False)

    class Meta:
        model = Livre
        fields = ('titre', 'auteur', 'categorie', 'description', 'couverture', 'fichier_pdf', 'statut', 'prix')
        widgets = {
            'titre': forms.TextInput(attrs={'autofocus': True}),
            'description': forms.Textarea(attrs={'rows': 5}),
            'couverture': forms.ClearableFileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'}),
            'fichier_pdf': forms.ClearableFileInput(attrs={'accept': 'application/pdf,.pdf'}),
        }
        labels = {'fichier_pdf': "Fichier PDF", 'couverture': "Couverture"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['categorie'].empty_label = "Choisir une catégorie"
        self.fields['prix'].help_text = "Obligatoire pour un livre Premium."
        self._ancien_pdf = self.instance.fichier_pdf.name if self.instance.pk and self.instance.fichier_pdf else None
        self._ancienne_couverture = self.instance.couverture.name if self.instance.pk and self.instance.couverture else None

    def save(self, commit=True):
        livre = super().save(commit=commit)
        if commit:
            # Nettoie du disque les fichiers remplacés ou supprimés (sinon ils resteraient orphelins).
            for ancien, champ in ((self._ancien_pdf, livre.fichier_pdf), (self._ancienne_couverture, livre.couverture)):
                if ancien and ancien != (champ.name if champ else None):
                    try:
                        champ.storage.delete(ancien)
                    except Exception:  # fichier déjà absent : sans conséquence
                        pass
        return livre


class CategorieForm(forms.ModelForm):
    class Meta:
        model = Categorie
        fields = ('nom', 'description')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}


class UtilisateurGestionForm(forms.ModelForm):
    """Informations modifiables par un administrateur (jamais le mot de passe)."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'is_active', 'is_staff')
        labels = {
            'first_name': "Prénom", 'last_name': "Nom", 'email': "Adresse e-mail",
            'is_active': "Compte actif", 'is_staff': "Administrateur",
        }

    def __init__(self, *args, acteur, **kwargs):
        super().__init__(*args, **kwargs)
        self.acteur = acteur
        for nom in ('first_name', 'last_name', 'email'):
            self.fields[nom].required = True
        if not acteur.is_superuser:
            self.fields['is_staff'].disabled = True  # attribuer le rôle admin : super-admin uniquement

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Un autre compte utilise déjà cette adresse e-mail.")
        return email

    def clean(self):
        donnees = super().clean()
        if 'is_active' in donnees and 'is_staff' in donnees:
            original = User.objects.get(pk=self.instance.pk)  # état AVANT modification
            try:
                verifier_modification(self.acteur, original, donnees['is_active'], donnees['is_staff'])
            except ActionRefusee as exc:
                raise ValidationError(str(exc))
        return donnees
