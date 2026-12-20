"""Tests automatisés : python manage.py test"""
import re
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .admin import TransactionAdmin
from .models import Categorie, Livre, Transaction
from .services import peut_lire

User = get_user_model()
PDF = b"%PDF-1.4\n1 0 obj\n<< >>\nendobj\ntrailer\n<< >>\n%%EOF\n"
DOSSIER_TEST = tempfile.mkdtemp()


def creer_livre(titre="Livre test", statut=Livre.Statut.GRATUIT, prix=0, auteur="Auteur Test", categorie=None):
    categorie = categorie or Categorie.objects.get_or_create(nom="Informatique")[0]
    return Livre.objects.create(
        titre=titre, auteur=auteur, categorie=categorie, description="Description.",
        statut=statut, prix=prix,
        fichier_pdf=SimpleUploadedFile("test.pdf", PDF, content_type="application/pdf"),
    )


@override_settings(MEDIA_ROOT=DOSSIER_TEST, PRIVATE_MEDIA_ROOT=DOSSIER_TEST)
class BaseTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DOSSIER_TEST, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@test.tg", "MotDePasse!2026", is_active=True)
        self.autre = User.objects.create_user("bob", "bob@test.tg", "MotDePasse!2026", is_active=True)


class InscriptionTests(BaseTest):
    donnees = {
        'first_name': 'Nina', 'last_name': 'Test', 'email': 'nina@test.tg', 'username': 'nina',
        'password1': 'UnMotDePasse!2026', 'password2': 'UnMotDePasse!2026',
    }

    def test_inscription_cree_compte_inactif_et_envoie_email(self):
        reponse = self.client.post(reverse('bibliotheque:inscription'), self.donnees)
        self.assertRedirects(reponse, reverse('bibliotheque:activation_envoyee'))
        nina = User.objects.get(username='nina')
        self.assertFalse(nina.is_active)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/activation/', mail.outbox[0].body)

    def test_activation_par_lien(self):
        self.client.post(reverse('bibliotheque:inscription'), self.donnees)
        lien = re.search(r'http://testserver(\S+)', mail.outbox[0].body).group(1)
        self.assertEqual(self.client.get(lien).status_code, 200)
        self.assertTrue(User.objects.get(username='nina').is_active)

    def test_jeton_invalide_refuse(self):
        self.client.post(reverse('bibliotheque:inscription'), self.donnees)
        url = reverse('bibliotheque:activation', kwargs={'uidb64': 'MQ', 'token': 'faux-jeton'})
        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertFalse(User.objects.get(username='nina').is_active)

    def test_email_unique_insensible_a_la_casse(self):
        donnees = dict(self.donnees, email='ALICE@test.tg')
        reponse = self.client.post(reverse('bibliotheque:inscription'), donnees)
        self.assertEqual(reponse.status_code, 200)
        self.assertFalse(User.objects.filter(username='nina').exists())


class ConnexionTests(BaseTest):
    def test_connexion_et_deconnexion(self):
        reponse = self.client.post(reverse('login'), {'username': 'alice', 'password': 'MotDePasse!2026'})
        self.assertRedirects(reponse, reverse('bibliotheque:accueil'))
        reponse = self.client.post(reverse('logout'))
        self.assertRedirects(reponse, reverse('bibliotheque:accueil'))

    def test_compte_inactif_ne_peut_pas_se_connecter(self):
        User.objects.create_user("inactif", "i@test.tg", "MotDePasse!2026", is_active=False)
        reponse = self.client.post(reverse('login'), {'username': 'inactif', 'password': 'MotDePasse!2026'})
        self.assertEqual(reponse.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_mot_de_passe_oublie_envoie_email(self):
        self.client.post(reverse('password_reset'), {'email': 'alice@test.tg'})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/comptes/reinitialisation/', mail.outbox[0].body)


class CatalogueTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.info = Categorie.objects.create(nom="Informatique")
        self.droit = Categorie.objects.create(nom="Droit")
        creer_livre("Python avancé", auteur="Koffi", categorie=self.info)
        creer_livre("Droit civil", auteur="Ama", categorie=self.droit)

    def test_catalogue_public(self):
        self.assertContains(self.client.get(reverse('bibliotheque:accueil')), "Python avancé")

    def test_recherche_par_titre_et_par_auteur(self):
        url = reverse('bibliotheque:accueil')
        r = self.client.get(url, {'q': 'python'})
        self.assertContains(r, "Python avancé")
        self.assertNotContains(r, "Droit civil")
        r = self.client.get(url, {'q': 'ama'})
        self.assertContains(r, "Droit civil")
        self.assertNotContains(r, "Python avancé")

    def test_filtre_par_categorie(self):
        r = self.client.get(reverse('bibliotheque:accueil'), {'categorie': self.droit.slug})
        self.assertContains(r, "Droit civil")
        self.assertNotContains(r, "Python avancé")

    def test_pagination(self):
        for i in range(10):
            creer_livre(f"Titre numéro {i}", categorie=self.info)
        r = self.client.get(reverse('bibliotheque:accueil'))
        self.assertEqual(len(r.context['page_obj']), 9)
        self.assertTrue(r.context['page_obj'].has_next())


class AccesLivresTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.gratuit = creer_livre("Gratuit", Livre.Statut.GRATUIT)
        self.premium = creer_livre("Premium", Livre.Statut.PREMIUM, prix=3000)

    def test_lecture_exige_connexion(self):
        url = reverse('bibliotheque:lire', args=[self.gratuit.pk])
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_pdf_exige_connexion(self):
        r = self.client.get(reverse('bibliotheque:pdf', args=[self.gratuit.pk]))
        self.assertEqual(r.status_code, 302)

    def test_livre_gratuit_lisible_et_pdf_servi(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('bibliotheque:lire', args=[self.gratuit.pk])).status_code, 200)
        r = self.client.get(reverse('bibliotheque:pdf', args=[self.gratuit.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(b''.join(r.streaming_content).startswith(b'%PDF-'))

    def test_premium_redirige_vers_paiement(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse('bibliotheque:lire', args=[self.premium.pk]))
        self.assertRedirects(r, reverse('bibliotheque:paiement', args=[self.premium.pk]))

    def test_pdf_premium_interdit_sans_paiement(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse('bibliotheque:pdf', args=[self.premium.pk]))
        self.assertEqual(r.status_code, 403)

    def test_pdf_premium_accessible_apres_paiement_uniquement_pour_l_acheteur(self):
        Transaction.objects.create(utilisateur=self.user, livre=self.premium, operateur='FLOOZ',
                                   telephone='90123456', montant=3000)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('bibliotheque:pdf', args=[self.premium.pk])).status_code, 200)
        self.client.force_login(self.autre)
        self.assertEqual(self.client.get(reverse('bibliotheque:pdf', args=[self.premium.pk])).status_code, 403)

    def test_le_pdf_n_est_pas_expose_par_media(self):
        chemin = self.gratuit.fichier_pdf.name  # ex. livres/test.pdf
        self.assertEqual(self.client.get(f"/media/{chemin}").status_code, 404)

    def test_peut_lire(self):
        self.assertTrue(peut_lire(self.user, self.gratuit))
        self.assertFalse(peut_lire(self.user, self.premium))


class PaiementTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.premium = creer_livre("Premium", Livre.Statut.PREMIUM, prix=3000)
        self.url = reverse('bibliotheque:paiement', args=[self.premium.pk])

    def test_paiement_requiert_connexion(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_paiement_flooz_et_tmoney(self):
        for operateur, utilisateur in (('FLOOZ', self.user), ('TMONEY', self.autre)):
            self.client.force_login(utilisateur)
            r = self.client.post(self.url, {'operateur': operateur, 'telephone': '+228 90 12 34 56'})
            self.assertRedirects(r, reverse('bibliotheque:lire', args=[self.premium.pk]))
            trx = Transaction.objects.get(utilisateur=utilisateur)
            self.assertEqual(trx.operateur, operateur)
            self.assertEqual(trx.telephone, '90123456')
            self.assertEqual(trx.statut, 'VALIDEE')

    def test_montant_pris_en_base_et_non_dans_le_navigateur(self):
        self.client.force_login(self.user)
        self.client.post(self.url, {'operateur': 'FLOOZ', 'telephone': '90123456', 'montant': '1'})
        self.assertEqual(Transaction.objects.get().montant, 3000)

    def test_pas_de_doublon(self):
        self.client.force_login(self.user)
        for _ in range(2):
            self.client.post(self.url, {'operateur': 'FLOOZ', 'telephone': '90123456'})
        self.assertEqual(Transaction.objects.count(), 1)

    def test_numero_invalide_refuse(self):
        self.client.force_login(self.user)
        r = self.client.post(self.url, {'operateur': 'FLOOZ', 'telephone': '123'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_operateur_invalide_refuse(self):
        self.client.force_login(self.user)
        self.client.post(self.url, {'operateur': 'PAYPAL', 'telephone': '90123456'})
        self.assertEqual(Transaction.objects.count(), 0)

    def test_recu_reserve_au_proprietaire(self):
        trx = Transaction.objects.create(utilisateur=self.user, livre=self.premium, operateur='FLOOZ',
                                         telephone='90123456', montant=3000)
        url = reverse('bibliotheque:recu', args=[trx.reference])
        self.client.force_login(self.autre)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 200)


class ModeleEtAdminTests(BaseTest):
    def test_premium_sans_prix_invalide(self):
        from django.core.exceptions import ValidationError
        livre = Livre(titre="X", auteur="Y", categorie=Categorie.objects.create(nom="Z"),
                      description="d", statut=Livre.Statut.PREMIUM, prix=0)
        with self.assertRaises(ValidationError):
            livre.clean()

    def test_gratuit_force_prix_zero(self):
        self.assertEqual(creer_livre("G", Livre.Statut.GRATUIT, prix=999).prix, 0)

    def test_pdf_invalide_refuse(self):
        from django.core.exceptions import ValidationError
        from .validators import valider_pdf
        with self.assertRaises(ValidationError):
            valider_pdf(SimpleUploadedFile("faux.pdf", b"pas un pdf"))
        with self.assertRaises(ValidationError):
            valider_pdf(SimpleUploadedFile("script.exe", PDF))

    def test_transactions_en_lecture_seule_dans_l_admin(self):
        from django.contrib.admin.sites import site
        admin_trx = site._registry[Transaction]
        self.assertIsInstance(admin_trx, TransactionAdmin)
        self.assertFalse(admin_trx.has_add_permission(None))
        self.assertFalse(admin_trx.has_change_permission(None))
        self.assertFalse(admin_trx.has_delete_permission(None))

    def test_admin_accessible_au_superutilisateur(self):
        User.objects.create_superuser("root", "root@test.tg", "MotDePasse!2026")
        self.client.login(username="root", password="MotDePasse!2026")
        for chemin in ('categorie', 'livre', 'transaction'):
            self.assertEqual(self.client.get(f'/admin/bibliotheque/{chemin}/').status_code, 200)
        self.assertEqual(self.client.get('/admin/auth/user/').status_code, 200)

    def test_404_personnalise(self):
        self.assertEqual(self.client.get('/livres/99999/').status_code, 404)
