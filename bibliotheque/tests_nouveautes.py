"""Tests des évolutions : e-mails, prix saisis à la main, espace de gestion, sécurité des comptes."""
import re
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms_gestion import PrixField
from .models import Categorie, Livre, Transaction
from .tests import DOSSIER_TEST, PDF, BaseTest, creer_livre

User = get_user_model()
MDP = "MotDePasse!2026"
DONNEES_INSCRIPTION = {
    'first_name': 'Nina', 'last_name': 'Test', 'email': 'nina@test.tg', 'username': 'nina',
    'password1': 'UnMotDePasse!2026', 'password2': 'UnMotDePasse!2026',
}


class EmailsTests(BaseTest):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_email_inscription_html_texte_logo_et_destinataire(self):
        self.client.post(reverse('bibliotheque:inscription'), DONNEES_INSCRIPTION)
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ['nina@test.tg'])
        self.assertIn('ESIG Global Success', m.subject)
        self.assertIn('Bonjour Nina', m.body)
        html = m.alternatives[0][0]
        self.assertIn('Activer mon compte', html)
        self.assertIn('cid:logo_esig', html)
        self.assertTrue(any(p.get('Content-ID') == '<logo_esig>' for p in m.attachments))

    def test_echec_smtp_ne_plante_pas_et_propose_le_renvoi(self):
        with mock.patch('django.core.mail.message.EmailMessage.send', side_effect=OSError('SMTP down')):
            r = self.client.post(reverse('bibliotheque:inscription'), DONNEES_INSCRIPTION, follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(User.objects.filter(username='nina').exists())
        self.assertContains(r, "E-mail non envoyé")
        self.assertContains(r, reverse('bibliotheque:activation_renvoi'))

    def test_lien_activation_usage_unique_et_email_de_bienvenue(self):
        self.client.post(reverse('bibliotheque:inscription'), DONNEES_INSCRIPTION)
        lien = re.search(r'http://testserver(\S+)', mail.outbox[0].body).group(1)
        self.assertEqual(self.client.get(lien).status_code, 200)
        self.assertTrue(User.objects.get(username='nina').is_active)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn('Bienvenue', mail.outbox[1].subject)
        self.assertEqual(self.client.get(lien).status_code, 400)  # déjà utilisé

    @override_settings(ACTIVATION_TIMEOUT=-1)
    def test_lien_activation_expire(self):
        self.client.post(reverse('bibliotheque:inscription'), DONNEES_INSCRIPTION)
        lien = re.search(r'http://testserver(\S+)', mail.outbox[0].body).group(1)
        self.assertEqual(self.client.get(lien).status_code, 400)
        self.assertFalse(User.objects.get(username='nina').is_active)

    def test_renvoi_activation(self):
        User.objects.create_user('att', 'att@test.tg', MDP, is_active=False)
        self.client.post(reverse('bibliotheque:activation_renvoi'), {'email': 'att@test.tg'})
        self.assertEqual(len(mail.outbox), 1)
        self.client.post(reverse('bibliotheque:activation_renvoi'), {'email': 'inconnu@test.tg'})
        self.assertEqual(len(mail.outbox), 1)  # rien pour une adresse inconnue

    @override_settings(SITE_URL='https://bibliotheque.exemple.tg')
    def test_site_url_utilise_dans_les_liens(self):
        self.client.post(reverse('bibliotheque:inscription'), DONNEES_INSCRIPTION)
        self.assertIn('https://bibliotheque.exemple.tg/activation/', mail.outbox[0].body)


class MotDePasseOublieTests(BaseTest):
    def setUp(self):
        super().setUp()
        cache.clear()

    def _lien(self):
        self.client.post(reverse('password_reset'), {'email': 'alice@test.tg'})
        return re.search(r'http://testserver(\S+)', mail.outbox[-1].body).group(1)

    def test_email_reel_html_avec_lien(self):
        self.client.post(reverse('password_reset'), {'email': 'alice@test.tg'})
        m = mail.outbox[0]
        self.assertEqual(m.to, ['alice@test.tg'])
        self.assertIn('Choisir un nouveau mot de passe', m.alternatives[0][0])
        self.assertIn('cid:logo_esig', m.alternatives[0][0])

    def test_reinitialisation_complete_et_nouveau_mot_de_passe_en_base(self):
        lien = self._lien()
        r = self.client.get(lien, follow=True)  # Django redirige vers l'URL « set-password » en session
        url_form = r.redirect_chain[-1][0]
        r = self.client.post(url_form, {'new_password1': 'NouveauSecret!2027', 'new_password2': 'NouveauSecret!2027'})
        self.assertRedirects(r, reverse('password_reset_complete'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NouveauSecret!2027'))
        self.assertTrue(self.user.password.startswith('pbkdf2_'))  # haché, jamais en clair
        self.assertTrue(self.client.login(username='alice', password='NouveauSecret!2027'))

    def test_lien_a_usage_unique(self):
        lien = self._lien()
        r = self.client.get(lien, follow=True)
        self.client.post(r.redirect_chain[-1][0], {'new_password1': 'NouveauSecret!2027', 'new_password2': 'NouveauSecret!2027'})
        neuf = self.client.__class__()  # nouveau navigateur
        self.assertContains(neuf.get(lien, follow=True), "Lien invalide")

    def test_lien_temporaire(self):
        lien = self._lien()
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertContains(self.client.get(lien, follow=True), "Lien invalide")

    def test_adresse_inconnue_meme_reponse_sans_envoi(self):
        r = self.client.post(reverse('password_reset'), {'email': 'personne@test.tg'})
        self.assertRedirects(r, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

    def test_echec_envoi_message_clair(self):
        with mock.patch('django.core.mail.message.EmailMessage.send', side_effect=OSError('SMTP down')):
            r = self.client.post(reverse('password_reset'), {'email': 'alice@test.tg'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "pas pu être envoyé")

    def test_limitation_des_demandes(self):
        for _ in range(5):
            self.client.post(reverse('password_reset'), {'email': 'alice@test.tg'})
        self.assertEqual(len(mail.outbox), 3)


class SecuriteConnexionTests(BaseTest):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_blocage_apres_echecs_repetes(self):
        for _ in range(5):
            self.client.post(reverse('login'), {'username': 'alice', 'password': 'faux'})
        r = self.client.post(reverse('login'), {'username': 'alice', 'password': MDP})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(r, "Trop de tentatives")

    def test_pages_publiques_ont_logo_et_oeil_mot_de_passe(self):
        for nom in ('login', 'bibliotheque:inscription'):
            r = self.client.get(reverse(nom))
            self.assertContains(r, 'logo_esig.png')
            self.assertContains(r, 'btn-oeil')
        self.assertContains(self.client.get(reverse('bibliotheque:accueil')), 'logo_esig.png')


class PrixTests(TestCase):
    def test_parsing_du_prix(self):
        f = PrixField()
        for saisie, attendu in (('3500', 3500), ('3 500', 3500), ('3.500', 3500), ('3\u202f500 FCFA', 3500), (' 12000 f cfa ', 12000)):
            self.assertEqual(f.clean(saisie), attendu, saisie)
        from django.core.exceptions import ValidationError
        for mauvais in ('abc', '35,5', '-100', '99999999999'):
            with self.assertRaises(ValidationError, msg=mauvais):
                f.clean(mauvais)


@override_settings(MEDIA_ROOT=DOSSIER_TEST, PRIVATE_MEDIA_ROOT=DOSSIER_TEST)
class GestionBaseTest(BaseTest):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.admin = User.objects.create_superuser('root', 'root@test.tg', MDP)
        self.cat = Categorie.objects.create(nom="Informatique")

    def donnees_livre(self, **extra):
        d = {'titre': 'Nouveau livre', 'auteur': 'Auteur', 'categorie': self.cat.pk, 'description': 'Desc.',
             'statut': 'PREMIUM', 'prix': '3 500',
             'fichier_pdf': SimpleUploadedFile('n.pdf', PDF, content_type='application/pdf')}
        d.update(extra)
        return d


class PrixGestionTests(GestionBaseTest):
    def test_saisie_manuelle_enregistree_en_base(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('gestion:livre_creer'), self.donnees_livre(prix='3 500 FCFA'))
        livre = Livre.objects.get(titre='Nouveau livre')
        self.assertRedirects(r, reverse('gestion:livre_detail', args=[livre.pk]))
        self.assertEqual(livre.prix, 3500)

    def test_prix_libre_non_multiple_du_pas(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('gestion:livre_creer'), self.donnees_livre(prix='1234'))
        self.assertEqual(Livre.objects.get().prix, 1234)

    def test_modification_ulterieure_page_prix(self):
        livre = creer_livre("Prem", Livre.Statut.PREMIUM, prix=3000, categorie=self.cat)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('gestion:prix')), 'value="3000"')
        self.client.post(reverse('gestion:livre_prix', args=[livre.pk]), {'prix': '4 250'})
        livre.refresh_from_db()
        self.assertEqual(livre.prix, 4250)

    def test_prix_invalide_ou_nul_refuse(self):
        livre = creer_livre("Prem", Livre.Statut.PREMIUM, prix=3000, categorie=self.cat)
        self.client.force_login(self.admin)
        for mauvais in ('0', 'abc', ''):
            self.client.post(reverse('gestion:livre_prix', args=[livre.pk]), {'prix': mauvais})
            livre.refresh_from_db()
            self.assertEqual(livre.prix, 3000, mauvais)

    def test_premium_sans_prix_refuse_a_la_creation(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('gestion:livre_creer'), self.donnees_livre(prix=''))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Livre.objects.exists())

    def test_modification_du_prix_via_le_formulaire_du_livre(self):
        livre = creer_livre("Prem", Livre.Statut.PREMIUM, prix=3000, categorie=self.cat)
        self.client.force_login(self.admin)
        d = self.donnees_livre(titre='Prem', prix='5000')
        d.pop('fichier_pdf')
        self.client.post(reverse('gestion:livre_modifier', args=[livre.pk]), d)
        livre.refresh_from_db()
        self.assertEqual(livre.prix, 5000)

    def test_prix_non_modifiable_par_un_lecteur(self):
        livre = creer_livre("Prem", Livre.Statut.PREMIUM, prix=3000, categorie=self.cat)
        self.client.force_login(self.user)
        r = self.client.post(reverse('gestion:livre_prix', args=[livre.pk]), {'prix': '1'})
        self.assertEqual(r.status_code, 403)
        livre.refresh_from_db()
        self.assertEqual(livre.prix, 3000)


class PermissionsGestionTests(GestionBaseTest):
    URLS = [('gestion:dashboard', []), ('gestion:livres', []), ('gestion:livre_creer', []), ('gestion:prix', []),
            ('gestion:categories', []), ('gestion:utilisateurs', []), ('gestion:transactions', [])]

    def test_anonyme_redirige_vers_connexion(self):
        for nom, args in self.URLS:
            r = self.client.get(reverse(nom, args=args))
            self.assertEqual(r.status_code, 302, nom)
            self.assertIn(reverse('login'), r['Location'])

    def test_lecteur_interdit(self):
        self.client.force_login(self.user)
        for nom, args in self.URLS:
            self.assertEqual(self.client.get(reverse(nom, args=args)).status_code, 403, nom)

    def test_admin_acces_et_donnees_reelles_du_tableau_de_bord(self):
        creer_livre("G", categorie=self.cat)
        creer_livre("P", Livre.Statut.PREMIUM, prix=2000, categorie=self.cat)
        self.client.force_login(self.admin)
        for nom, args in self.URLS:
            self.assertEqual(self.client.get(reverse(nom, args=args)).status_code, 200, nom)
        ctx = self.client.get(reverse('gestion:dashboard')).context
        self.assertEqual((ctx['nb_livres'], ctx['nb_premium'], ctx['nb_gratuits']), (2, 1, 1))
        self.assertEqual(ctx['nb_utilisateurs'], User.objects.count())
        self.assertEqual(ctx['nouveaux_7'], User.objects.count())

    def test_suppression_en_get_ne_supprime_pas(self):
        livre = creer_livre("X", categorie=self.cat)
        self.client.force_login(self.admin)
        r = self.client.get(reverse('gestion:livre_supprimer', args=[livre.pk]))
        self.assertContains(r, "Supprimer ce livre")
        self.assertTrue(Livre.objects.filter(pk=livre.pk).exists())

    def test_csrf_actif_sur_la_suppression(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.admin)
        livre = creer_livre("X", categorie=self.cat)
        self.assertEqual(c.post(reverse('gestion:livre_supprimer', args=[livre.pk])).status_code, 403)
        self.assertTrue(Livre.objects.filter(pk=livre.pk).exists())


class LivresGestionTests(GestionBaseTest):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_creer_modifier_supprimer_avec_nettoyage_des_fichiers(self):
        self.client.post(reverse('gestion:livre_creer'), self.donnees_livre(statut='GRATUIT', prix=''))
        livre = Livre.objects.get()
        self.assertEqual(livre.prix, 0)
        ancien = livre.fichier_pdf.path
        import os
        self.assertTrue(os.path.exists(ancien))
        d = self.donnees_livre(titre='Titre modifié', statut='GRATUIT', prix='',
                               fichier_pdf=SimpleUploadedFile('v2.pdf', PDF, content_type='application/pdf'))
        self.client.post(reverse('gestion:livre_modifier', args=[livre.pk]), d)
        livre.refresh_from_db()
        self.assertEqual(livre.titre, 'Titre modifié')
        self.assertFalse(os.path.exists(ancien))            # ancien PDF nettoyé
        self.assertTrue(os.path.exists(livre.fichier_pdf.path))
        nouveau = livre.fichier_pdf.path
        self.client.post(reverse('gestion:livre_supprimer', args=[livre.pk]))
        self.assertFalse(Livre.objects.exists())
        self.assertFalse(os.path.exists(nouveau))

    def test_pdf_invalide_refuse(self):
        r = self.client.post(reverse('gestion:livre_creer'), self.donnees_livre(
            fichier_pdf=SimpleUploadedFile('faux.pdf', b'pas un pdf')))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Livre.objects.exists())

    def test_livre_achete_non_supprimable(self):
        livre = creer_livre("Acheté", Livre.Statut.PREMIUM, prix=2000, categorie=self.cat)
        Transaction.objects.create(utilisateur=self.user, livre=livre, operateur='FLOOZ', telephone='90123456', montant=2000)
        r = self.client.post(reverse('gestion:livre_supprimer', args=[livre.pk]), follow=True)
        self.assertTrue(Livre.objects.filter(pk=livre.pk).exists())
        self.assertContains(r, "déjà été acheté")

    def test_recherche_et_filtres(self):
        creer_livre("Python avancé", categorie=self.cat, auteur="Koffi")
        creer_livre("Droit civil", Livre.Statut.PREMIUM, prix=1000, categorie=self.cat, auteur="Ama")
        url = reverse('gestion:livres')
        r = self.client.get(url, {'q': 'koffi'})
        self.assertContains(r, "Python avancé"); self.assertNotContains(r, "Droit civil")
        r = self.client.get(url, {'statut': 'PREMIUM'})
        self.assertContains(r, "Droit civil"); self.assertNotContains(r, "Python avancé")

    def test_categorie_avec_livres_non_supprimable(self):
        creer_livre("L", categorie=self.cat)
        self.client.post(reverse('gestion:categorie_supprimer', args=[self.cat.pk]))
        self.assertTrue(Categorie.objects.filter(pk=self.cat.pk).exists())


class UtilisateursGestionTests(GestionBaseTest):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_liste_et_recherche(self):
        r = self.client.get(reverse('gestion:utilisateurs'), {'q': 'alice'})
        self.assertContains(r, "alice@test.tg"); self.assertNotContains(r, "bob@test.tg")

    def test_suppression_d_un_utilisateur(self):
        r = self.client.post(reverse('gestion:utilisateur_supprimer', args=[self.autre.pk]))
        self.assertRedirects(r, reverse('gestion:utilisateurs'))
        self.assertFalse(User.objects.filter(pk=self.autre.pk).exists())

    def test_impossible_de_se_supprimer_soi_meme(self):
        self.client.post(reverse('gestion:utilisateur_supprimer', args=[self.admin.pk]))
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_dernier_administrateur_protege(self):
        staff = User.objects.create_user('chef', 'chef@test.tg', MDP, is_staff=True, is_superuser=True)
        self.client.force_login(staff)
        self.admin.delete()  # il ne reste que « chef »
        self.client.post(reverse('gestion:utilisateur_supprimer', args=[staff.pk]))
        self.assertTrue(User.objects.filter(pk=staff.pk).exists())
        from .regles_comptes import ActionRefusee, verifier_modification
        with self.assertRaises(ActionRefusee):
            verifier_modification(staff, staff, nouvel_actif=True, nouveau_staff=False)

    def test_deuxieme_admin_peut_etre_supprime_par_un_superadmin(self):
        autre = User.objects.create_user('adm2', 'adm2@test.tg', MDP, is_staff=True)
        self.client.post(reverse('gestion:utilisateur_supprimer', args=[autre.pk]))
        self.assertFalse(User.objects.filter(pk=autre.pk).exists())

    def test_admin_simple_ne_peut_pas_toucher_un_admin(self):
        simple = User.objects.create_user('adm', 'adm@test.tg', MDP, is_staff=True)
        self.client.force_login(simple)
        self.client.post(reverse('gestion:utilisateur_supprimer', args=[self.admin.pk]))
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
        self.assertEqual(self.client.get(reverse('gestion:utilisateur_modifier', args=[self.admin.pk])).status_code, 403)
        # et il ne peut pas s'attribuer le rôle de super-administrateur / promouvoir quelqu'un
        self.client.post(reverse('gestion:utilisateur_modifier', args=[self.user.pk]), {
            'first_name': 'A', 'last_name': 'B', 'email': 'alice@test.tg', 'is_active': 'on', 'is_staff': 'on'})
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)

    def test_utilisateur_avec_paiements_non_supprimable_mais_desactivable(self):
        livre = creer_livre("P", Livre.Statut.PREMIUM, prix=1000, categorie=self.cat)
        Transaction.objects.create(utilisateur=self.user, livre=livre, operateur='FLOOZ', telephone='90123456', montant=1000)
        self.client.post(reverse('gestion:utilisateur_supprimer', args=[self.user.pk]))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.client.post(reverse('gestion:utilisateur_modifier', args=[self.user.pk]), {
            'first_name': 'Alice', 'last_name': 'T', 'email': 'alice@test.tg'})  # is_active absent = désactivé
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_modification_et_email_unique(self):
        url = reverse('gestion:utilisateur_modifier', args=[self.user.pk])
        r = self.client.post(url, {'first_name': 'A', 'last_name': 'B', 'email': 'BOB@test.tg', 'is_active': 'on'})
        self.assertEqual(r.status_code, 200)  # e-mail déjà pris
        self.client.post(url, {'first_name': 'Alicia', 'last_name': 'B', 'email': 'nouvelle@test.tg', 'is_active': 'on'})
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.email), ('Alicia', 'nouvelle@test.tg'))

    def test_pas_d_auto_desactivation(self):
        r = self.client.post(reverse('gestion:utilisateur_modifier', args=[self.admin.pk]), {
            'first_name': 'A', 'last_name': 'B', 'email': 'root@test.tg', 'is_staff': 'on'})  # is_active absent
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_envoi_lien_de_reinitialisation_par_l_admin(self):
        self.client.post(reverse('gestion:utilisateur_reinitialiser', args=[self.user.pk]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['alice@test.tg'])

    def test_admin_django_protege_soi_meme(self):
        from django.contrib.admin.sites import site
        admin_user = site._registry[User]
        req = mock.Mock(user=self.admin)
        self.assertFalse(admin_user.has_delete_permission(req, self.admin))
