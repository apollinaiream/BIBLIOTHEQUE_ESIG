from django.urls import path

from . import views

app_name = 'bibliotheque'

urlpatterns = [
    path('', views.accueil, name='accueil'),
    path('livres/<int:pk>/', views.livre_detail, name='detail'),
    path('livres/<int:pk>/lire/', views.lire_livre, name='lire'),
    path('livres/<int:pk>/pdf/', views.servir_pdf, name='pdf'),
    path('livres/<int:pk>/payer/', views.paiement, name='paiement'),
    path('mes-achats/', views.mes_transactions, name='transactions'),
    path('recu/<uuid:reference>/', views.recu, name='recu'),
    path('inscription/', views.inscription, name='inscription'),
    path('inscription/envoyee/', views.activation_envoyee, name='activation_envoyee'),
    path('inscription/renvoyer/', views.renvoyer_activation, name='activation_renvoi'),
    path('activation/<uidb64>/<token>/', views.activation, name='activation'),
    path('prive/<path:chemin>', views.fichier_prive_staff, name='fichier_prive'),
]
