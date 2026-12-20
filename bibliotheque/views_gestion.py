"""Espace de gestion réservé aux administrateurs (/gestion/)."""
import logging
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.deletion import ProtectedError
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import emails
from .emails import EmailEnvoiErreur
from .forms import ReinitialisationForm
from .forms_gestion import CategorieForm, LivreForm, PrixForm, UtilisateurGestionForm
from .models import Categorie, Livre, Transaction
from .regles_comptes import ActionRefusee, verifier_suppression

User = get_user_model()
logger = logging.getLogger(__name__)
PAR_PAGE = 10


def admin_requis(vue):
    """Connexion obligatoire ET rôle administrateur (is_staff) actif, vérifiés à CHAQUE requête."""
    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not (request.user.is_staff and request.user.is_active):
            raise PermissionDenied
        return vue(request, *args, **kwargs)
    return enveloppe


def _page(request, queryset):
    return Paginator(queryset, PAR_PAGE).get_page(request.GET.get('page'))


def _qs_sans_page(request):
    p = request.GET.copy()
    p.pop('page', None)
    return p.urlencode()


# ------------------------------------------------------------ Tableau de bord --
@admin_requis
def tableau_de_bord(request):
    maintenant = timezone.now()
    il_y_a_7, il_y_a_30 = maintenant - timedelta(days=7), maintenant - timedelta(days=30)
    nb_livres = Livre.objects.count()
    nb_premium = Livre.objects.filter(statut=Livre.Statut.PREMIUM).count()
    valides = Transaction.objects.filter(statut=Transaction.Statut.VALIDEE)

    # Inscriptions et revenus des 14 derniers jours (jours sans activité = 0)
    jours = [(maintenant - timedelta(days=i)).date() for i in range(13, -1, -1)]
    debut = maintenant - timedelta(days=14)
    insc = dict(User.objects.filter(date_joined__gte=debut).annotate(j=TruncDate('date_joined'))
                .values_list('j').annotate(n=Count('id')).values_list('j', 'n'))
    rev = dict(valides.filter(date_creation__gte=debut).annotate(j=TruncDate('date_creation'))
               .values_list('j').annotate(t=Sum('montant')).values_list('j', 't'))

    def barres(donnees, unite=''):
        valeurs = [donnees.get(j, 0) for j in jours]
        maxi = max(valeurs) or 1
        return [{'label': j.strftime('%d/%m'), 'valeur': val, 'pct': max(4, round(val * 100 / maxi)) if val else 2,
                 'unite': unite} for j, val in zip(jours, valeurs)]

    par_categorie = list(Categorie.objects.annotate(n=Count('livres')).order_by('-n', 'nom'))
    maxi_cat = max([c.n for c in par_categorie] or [1]) or 1
    for c in par_categorie:
        c.pct = round(c.n * 100 / maxi_cat)

    contexte = {
        'nb_utilisateurs': User.objects.count(),
        'nb_actifs': User.objects.filter(is_active=True).count(),
        'nb_attente': User.objects.filter(is_active=False).count(),
        'nb_admins': User.objects.filter(is_staff=True).count(),
        'nouveaux_7': User.objects.filter(date_joined__gte=il_y_a_7).count(),
        'nouveaux_30': User.objects.filter(date_joined__gte=il_y_a_30).count(),
        'nb_livres': nb_livres, 'nb_premium': nb_premium, 'nb_gratuits': nb_livres - nb_premium,
        'pct_premium': round(nb_premium * 100 / nb_livres) if nb_livres else 0,
        'nb_categories': Categorie.objects.count(),
        'nb_transactions': valides.count(),
        'revenu_total': valides.aggregate(t=Sum('montant'))['t'] or 0,
        'graph_inscriptions': barres(insc), 'graph_revenus': barres(rev, ' FCFA'),
        'par_categorie': par_categorie,
        'top_livres': Livre.objects.annotate(
            ventes=Count('transactions', filter=Q(transactions__statut='VALIDEE'))
        ).filter(ventes__gt=0).order_by('-ventes')[:5],
        'derniers_utilisateurs': User.objects.order_by('-date_joined')[:5],
        'dernieres_transactions': valides.select_related('livre', 'utilisateur')[:5],
    }
    return render(request, 'gestion/dashboard.html', contexte)


# -------------------------------------------------------------------- Livres --
@admin_requis
def livres_liste(request):
    livres = Livre.objects.select_related('categorie')
    q = request.GET.get('q', '').strip()
    statut = request.GET.get('statut', '')
    categorie = request.GET.get('categorie', '')
    if q:
        livres = livres.filter(Q(titre__icontains=q) | Q(auteur__icontains=q))
    if statut in Livre.Statut.values:
        livres = livres.filter(statut=statut)
    if categorie.isdigit():
        livres = livres.filter(categorie_id=int(categorie))
    tri = request.GET.get('tri', '-date_publication')
    if tri in ('titre', '-titre', 'prix', '-prix', 'date_publication', '-date_publication'):
        livres = livres.order_by(tri)
    return render(request, 'gestion/livres_liste.html', {
        'page_obj': _page(request, livres), 'categories': Categorie.objects.all(),
        'q': q, 'statut': statut, 'categorie': categorie, 'tri': tri,
        'querystring': _qs_sans_page(request), 'statuts': Livre.Statut.choices,
    })


@admin_requis
def livre_detail(request, pk):
    livre = get_object_or_404(Livre.objects.select_related('categorie'), pk=pk)
    ventes = livre.transactions.filter(statut='VALIDEE')
    return render(request, 'gestion/livre_detail.html', {
        'livre': livre, 'nb_ventes': ventes.count(),
        'revenu': ventes.aggregate(t=Sum('montant'))['t'] or 0,
    })


@admin_requis
def livre_creer(request):
    form = LivreForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        livre = form.save()
        messages.success(request, f"Le livre « {livre.titre} » a été ajouté.")
        return redirect('gestion:livre_detail', pk=livre.pk)
    return render(request, 'gestion/livre_form.html', {'form': form, 'titre_page': "Ajouter un livre"})


@admin_requis
def livre_modifier(request, pk):
    livre = get_object_or_404(Livre, pk=pk)
    form = LivreForm(request.POST or None, request.FILES or None, instance=livre)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f"Le livre « {livre.titre} » a été mis à jour.")
        return redirect('gestion:livre_detail', pk=livre.pk)
    return render(request, 'gestion/livre_form.html', {
        'form': form, 'livre': livre, 'titre_page': "Modifier le livre"})


@admin_requis
def livre_supprimer(request, pk):
    livre = get_object_or_404(Livre, pk=pk)
    if request.method == 'POST':
        titre = livre.titre
        try:
            livre.delete()
        except ProtectedError:
            messages.error(request, "Ce livre a déjà été acheté : il ne peut pas être supprimé afin de "
                                    "conserver l'historique des paiements.")
            return redirect('gestion:livre_detail', pk=pk)
        messages.success(request, f"Le livre « {titre} » a été supprimé.")
        return redirect('gestion:livres')
    return render(request, 'gestion/confirmer_suppression.html', {
        'objet': livre.titre, 'type': "ce livre", 'retour': 'gestion:livre_detail', 'retour_pk': pk,
        'avertissement': "Le fichier PDF et la couverture seront aussi supprimés. Cette action est définitive.",
    })


@admin_requis
def prix_liste(request):
    """Tous les livres Premium avec un champ de prix modifiable à la main."""
    q = request.GET.get('q', '').strip()
    livres = Livre.objects.filter(statut=Livre.Statut.PREMIUM).select_related('categorie').order_by('titre')
    if q:
        livres = livres.filter(Q(titre__icontains=q) | Q(auteur__icontains=q))
    return render(request, 'gestion/prix.html', {'page_obj': _page(request, livres), 'q': q,
                                                 'querystring': _qs_sans_page(request)})


@admin_requis
@require_POST
def livre_prix(request, pk):
    livre = get_object_or_404(Livre, pk=pk, statut=Livre.Statut.PREMIUM)
    form = PrixForm(request.POST)
    if form.is_valid():
        ancien = livre.prix
        livre.prix = form.cleaned_data['prix']
        livre.save(update_fields=['prix'])
        logger.info("Prix du livre #%s modifié par %s : %s -> %s", livre.pk, request.user, ancien, livre.prix)
        messages.success(request, f"Prix de « {livre.titre} » enregistré : {livre.prix} FCFA.")
    else:
        messages.error(request, f"« {livre.titre} » : {form.errors['prix'][0]}")
    return redirect(request.POST.get('suite') if request.POST.get('suite', '').startswith('/gestion/') else 'gestion:prix')


# ---------------------------------------------------------------- Catégories --
@admin_requis
def categories(request):
    form = CategorieForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        c = form.save()
        messages.success(request, f"Catégorie « {c.nom} » ajoutée.")
        return redirect('gestion:categories')
    return render(request, 'gestion/categories.html', {
        'form': form, 'categories': Categorie.objects.annotate(n=Count('livres'))})


@admin_requis
def categorie_modifier(request, pk):
    c = get_object_or_404(Categorie, pk=pk)
    form = CategorieForm(request.POST or None, instance=c)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Catégorie mise à jour.")
        return redirect('gestion:categories')
    return render(request, 'gestion/categorie_form.html', {'form': form, 'categorie': c})


@admin_requis
def categorie_supprimer(request, pk):
    c = get_object_or_404(Categorie, pk=pk)
    if request.method == 'POST':
        try:
            c.delete()
        except ProtectedError:
            messages.error(request, "Cette catégorie contient des livres : déplacez-les avant de la supprimer.")
        else:
            messages.success(request, f"Catégorie « {c.nom} » supprimée.")
        return redirect('gestion:categories')
    return render(request, 'gestion/confirmer_suppression.html', {
        'objet': c.nom, 'type': "cette catégorie", 'retour': 'gestion:categories', 'avertissement': "",
    })


# -------------------------------------------------------------- Utilisateurs --
@admin_requis
def utilisateurs_liste(request):
    users = User.objects.annotate(nb_achats=Count('transactions')).order_by('-date_joined')
    q = request.GET.get('q', '').strip()
    etat = request.GET.get('etat', '')
    role = request.GET.get('role', '')
    if q:
        users = users.filter(Q(username__icontains=q) | Q(email__icontains=q)
                             | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    if etat == 'actif':
        users = users.filter(is_active=True)
    elif etat == 'attente':
        users = users.filter(is_active=False)
    if role == 'admin':
        users = users.filter(is_staff=True)
    elif role == 'lecteur':
        users = users.filter(is_staff=False)
    return render(request, 'gestion/utilisateurs_liste.html', {
        'page_obj': _page(request, users), 'q': q, 'etat': etat, 'role': role,
        'querystring': _qs_sans_page(request)})


@admin_requis
def utilisateur_detail(request, pk):
    cible = get_object_or_404(User, pk=pk)
    try:
        verifier_suppression(request.user, cible)
        suppression_possible, raison = True, ''
    except ActionRefusee as exc:
        suppression_possible, raison = False, str(exc)
    return render(request, 'gestion/utilisateur_detail.html', {
        'cible': cible, 'transactions': cible.transactions.select_related('livre')[:10],
        'suppression_possible': suppression_possible, 'raison': raison})


@admin_requis
def utilisateur_modifier(request, pk):
    cible = get_object_or_404(User, pk=pk)
    if (cible.is_staff or cible.is_superuser) and not request.user.is_superuser:
        raise PermissionDenied
    form = UtilisateurGestionForm(request.POST or None, instance=cible, acteur=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f"Le compte « {cible.username} » a été mis à jour.")
        return redirect('gestion:utilisateur_detail', pk=pk)
    return render(request, 'gestion/utilisateur_form.html', {'form': form, 'cible': cible})


@admin_requis
@require_POST
def utilisateur_reinitialiser(request, pk):
    """Envoie à l'utilisateur un lien de réinitialisation (l'administrateur ne voit jamais le mot de passe)."""
    cible = get_object_or_404(User, pk=pk)
    if (cible.is_staff or cible.is_superuser) and not request.user.is_superuser:
        raise PermissionDenied
    form = ReinitialisationForm({'email': cible.email}, request=request)
    try:
        if form.is_valid():
            form.save(request=request, use_https=request.is_secure())
            messages.success(request, f"Lien de réinitialisation envoyé à {cible.email}.")
        else:
            messages.error(request, "Impossible d'envoyer le lien (compte inactif ou adresse invalide).")
    except EmailEnvoiErreur:
        messages.error(request, "L'e-mail n'a pas pu être envoyé. Vérifiez la configuration SMTP.")
    return redirect('gestion:utilisateur_detail', pk=pk)


@admin_requis
def utilisateur_supprimer(request, pk):
    cible = get_object_or_404(User, pk=pk)
    try:
        verifier_suppression(request.user, cible)  # contrôlé à l'affichage ET à la suppression
    except ActionRefusee as exc:
        messages.error(request, str(exc))
        return redirect('gestion:utilisateur_detail', pk=pk)
    if request.method == 'POST':
        nom = cible.username
        try:
            cible.delete()
        except ProtectedError:
            messages.error(request, "Ce compte est lié à des données protégées et ne peut pas être supprimé.")
            return redirect('gestion:utilisateur_detail', pk=pk)
        logger.warning("Compte '%s' supprimé par %s.", nom, request.user)
        messages.success(request, f"Le compte « {nom} » a été supprimé.")
        return redirect('gestion:utilisateurs')
    return render(request, 'gestion/confirmer_suppression.html', {
        'objet': f"{cible.get_full_name() or cible.username} ({cible.email})", 'type': "ce compte",
        'retour': 'gestion:utilisateur_detail', 'retour_pk': pk,
        'avertissement': "Le compte et ses informations personnelles seront supprimés définitivement."})


# -------------------------------------------------------------- Transactions --
@admin_requis
def transactions_liste(request):
    q = request.GET.get('q', '').strip()
    trx = Transaction.objects.select_related('livre', 'utilisateur')
    if q:
        trx = trx.filter(Q(utilisateur__username__icontains=q) | Q(utilisateur__email__icontains=q)
                         | Q(livre__titre__icontains=q) | Q(telephone__icontains=q))
    return render(request, 'gestion/transactions.html', {
        'page_obj': _page(request, trx), 'q': q, 'querystring': _qs_sans_page(request),
        'total': trx.filter(statut='VALIDEE').aggregate(t=Sum('montant'))['t'] or 0})
