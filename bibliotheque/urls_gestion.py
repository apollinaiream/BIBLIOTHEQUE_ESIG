from django.urls import path

from . import views_gestion as v

app_name = 'gestion'

urlpatterns = [
    path('', v.tableau_de_bord, name='dashboard'),
    path('livres/', v.livres_liste, name='livres'),
    path('livres/nouveau/', v.livre_creer, name='livre_creer'),
    path('livres/prix/', v.prix_liste, name='prix'),
    path('livres/<int:pk>/', v.livre_detail, name='livre_detail'),
    path('livres/<int:pk>/modifier/', v.livre_modifier, name='livre_modifier'),
    path('livres/<int:pk>/prix/', v.livre_prix, name='livre_prix'),
    path('livres/<int:pk>/supprimer/', v.livre_supprimer, name='livre_supprimer'),
    path('categories/', v.categories, name='categories'),
    path('categories/<int:pk>/modifier/', v.categorie_modifier, name='categorie_modifier'),
    path('categories/<int:pk>/supprimer/', v.categorie_supprimer, name='categorie_supprimer'),
    path('utilisateurs/', v.utilisateurs_liste, name='utilisateurs'),
    path('utilisateurs/<int:pk>/', v.utilisateur_detail, name='utilisateur_detail'),
    path('utilisateurs/<int:pk>/modifier/', v.utilisateur_modifier, name='utilisateur_modifier'),
    path('utilisateurs/<int:pk>/reinitialiser/', v.utilisateur_reinitialiser, name='utilisateur_reinitialiser'),
    path('utilisateurs/<int:pk>/supprimer/', v.utilisateur_supprimer, name='utilisateur_supprimer'),
    path('transactions/', v.transactions_liste, name='transactions'),
]
