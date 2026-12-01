/* V5 — accueil de l'Atelier : Ékole Québec ou École Pastorale.
 * Aucune API nouvelle, aucune génération automatique.
 */
'use strict';
(() => {
  const el = id => document.getElementById(id);
  const chooser = el('atelier-project-chooser');
  const status = el('atelier-project-status');
  const quebec = el('atelier-project-quebec');
  const pastorale = el('atelier-project-pastorale');
  const profile = el('profile');
  let pending = false;

  const profileAvailable = () => Array.from(profile.options).some(option => option.value === 'ecole-pastorale');
  const setBrand = (value) => {
    const brand = document.querySelector('.v6-brand small');
    if (brand) brand.textContent = value;
  };

  function openChooser() {
    chooser.hidden = false;
    status.textContent = '';
    pending = false;
    quebec.disabled = pastorale.disabled = false;
    quebec.focus();
  }

  function closeChooser() {
    chooser.hidden = true;
    status.textContent = '';
  }

  function activateArea(area) {
    const nav = document.querySelector('.v6-nav-item[data-area="' + area + '"]');
    if (!nav) throw new Error('Navigation Atelier Images introuvable.');
    nav.click();
  }

  function waitForPastoraleProfile() {
    if (profileAvailable()) return Promise.resolve();
    return new Promise((resolve, reject) => {
      let finished = false;
      const observer = new MutationObserver(() => {
        if (profileAvailable()) finish(true);
      });
      const timeout = setTimeout(() => finish(false), 15000);
      function finish(ok) {
        if (finished) return;
        finished = true;
        observer.disconnect();
        clearTimeout(timeout);
        ok ? resolve() : reject(new Error('Profil École Pastorale introuvable. Vérifie que les fichiers du profil sont installés.'));
      }
      observer.observe(profile, {childList: true, subtree: true});
      if (profileAvailable()) finish(true);
    });
  }

  quebec.addEventListener('click', () => {
    if (pending) return;
    activateArea('characters');
    setBrand('Ékole Québec');
    closeChooser();
  });

  pastorale.addEventListener('click', async () => {
    if (pending) return;
    pending = true;
    pastorale.disabled = quebec.disabled = true;
    status.textContent = 'Chargement du profil École Pastorale…';
    try {
      await waitForPastoraleProfile();
      profile.value = 'ecole-pastorale';
      profile.dispatchEvent(new Event('change', {bubbles: true}));
      activateArea('pedagogical');
      setBrand('École Pastorale');
      closeChooser();
      // Même action que le bouton « Charger le catalogue » : charge aussi le comparateur.
      el('load').click();
    } catch (error) {
      status.textContent = error.message;
      pending = false;
      pastorale.disabled = quebec.disabled = false;
    }
  });

  el('atelier-project-switch').addEventListener('click', openChooser);
  // Le sélecteur est visible dès le chargement HTML, avant toute réponse de l'API.
  quebec.focus();
})();
