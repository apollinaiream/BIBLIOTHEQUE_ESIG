/* ESIG Global Success - comportements légers (aucune dépendance). */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* Notifications : fermeture manuelle + disparition automatique (les erreurs restent plus longtemps). */
  $$('.toast').forEach(function (t) {
    var fermer = function () { t.classList.add('sortie'); setTimeout(function () { t.remove(); }, 320); };
    var x = $('.toast-x', t); if (x) x.addEventListener('click', fermer);
    setTimeout(fermer, t.classList.contains('toast-error') ? 9000 : 5500);
  });

  /* Afficher / masquer le mot de passe. */
  $$('.btn-oeil').forEach(function (b) {
    b.addEventListener('click', function () {
      var champ = b.parentElement.querySelector('input');
      var visible = champ.type === 'password';
      champ.type = visible ? 'text' : 'password';
      b.setAttribute('aria-pressed', visible ? 'true' : 'false');
      b.setAttribute('aria-label', visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe');
      champ.focus();
    });
  });

  /* Indicateur de chargement à l'envoi d'un formulaire + anti double-clic. */
  $$('form').forEach(function (f) {
    f.addEventListener('submit', function (e) {
      if (e.defaultPrevented) return;
      var b = $('button[type=submit]:not([data-sans-chargement])', f);
      if (!b) return;
      if (b.classList.contains('is-loading')) { e.preventDefault(); return; }
      b.classList.add('is-loading'); b.setAttribute('aria-busy', 'true');
    });
  });
  window.addEventListener('pageshow', function (e) {  // retour arrière : on réinitialise les boutons
    if (e.persisted) $$('.is-loading').forEach(function (b) { b.classList.remove('is-loading'); b.removeAttribute('aria-busy'); });
  });

  /* Prix : boutons +/- (raccourci), jamais imposé : la saisie manuelle reste libre. */
  var nombre = function (v) { var n = parseInt(String(v).replace(/\D/g, ''), 10); return isNaN(n) ? 0 : n; };
  $$('.prix-saisie').forEach(function (bloc) {
    var champ = $('input', bloc), pas = nombre(bloc.getAttribute('data-pas')) || 500;
    $$('.pas', bloc).forEach(function (b) {
      b.addEventListener('click', function () {
        var d = b.getAttribute('data-sens') === '+' ? pas : -pas;
        champ.value = Math.max(0, nombre(champ.value) + d); champ.dispatchEvent(new Event('input', { bubbles: true }));
      });
    });
  });

  /* Formulaire livre : le prix n'apparaît que pour un livre Premium. */
  var statut = $('#id_statut'), blocPrix = $('[data-bloc-prix]');
  if (statut && blocPrix) {
    var maj = function () { blocPrix.hidden = statut.value !== 'PREMIUM'; };
    statut.addEventListener('change', maj); maj();
  }

  /* Menu latéral mobile (gestion). */
  var shell = $('.shell'), bl = $('.btn-lateral');
  if (shell && bl) {
    var bascule = function (o) { shell.classList.toggle('ouvert', o); bl.setAttribute('aria-expanded', o); };
    bl.addEventListener('click', function () { bascule(!shell.classList.contains('ouvert')); });
    var fond = $('.fond-lateral'); if (fond) fond.addEventListener('click', function () { bascule(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') bascule(false); });
  }

  /* Confirmation avant suppression : fenêtre modale. Sans JavaScript, le lien mène à une page de confirmation. */
  var dlg = $('#dlg-confirm');
  if (dlg && typeof dlg.showModal === 'function') {
    $$('a[data-confirmer]').forEach(function (a) {
      a.addEventListener('click', function (e) {
        e.preventDefault();
        $('#dlg-nom', dlg).textContent = a.getAttribute('data-nom') || '';
        $('#dlg-type', dlg).textContent = a.getAttribute('data-type') || 'cet élément';
        $('#dlg-avert', dlg).textContent = a.getAttribute('data-avert') || '';
        $('form', dlg).setAttribute('action', a.getAttribute('href'));
        dlg.showModal();
      });
    });
    $$('[data-fermer]', dlg).forEach(function (b) { b.addEventListener('click', function () { dlg.close(); }); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  }
})();
