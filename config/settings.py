"""
Configuration Django - Bibliothèque virtuelle ESIG Global Success.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _charger_env(chemin):
    """Charge un fichier .env (CLE=valeur) sans dépendance externe.

    Les variables déjà définies dans l'environnement ne sont jamais écrasées.
    Le fichier .env est ignoré par Git (voir .gitignore) : il contient les secrets.
    """
    if not chemin.is_file():
        return
    for ligne in chemin.read_text(encoding='utf-8').splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith('#') or '=' not in ligne:
            continue
        cle, _, valeur = ligne.partition('=')
        os.environ.setdefault(cle.strip(), valeur.strip().strip('"').strip("'"))


_charger_env(BASE_DIR / '.env')


def _bool(nom, defaut='0'):
    return os.environ.get(nom, defaut).strip().lower() in ('1', 'true', 'oui', 'yes', 'on')


# --- Sécurité -------------------------------------------------------------
# En production : définir DJANGO_SECRET_KEY, DJANGO_DEBUG=0 et DJANGO_ALLOWED_HOSTS.
_CLE_DEV = 'dev-uniquement-cle-a-remplacer-en-production-esig-2026'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', _CLE_DEV)
DEBUG = _bool('DJANGO_DEBUG', '1')
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]
if not DEBUG and SECRET_KEY == _CLE_DEV:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY doit être défini (clé secrète unique) quand DJANGO_DEBUG=0.")

# URL publique du site (ex. https://bibliotheque.esig-gs.com), utilisée dans les liens des e-mails.
# Si elle est vide, l'adresse de la requête en cours est utilisée.
SITE_URL = os.environ.get('SITE_URL', '').rstrip('/')

# --- Applications ---------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'bibliotheque.apps.BibliothequeConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',  # protection CSRF
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

# --- Templates ------------------------------------------------------------
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'bibliotheque.context_processors.site',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# --- Base de données (SQLite + ORM) --------------------------------------
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- Validation des mots de passe ----------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Durée de validité (secondes) des liens de RÉINITIALISATION du mot de passe : 1 heure par défaut.
# Ces liens sont aussi à usage unique (le jeton dépend du mot de passe actuel).
PASSWORD_RESET_TIMEOUT = int(os.environ.get('PASSWORD_RESET_TIMEOUT', 60 * 60))
# Durée de validité des liens d'ACTIVATION de compte : 3 jours par défaut.
ACTIVATION_TIMEOUT = int(os.environ.get('ACTIVATION_TIMEOUT', 60 * 60 * 24 * 3))

# Protection contre les tentatives répétées (connexion, mot de passe oublié, renvoi d'activation).
CONNEXION_MAX_ECHECS = 5
CONNEXION_BLOCAGE_SECONDES = 5 * 60

# --- Authentification -----------------------------------------------------
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'bibliotheque:accueil'
LOGOUT_REDIRECT_URL = 'bibliotheque:accueil'

# --- Internationalisation -------------------------------------------------
LANGUAGE_CODE = 'fr'
TIME_ZONE = 'Africa/Lome'
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

# --- Fichiers statiques ---------------------------------------------------
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

# --- Fichiers médias PUBLICS (couvertures uniquement) --------------------
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# --- Fichiers PRIVÉS (PDF) : jamais exposés par une URL publique ---------
# Servis uniquement par la vue protégée « servir_pdf ».
PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'

# Limites de téléversement (en Mo), utilisées par bibliotheque/validators.py
TAILLE_MAX_PDF_MO = 50
TAILLE_MAX_IMAGE_MO = 5

# Le PDF est affiché dans une <iframe> de NOTRE site : on autorise le même domaine.
X_FRAME_OPTIONS = 'SAMEORIGIN'

# --- E-mails --------------------------------------------------------------
# Les identifiants ne sont JAMAIS dans le code : ils viennent de variables d'environnement
# (ou du fichier .env, non versionné). Voir .env.example.
#   - EMAIL_HOST défini  -> envoi SMTP RÉEL (Brevo, Resend SMTP, Gmail, OVH, etc.)
#   - EMAIL_HOST absent  -> en développement uniquement, les e-mails s'affichent dans le terminal.
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_SSL = _bool('EMAIL_USE_SSL', '0')                       # port 465
EMAIL_USE_TLS = _bool('EMAIL_USE_TLS', '0' if EMAIL_USE_SSL else '1')  # port 587 (STARTTLS)
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', '15'))
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'ESIG Global Success <no-reply@esig.local>')
SERVER_EMAIL = DEFAULT_FROM_EMAIL
EMAIL_REPLY_TO = os.environ.get('EMAIL_REPLY_TO', '')

if EMAIL_HOST:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
EMAIL_REEL_CONFIGURE = bool(EMAIL_HOST)

# --- Durcissement en production (DEBUG = 0) ------------------------------
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'
    # Derrière un proxy HTTPS (Nginx, PaaS) : DJANGO_PROXY_SSL=1
    if _bool('DJANGO_PROXY_SSL'):
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
