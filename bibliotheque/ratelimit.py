"""Limitation simple des tentatives (anti force brute, anti spam d'e-mails), basée sur le cache Django."""
from django.core.cache import cache


def ip_client(request):
    return request.META.get('REMOTE_ADDR', 'inconnue')


def _cle(nom, *parties):
    return 'rl:' + nom + ':' + ':'.join(str(p).lower() for p in parties)


def est_bloque(nom, maximum, *parties):
    return cache.get(_cle(nom, *parties), 0) >= maximum


def enregistrer(nom, fenetre_secondes, *parties):
    cle = _cle(nom, *parties)
    try:
        cache.incr(cle)
    except ValueError:
        cache.set(cle, 1, fenetre_secondes)


def reinitialiser(nom, *parties):
    cache.delete(_cle(nom, *parties))
