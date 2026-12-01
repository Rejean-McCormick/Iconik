/* Vérifications statiques de non-régression, sans navigateur ni appel payant. */
'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname,'../web/index.html'),'utf8');
const script = fs.readFileSync(path.join(__dirname,'../web/personnages.js'),'utf8');
const css = fs.readFileSync(path.join(__dirname,'../web/style.css'),'utf8');
for (const id of ['avatar-load','avatar-workspace','avatar-cards','avatar-filter','avatar-presentation','avatar-origine',
  'avatar-approve-master','avatar-generate','avatar-publish','avatar-progress','avatar-estimate',
  'avatar-prompt-preview','avatar-edit-save','avatar-reference-save','avatar-role-index','avatar-stop',
  'profile','load','plan','generate','review','image-grid','v6-gallery-area','v6-quick-models','v6-quick-review']) {
  assert.equal((html.match(new RegExp(`id="${id}"`,'g')) || []).length,1,`ID unique et présent : ${id}`);
}
assert.match(html,/id="v6-characters-area"/);
assert.match(html,/id="v6-pedagogical-area" hidden/);
assert.match(html,/Approuver les portraits sélectionnés/);
assert.match(html,/Génération et budget/);
assert.match(html,/Éditer les prompts/);
assert.match(script,/for \(const row of rows\)/,'l’approbation en lot passe par la route existante');
assert.match(script,/request\('maitre'/,'la route de validation connue est réutilisée');
assert.match(script,/confirm\(`Tu as personnellement vérifié ces/,'confirmation humaine explicite');
assert.match(script,/function estimate\(/,'estimateur existant conservé');
assert.match(script,/function monitor\(/,'suivi des lots existant conservé');
assert.match(css,/\.v6-workflow-layout/,'nouvelle organisation du travail');
console.log('OK V6 : deux espaces, éléments conservés, approbation multiple et protections visibles');
