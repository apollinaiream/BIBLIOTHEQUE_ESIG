# Bibliothèque virtuelle - ESIG Global Success

Projet Django (Python 3, SQLite, HTML5, CSS3 pur, JavaScript léger). Aucun framework externe, aucun CDN.

## Installation (Ubuntu)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # puis renseignez vos valeurs (SMTP...)
python manage.py migrate             # la migration initiale est fournie
python manage.py charger_demo        # catégories, livres, comptes de démonstration
python manage.py runserver
```

Site : http://127.0.0.1:8000/ - Administration : http://127.0.0.1:8000/admin/

Comptes de démonstration (créés par `charger_demo`) :

| Rôle | Identifiant | Mot de passe |
Comptes de démonstration : voir la commande `charger_demo` (usage local uniquement, ne jamais utiliser en production).

Sans données de démonstration : `python manage.py createsuperuser`.

## Logo

`static/images/logo_esig.png` est le **logo officiel** ESIG Global Success (fichier fourni, non modifié). Il est aussi intégré aux e-mails.

## Tests

```bash
python manage.py test -v 2
```

## Sécurité des PDF

Les PDF sont stockés dans `private_media/` (hors `MEDIA_ROOT`, aucune URL publique).
Ils ne sont servis que par `/livres/<id>/pdf/` : connexion + livre gratuit ou transaction validée.
Les couvertures restent publiques dans `media/`.

## Paiement

Simulation académique Flooz / TMoney : aucun argent réel, aucune API d'opérateur.
Le montant est lu en base ; une contrainte d'unicité empêche les doublons.

## E-mails (envoi réel)

Les identifiants ne sont **jamais dans le code** : variables d'environnement ou fichier `.env` (ignoré par Git, modèle : `.env.example`).

1. Créez un compte chez un fournisseur SMTP / transactionnel (Brevo, Resend, Mailjet, OVH, Gmail avec mot de passe d'application...).
2. Validez l'adresse ou le domaine d'expédition chez le fournisseur (sinon les e-mails sont rejetés ou classés en spam ; idéalement SPF + DKIM).
3. Renseignez `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`/`EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` et `SITE_URL` dans `.env`.
4. Testez : `python manage.py tester_email votre.adresse@exemple.com` (envoi réel ; erreur explicite si le serveur refuse).

Sans `EMAIL_HOST`, les e-mails s'affichent seulement dans le terminal (développement).
E-mails envoyés : confirmation d'inscription (lien d'activation, usage unique, 3 jours), bienvenue (après activation), réinitialisation du mot de passe (lien à usage unique, 1 h). Durées réglables : `ACTIVATION_TIMEOUT`, `PASSWORD_RESET_TIMEOUT` (secondes).

## Espace de gestion administrateur

`/gestion/` (comptes `is_staff`) : tableau de bord statistique, livres (ajout, modification, détail, suppression avec confirmation, recherche/filtres),
**prix Premium saisis librement** (page « Prix Premium » + champ du formulaire ; boutons +/- facultatifs), catégories, utilisateurs, transactions.
Règles de sécurité : on ne peut pas supprimer son propre compte ni le dernier administrateur ; seul un super-administrateur gère les comptes administrateurs ;
un compte ayant des paiements, un livre acheté ou une catégorie non vide ne sont pas supprimables (historique préservé). L'administration Django `/admin/` reste disponible et applique les mêmes protections.

## Production

`DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` (obligatoire), `DJANGO_ALLOWED_HOSTS`, `SITE_URL`, SMTP, `DJANGO_PROXY_SSL=1` derrière un proxy HTTPS, puis `python manage.py collectstatic`.
La limitation des tentatives (connexion, mot de passe oublié) utilise le cache Django : avec plusieurs processus, configurez un cache partagé (Redis, base de données).
Avec `DEBUG=0`, Django ne sert plus les couvertures : configurez le serveur web (Nginx) pour `/media/` uniquement.
**Ne jamais exposer `private_media/`.**

## Checklist de test manuel

1. Inscription -> e-mail reçu -> clic sur le lien -> compte actif -> e-mail de bienvenue.
2. Connexion / déconnexion.
3. Recherche par titre et auteur, filtre par catégorie, pagination.
4. Livre gratuit : lecture du PDF dans la page.
5. Livre Premium : redirection vers le paiement, paiement Flooz puis TMoney (autre compte), lecture débloquée.
6. Visiter `/media/livres/...` : 404 (PDF non exposé). Ouvrir `/livres/<id>/pdf/` d'un Premium non payé : 403.
7. `/admin/` : catégories, livres, utilisateurs (activer/désactiver), transactions en lecture seule.
