"""Routage principal du projet."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from bibliotheque import views
from bibliotheque.forms import ConnexionForm

urlpatterns = [
    path('admin/', admin.site.urls),

    # Connexion / déconnexion (vues natives + templates personnalisés)
    path('comptes/connexion/', auth_views.LoginView.as_view(
        template_name='registration/login.html',
        authentication_form=ConnexionForm,
        redirect_authenticated_user=True,
    ), name='login'),
    path('comptes/deconnexion/', auth_views.LogoutView.as_view(), name='logout'),

    # Mot de passe oublié : e-mail réel + lien temporaire à usage unique
    path('comptes/mot-de-passe/', views.MotDePasseOublieView.as_view(), name='password_reset'),
    path('comptes/mot-de-passe/envoye/', auth_views.PasswordResetDoneView.as_view(
        template_name='registration/password_reset_done.html',
    ), name='password_reset_done'),
    path('comptes/reinitialisation/<uidb64>/<token>/', views.NouveauMotDePasseView.as_view(),
         name='password_reset_confirm'),
    path('comptes/reinitialisation/terminee/', auth_views.PasswordResetCompleteView.as_view(
        template_name='registration/password_reset_complete.html',
    ), name='password_reset_complete'),

    # Espace de gestion (administrateur)
    path('gestion/', include('bibliotheque.urls_gestion')),

    path('', include('bibliotheque.urls')),
]

# Gestion personnalisée des erreurs 403 et 404
handler403 = 'bibliotheque.views.erreur_403'
handler404 = 'bibliotheque.views.erreur_404'
handler500 = 'bibliotheque.views.erreur_500'

# Les couvertures (publiques) sont servies par Django uniquement en développement.
# Les PDF, eux, ne sont JAMAIS servis par ce mécanisme (voir PRIVATE_MEDIA_ROOT).
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
