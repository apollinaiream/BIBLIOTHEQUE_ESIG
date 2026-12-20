"""
Jetons de sécurité des liens envoyés par e-mail.

* Réinitialisation du mot de passe : jeton natif de Django (`default_token_generator`).
  Il est temporaire (settings.PASSWORD_RESET_TIMEOUT, 1 h par défaut) et à USAGE UNIQUE,
  car il est calculé à partir du hash du mot de passe actuel : dès que le mot de passe
  change, tous les anciens liens deviennent invalides.
* Activation du compte : jeton dédié ci-dessous (durée propre : settings.ACTIVATION_TIMEOUT).
  Il dépend de `is_active` : une fois le compte activé, le lien ne fonctionne plus.
"""
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.crypto import constant_time_compare
from django.utils.http import base36_to_int


class ActivationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = 'bibliotheque.tokens.ActivationTokenGenerator'

    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.is_active}{user.password}{user.email}{timestamp}"

    def check_token(self, user, token):
        if not (user and token):
            return False
        try:
            ts_b36, _ = token.split('-')
            ts = base36_to_int(ts_b36)
        except ValueError:
            return False
        for secret in [self.secret, *self.secret_fallbacks]:
            if constant_time_compare(self._make_token_with_timestamp(user, ts, secret), token):
                break
        else:
            return False
        return (self._num_seconds(self._now()) - ts) <= settings.ACTIVATION_TIMEOUT


activation_token_generator = ActivationTokenGenerator()
