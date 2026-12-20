"""Vues : catalogue, comptes, lecture protégée et paiement simulé."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth import views as auth_views
from django.core.exceptions import PermissionDenied, SuspiciousFileOperation
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils._os import safe_join
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils.text import slugify
from django.views.decorators.clickjacking import xframe_options_sameorigin

from . import emails, ratelimit
from .emails import EmailEnvoiErreur
from .forms import (
    InscriptionForm, NouveauMotDePasseForm, PaiementForm, RechercheForm,
    ReinitialisationForm, RenvoiActivationForm,
)
from .tokens import activation_token_generator
from .models import Livre, Transaction
from .services import (
    PaiementDejaEffectue, PaiementImpossible, a_deja_paye,
    enregistrer_paiement_simule, peut_lire,
)

User = get_user_model()
logger = logging.getLogger(__name__)

LIVRES_PAR_PAGE = 9


# ---------------------------------------------------------------- Catalogue --
def accueil(request):
    """Page d'accueil publique : catalogue, recherche GET, filtre et pagination."""
    form = RechercheForm(request.GET)
    livres = Livre.objects.select_related('categorie')

    if form.is_valid():
        q = (form.cleaned_data.get('q') or '').strip()
        categorie = form.cleaned_data.get('categorie')
        if q:
            livres = livres.filter(Q(titre__icontains=q) | Q(auteur__icontains=q))
        if categorie:
            livres = livres.filter(categorie=categorie)

    page_obj = Paginator(livres, LIVRES_PAR_PAGE).get_page(request.GET.get('page'))

    # Conserve la recherche et le filtre dans les liens de pagination.
    parametres = request.GET.copy()
    parametres.pop('page', None)

    return render(request, 'bibliotheque/home.html', {
        'form': form,
        'page_obj': page_obj,
        'querystring': parametres.urlencode(),
    })


def livre_detail(request, pk):
    livre = get_object_or_404(Livre.objects.select_related('categorie'), pk=pk)
    return render(request, 'bibliotheque/livre_detail.html', {
        'livre': livre,
        'acces': peut_lire(request.user, livre),
    })


# --------------------------------------------------------------- Comptes -----
def _masquer_email(email):
    """jean.dupont@gmail.com -> je***@gmail.com (affichage sans exposer l'adresse complète)."""
    local, _, domaine = email.partition('@')
    return f"{local[:2]}***@{domaine}"


def inscription(request):
    if request.user.is_authenticated:
        return redirect('bibliotheque:accueil')

    form = InscriptionForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        utilisateur = form.save()
        try:
            emails.envoyer_email_activation(request, utilisateur)
            request.session['activation_envoi'] = {'ok': True, 'email': _masquer_email(utilisateur.email)}
            messages.success(request, "Compte créé : un e-mail de confirmation vient de vous être envoyé.")
        except EmailEnvoiErreur:
            request.session['activation_envoi'] = {'ok': False, 'email': _masquer_email(utilisateur.email)}
            messages.error(request, "Votre compte est créé, mais l'e-mail de confirmation n'a pas pu être envoyé.")
        return redirect('bibliotheque:activation_envoyee')
    return render(request, 'accounts/register.html', {'form': form})


def activation_envoyee(request):
    return render(request, 'accounts/activation_envoyee.html', {
        'envoi': request.session.get('activation_envoi', {'ok': True, 'email': ''}),
    })


def renvoyer_activation(request):
    """Renvoie l'e-mail d'activation (réponse identique que le compte existe ou non)."""
    form = RenvoiActivationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip().lower()
        ip = ratelimit.ip_client(request)
        if ratelimit.est_bloque('renvoi-ip', 6, ip) or ratelimit.est_bloque('renvoi-mail', 3, email):
            messages.error(request, "Trop de demandes. Réessayez dans quelques minutes.")
            return render(request, 'accounts/renvoi_activation.html', {'form': form})
        ratelimit.enregistrer('renvoi-ip', 15 * 60, ip)
        ratelimit.enregistrer('renvoi-mail', 15 * 60, email)
        utilisateur = User.objects.filter(email__iexact=email, is_active=False).first()
        try:
            if utilisateur is not None:
                emails.envoyer_email_activation(request, utilisateur)
        except EmailEnvoiErreur:
            messages.error(request, "L'e-mail n'a pas pu être envoyé. Réessayez plus tard ou contactez l'administration.")
            return render(request, 'accounts/renvoi_activation.html', {'form': form})
        request.session['activation_envoi'] = {'ok': True, 'email': _masquer_email(email)}
        messages.success(request, "Si un compte en attente correspond à cette adresse, un e-mail vient d'être envoyé.")
        return redirect('bibliotheque:activation_envoyee')
    return render(request, 'accounts/renvoi_activation.html', {'form': form})


def activation(request, uidb64, token):
    """Active le compte après vérification du jeton (temporaire, usage unique)."""
    try:
        utilisateur = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        utilisateur = None

    if utilisateur is not None and not utilisateur.is_active \
            and activation_token_generator.check_token(utilisateur, token):
        utilisateur.is_active = True
        utilisateur.save(update_fields=['is_active'])
        try:
            emails.envoyer_email_bienvenue(request, utilisateur)
        except EmailEnvoiErreur:
            pass  # l'activation reste valide ; l'échec est déjà journalisé
        return render(request, 'accounts/activation_success.html')
    return render(request, 'accounts/activation_echec.html', status=400)


class MotDePasseOublieView(auth_views.PasswordResetView):
    """Demande de réinitialisation : envoie un vrai e-mail ou affiche un message d'erreur clair."""
    template_name = 'registration/password_reset_form.html'
    form_class = ReinitialisationForm
    success_url = reverse_lazy('password_reset_done')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request'] = self.request
        return kwargs

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except EmailEnvoiErreur:
            form.add_error(None, "L'e-mail n'a pas pu être envoyé pour le moment. "
                                 "Réessayez dans quelques minutes ou contactez l'administration.")
            return self.form_invalid(form)


class NouveauMotDePasseView(auth_views.PasswordResetConfirmView):
    template_name = 'registration/password_reset_confirm.html'
    form_class = NouveauMotDePasseForm
    success_url = reverse_lazy('password_reset_complete')

    def form_valid(self, form):
        reponse = super().form_valid(form)
        messages.success(self.request, "Mot de passe modifié avec succès.")
        return reponse


# ------------------------------------------------------------- Lecture ------
@login_required
def lire_livre(request, pk):
    livre = get_object_or_404(Livre, pk=pk)
    if not peut_lire(request.user, livre):
        messages.info(request, "Ce livre est Premium : réglez-le pour y accéder.")
        return redirect('bibliotheque:paiement', pk=livre.pk)
    return render(request, 'bibliotheque/lecture.html', {'livre': livre})


@login_required
@xframe_options_sameorigin
def servir_pdf(request, pk):
    """
    Diffusion CONTRÔLÉE du PDF : c'est la seule porte d'accès au fichier.
    Le PDF est stocké hors de MEDIA_ROOT, il n'a donc aucune URL publique.
    """
    livre = get_object_or_404(Livre, pk=pk)
    if not peut_lire(request.user, livre):
        raise PermissionDenied
    try:
        fichier = livre.fichier_pdf.open('rb')
    except (FileNotFoundError, ValueError):
        raise Http404("Fichier introuvable.")
    reponse = FileResponse(
        fichier, content_type='application/pdf',
        filename=f"{slugify(livre.titre) or 'livre'}.pdf",  # affichage « inline »
    )
    reponse['Cache-Control'] = 'private, no-store'
    reponse['X-Content-Type-Options'] = 'nosniff'
    return reponse


@staff_member_required
def fichier_prive_staff(request, chemin):
    """Accès réservé au personnel (lien « Actuellement » de l'administration)."""
    try:
        chemin_complet = safe_join(settings.PRIVATE_MEDIA_ROOT, chemin)
    except SuspiciousFileOperation:
        raise Http404
    try:
        return FileResponse(open(chemin_complet, 'rb'), content_type='application/pdf')
    except (FileNotFoundError, IsADirectoryError):
        raise Http404


# ------------------------------------------------------------- Paiement -----
@login_required
def paiement(request, pk):
    livre = get_object_or_404(Livre, pk=pk)

    if livre.est_gratuit:
        return redirect('bibliotheque:lire', pk=livre.pk)
    if a_deja_paye(request.user, livre):
        messages.info(request, "Vous avez déjà acheté ce livre.")
        return redirect('bibliotheque:lire', pk=livre.pk)

    form = PaiementForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            trx = enregistrer_paiement_simule(
                request.user, livre,
                form.cleaned_data['operateur'], form.cleaned_data['telephone'],
            )
        except PaiementDejaEffectue:
            messages.info(request, "Ce livre est déjà débloqué sur votre compte.")
            return redirect('bibliotheque:lire', pk=livre.pk)
        except PaiementImpossible:
            return redirect('bibliotheque:lire', pk=livre.pk)
        messages.success(
            request,
            f"Paiement simulé validé (réf. {trx.reference_courte}). Le livre est débloqué.",
        )
        return redirect('bibliotheque:lire', pk=livre.pk)

    return render(request, 'bibliotheque/paiement.html', {'livre': livre, 'form': form})


@login_required
def mes_transactions(request):
    transactions = Transaction.objects.filter(utilisateur=request.user).select_related('livre')
    return render(request, 'bibliotheque/mes_transactions.html', {'transactions': transactions})


@login_required
def recu(request, reference):
    trx = get_object_or_404(Transaction.objects.select_related('livre', 'utilisateur'), reference=reference)
    if trx.utilisateur_id != request.user.id:  # vérification du propriétaire
        raise PermissionDenied
    return render(request, 'bibliotheque/recu.html', {'transaction': trx})


# --------------------------------------------------------------- Erreurs ----
def erreur_403(request, exception=None):
    return render(request, '403.html', status=403)


def erreur_404(request, exception=None):
    return render(request, '404.html', status=404)


def erreur_500(request):
    return render(request, '500.html', status=500)
