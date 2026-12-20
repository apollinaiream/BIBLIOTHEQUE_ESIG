"""Formulaires : inscription, connexion, paiement, recherche."""
import re

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.contrib.auth.forms import (
    AuthenticationForm, PasswordResetForm, SetPasswordForm, UserCreationForm,
)

from . import emails, ratelimit
from .models import Categorie, Transaction

User = get_user_model()


class InscriptionForm(UserCreationForm):
    """Inscription : le compte est créé inactif jusqu'à confirmation par e-mail."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('first_name', 'last_name', 'email', 'username')
        labels = {
            'first_name': "Prénom",
            'last_name': "Nom",
            'email': "Adresse e-mail",
            'username': "Nom d'utilisateur",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nom in ('first_name', 'last_name', 'email'):
            self.fields[nom].required = True
        self.fields['password1'].label = "Mot de passe"
        self.fields['password1'].help_text = "8 caractères minimum."
        self.fields['password2'].label = "Confirmer le mot de passe"
        self.fields['password2'].help_text = ""
        self.fields['username'].help_text = "Lettres, chiffres et @ . + - _"
        for nom, auto in (('first_name', 'given-name'), ('last_name', 'family-name'),
                          ('email', 'email'), ('username', 'username')):
            self.fields[nom].widget.attrs['autocomplete'] = auto
        self.fields['password1'].widget.attrs['autocomplete'] = 'new-password'
        self.fields['password2'].widget.attrs['autocomplete'] = 'new-password'

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Un compte existe déjà avec cette adresse e-mail.")
        return email

    def save(self, commit=True):
        utilisateur = super().save(commit=False)
        utilisateur.email = self.cleaned_data['email']
        utilisateur.is_active = False  # activation par e-mail obligatoire
        if commit:
            utilisateur.save()
        return utilisateur


class ConnexionForm(AuthenticationForm):
    error_messages = {
        'invalid_login': "Identifiants incorrects ou compte non activé.",
        'inactive': "Ce compte n'est pas activé.",
        'bloque': "Trop de tentatives. Réessayez dans quelques minutes.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({'autocomplete': 'username', 'autofocus': True})
        self.fields['password'].widget.attrs['autocomplete'] = 'current-password'

    def clean(self):
        identifiant = (self.data.get('username') or '').strip()
        ip = ratelimit.ip_client(self.request) if self.request else 'inconnue'
        if ratelimit.est_bloque('connexion', settings.CONNEXION_MAX_ECHECS, ip, identifiant):
            raise forms.ValidationError(self.error_messages['bloque'], code='bloque')
        try:
            donnees = super().clean()
        except forms.ValidationError:
            ratelimit.enregistrer('connexion', settings.CONNEXION_BLOCAGE_SECONDES, ip, identifiant)
            raise
        if self.user_cache is not None:  # seulement après une authentification réussie
            ratelimit.reinitialiser('connexion', ip, identifiant)
        return donnees


class ReinitialisationForm(PasswordResetForm):
    """« Mot de passe oublié » : e-mail HTML + texte envoyé par le module `emails` (SMTP réel)."""

    def __init__(self, *args, **kwargs):
        self.request = kwargs.pop('request', None)
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({'autocomplete': 'email', 'autofocus': True})

    def clean_email(self):
        email = self.cleaned_data['email']
        ip = ratelimit.ip_client(self.request) if self.request else 'inconnue'
        if (ratelimit.est_bloque('reset-ip', 8, ip) or ratelimit.est_bloque('reset-mail', 3, email)):
            raise forms.ValidationError("Trop de demandes. Réessayez dans quelques minutes.")
        ratelimit.enregistrer('reset-ip', 15 * 60, ip)
        ratelimit.enregistrer('reset-mail', 15 * 60, email)
        return email

    def send_mail(self, subject_template_name, email_template_name, context, from_email,
                  to_email, html_email_template_name=None):
        base = settings.SITE_URL or f"{context['protocol']}://{context['domain']}"
        context['lien'] = base + reverse('password_reset_confirm', kwargs={
            'uidb64': context['uid'], 'token': context['token']})
        emails.envoyer_email_reinitialisation(context, to_email)  # lève EmailEnvoiErreur si échec


class NouveauMotDePasseForm(SetPasswordForm):
    """Réinitialisation : champs épurés (une seule aide courte)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].label = "Nouveau mot de passe"
        self.fields['new_password1'].help_text = "8 caractères minimum."
        self.fields['new_password2'].label = "Confirmer le mot de passe"
        self.fields['new_password2'].help_text = ""
        for nom in ('new_password1', 'new_password2'):
            self.fields[nom].widget.attrs['autocomplete'] = 'new-password'
        self.fields['new_password1'].widget.attrs['autofocus'] = True


class RenvoiActivationForm(forms.Form):
    email = forms.EmailField(label="Adresse e-mail", widget=forms.EmailInput(
        attrs={'autocomplete': 'email', 'autofocus': True}))


class PaiementForm(forms.Form):
    """Le montant n'est PAS dans le formulaire : il est lu en base par le service."""

    operateur = forms.ChoiceField(
        label="Moyen de paiement", choices=Transaction.Operateur.choices,
        widget=forms.RadioSelect,
    )
    telephone = forms.CharField(
        label="Numéro de téléphone", max_length=20,
        widget=forms.TextInput(attrs={'placeholder': '90 12 34 56', 'inputmode': 'tel'}),
    )

    def clean_telephone(self):
        numero = re.sub(r'[\s.\-]', '', self.cleaned_data['telephone'])
        for prefixe in ('+228', '00228'):
            if numero.startswith(prefixe):
                numero = numero[len(prefixe):]
        if len(numero) == 11 and numero.startswith('228'):
            numero = numero[3:]
        if not re.fullmatch(r'\d{8}', numero):
            raise forms.ValidationError(
                "Numéro invalide : saisissez 8 chiffres (ex. 90 12 34 56), avec ou sans +228."
            )
        return numero


class RechercheForm(forms.Form):
    """Recherche GET : titre / auteur et filtre par catégorie."""

    q = forms.CharField(
        label="Recherche", required=False, max_length=100,
        widget=forms.TextInput(attrs={'placeholder': "Titre ou auteur…", 'type': 'search'}),
    )
    categorie = forms.ModelChoiceField(
        label="Catégorie", required=False, queryset=Categorie.objects.all(),
        to_field_name='slug', empty_label="Toutes les catégories",
    )
