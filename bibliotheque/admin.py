"""Administration Django (/admin) : catégories, livres, utilisateurs, transactions."""
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .forms_gestion import LivreForm
from .models import Categorie, Livre, Transaction
from .regles_comptes import ActionRefusee, verifier_suppression

User = get_user_model()

admin.site.site_header = "Administration - Bibliothèque ESIG Global Success"
admin.site.site_title = "Bibliothèque ESIG"
admin.site.index_title = "Gestion de la bibliothèque virtuelle"


@admin.register(Categorie)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ('nom', 'slug', 'nombre_livres')
    search_fields = ('nom', 'description')
    prepopulated_fields = {'slug': ('nom',)}

    @admin.display(description="Nombre de livres")
    def nombre_livres(self, obj):
        return obj.livres.count()


@admin.register(Livre)
class LivreAdmin(admin.ModelAdmin):
    form = LivreForm  # même saisie MANUELLE du prix que l'espace de gestion
    list_display = ('titre', 'auteur', 'categorie', 'statut', 'prix', 'date_publication')
    list_filter = ('statut', 'categorie', 'date_publication')
    search_fields = ('titre', 'auteur', 'description')
    readonly_fields = ('date_publication',)
    date_hierarchy = 'date_publication'
    fieldsets = (
        ("Informations", {'fields': ('titre', 'auteur', 'categorie', 'description')}),
        ("Fichiers", {'fields': ('couverture', 'fichier_pdf')}),
        ("Accès", {'fields': ('statut', 'prix', 'date_publication')}),
    )


admin.site.unregister(User)


@admin.register(User)
class UtilisateurAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_active', 'is_staff', 'date_joined')
    list_filter = ('is_active', 'is_staff', 'is_superuser')
    actions = ['activer_comptes', 'desactiver_comptes']

    def has_delete_permission(self, request, obj=None):
        """Interdit de supprimer son propre compte, le dernier admin ou un compte avec paiements."""
        if obj is not None:
            try:
                verifier_suppression(request.user, obj)
            except ActionRefusee:
                return False
        return super().has_delete_permission(request, obj)

    def delete_queryset(self, request, queryset):
        """Suppression groupée : les comptes protégés sont ignorés."""
        for cible in queryset:
            try:
                verifier_suppression(request.user, cible)
            except ActionRefusee as exc:
                self.message_user(request, f"{cible.username} ignoré : {exc}", level=messages.WARNING)
            else:
                cible.delete()

    @admin.action(description="Activer les comptes sélectionnés")
    def activer_comptes(self, request, queryset):
        n = queryset.update(is_active=True)
        self.message_user(request, f"{n} compte(s) activé(s).")

    @admin.action(description="Désactiver les comptes sélectionnés")
    def desactiver_comptes(self, request, queryset):
        n = 0
        for cible in queryset.exclude(pk=request.user.pk):
            if cible.is_staff and not User.objects.filter(is_staff=True, is_active=True).exclude(pk=cible.pk).exists():
                continue  # le dernier administrateur actif est protégé
            cible.is_active = False
            cible.save(update_fields=['is_active'])
            n += 1
        self.message_user(request, f"{n} compte(s) désactivé(s). Votre compte et le dernier administrateur sont ignorés.",
                          level=messages.SUCCESS)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    """Historique en LECTURE SEULE : aucune création, modification ni suppression."""
    list_display = ('reference', 'utilisateur', 'livre', 'montant_fcfa', 'operateur', 'statut', 'date_creation')
    list_filter = ('operateur', 'statut', 'date_creation')
    search_fields = ('reference', 'telephone', 'utilisateur__username', 'utilisateur__email', 'livre__titre')
    date_hierarchy = 'date_creation'

    @admin.display(description="Montant", ordering='montant')
    def montant_fcfa(self, obj):
        return f"{obj.montant} FCFA"

    def get_readonly_fields(self, request, obj=None):
        return [champ.name for champ in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False  # la fiche reste consultable (lecture seule)

    def has_delete_permission(self, request, obj=None):
        return False
