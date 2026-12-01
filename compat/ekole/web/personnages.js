'use strict';
/* Extension indépendante du module de scènes : aucun état de l'atelier existant n'est remplacé. */
(() => {
  const el = id => document.getElementById(id);
  const isFree = () => el('avatar-mode').value === 'libre';
  let inventory = null;
  let selected = new Set();
  let busy = false;
  let monitoring = false;
  let editorData = null;
  let initialViewChosen = false;
  let editorScope = 'role';
  let editorInitial = '';
  const openRoles = new Set();
  const controls = ['avatar-mode','avatar-reroll','avatar-root','avatar-load','avatar-filter','avatar-presentation','avatar-origine','avatar-role-search','avatar-show-models','avatar-expand-all','avatar-collapse-all','avatar-target','avatar-reference-file',
    'avatar-reference-save','avatar-style','avatar-engine','avatar-background','avatar-token','avatar-overwrite',
    'avatar-select-all','avatar-select-masters','avatar-select-variants','avatar-select-poses','avatar-select-candidates','avatar-clear','avatar-preview-prompt',
    'avatar-edit-load','avatar-edit-scope','avatar-edit-text','avatar-edit-save','avatar-edit-reset',
    'avatar-generate','avatar-recut','avatar-approve-master','avatar-publish',
    'v6-quick-review','v6-quick-models','v6-quick-variants','v6-quick-poses','v6-quick-all'];

  async function request(endpoint, data) {
    const response = await fetch('/api/personnages/' + endpoint, {
      method: 'POST', headers: {'Content-Type': 'application/json',
        'X-Atelier-Session': document.querySelector('meta[name="atelier-session"]').content},
      body: JSON.stringify({...data, mode:el('avatar-mode').value})
    });
    const json = await response.json();
    if (!response.ok) throw Error(json.error || 'Erreur de l’atelier.');
    return json;
  }
  async function getStatus() {
    const response = await fetch('/api/etat');
    if (!response.ok) throw Error('Impossible de lire le suivi du lot.');
    return await response.json();
  }
  const root = () => el('avatar-root').value;
  function setBusy(value) {
    busy = value;
    controls.forEach(id => { el(id).disabled = value; });
    if (!value && !editorData) {
      ['avatar-edit-text','avatar-edit-save','avatar-edit-reset'].forEach(id => { el(id).disabled = true; });
    }
    el('avatar-stop').hidden = !value;
  }
  function notice(message, error=false) {
    el('avatar-status').textContent = message;
    el('avatar-status').classList.toggle('avatar-error', error);
  }
  async function attempt(work) {
    try { await work(); } catch (error) { notice(error.message, true); }
  }
  function editorDirty() {
    return editorData !== null && el('avatar-edit-text').value !== editorInitial;
  }
  function showEditorScope() {
    if (!editorData) return;
    editorScope = el('avatar-edit-scope').value;
    editorInitial = editorScope === 'role' ? editorData.role_text : editorData.image_text;
    el('avatar-edit-text').value = editorInitial;
    el('avatar-edit-target').textContent = `${editorData.id} · Rôle : ${editorData.role_id} · ` +
      (editorScope === 'role' ? 'Description commune aux deux genres, cinq origines et huit poses' : 'Exception pour cette image uniquement');
    el('avatar-edit-status').textContent = editorScope === 'role'
      ? (editorData.role_modified ? 'Description personnalisée enregistrée.' : 'Description d’origine affichée.') +
        (editorData.image_modified ? ' Attention : cette image possède aussi un prompt complet prioritaire.' : '')
      : (editorData.image_modified ? 'Prompt complet personnalisé enregistré. Prioritaire sur la description commune.' :
        'Prompt complet généré automatiquement. Enregistrer ici crée une exception pour cette image.');
    el('avatar-edit-text').disabled = busy;
    el('avatar-edit-save').disabled = busy;
    el('avatar-edit-reset').disabled = busy;
  }
  async function openPromptEditor(id, scope='role') {
    if (editorDirty() && !confirm('Des modifications ne sont pas enregistrées. Les abandonner ?')) return;
    editorData = await request('prompt-editeur', {root:root(), id, style:el('avatar-style').value});
    el('avatar-edit-scope').value = scope;
    showEditorScope();
    el('avatar-edit-text').focus();
  }
  async function refreshEditor() {
    const id = editorData.id;
    const scope = editorScope;
    editorData = await request('prompt-editeur', {root:root(), id, style:el('avatar-style').value});
    el('avatar-edit-scope').value = scope;
    showEditorScope();
    // L'aperçu lecture seule confirme le texte qui sera réellement envoyé.
    el('avatar-prompt-preview').value = editorData.prompt_effectif;
    el('avatar-prompt-meta').textContent = `${id} · prompt actuel enregistré`;
  }
  function chosenInView() {
    return inventory?.assets.filter(visible).map(asset => asset.id) || [];
  }
  function visible(asset) {
    const filter = el('avatar-filter').value;
    if (el('avatar-presentation').value !== 'all' && asset.presentation !== el('avatar-presentation').value) return false;
    if (el('avatar-origine').value !== 'all' && (asset.origine || 'original') !== el('avatar-origine').value) return false;
    const query = el('avatar-role-search').value.trim().toLocaleLowerCase('fr');
    if (query && !(asset.role_nom || asset.role_id || '').toLocaleLowerCase('fr').includes(query) && !(asset.role_id || '').includes(query)) return false;
    return filter === 'all' || filter === asset.type || (filter === 'variants' && asset.phase === 'libre') ||
      (filter === 'masters-approved' && asset.phase === 'maitre' && asset.master_ready) ||
      (filter === 'masters-review' && asset.phase === 'maitre' && asset.candidate && !asset.master_ready) ||
      (filter === 'variants' && asset.phase === 'variante') ||
      (filter === 'missing' && !asset.candidate && asset.statut !== 'pret') ||
      (filter === 'candidate' && asset.candidate) ||
      (filter === 'unpublished' && asset.statut !== 'pret') ||
      (filter === 'pending-review' && asset.candidate && asset.statut !== 'pret') ||
      (filter === 'published' && asset.statut === 'pret');
  }
  function updateSelection() {
    el('avatar-selected').textContent = selected.size + ' image(s) sélectionnée(s).';
    updateEstimate();
  }
  // Tarifs indicatifs Replicate (USD, vérifiés 2026-11-16).
  // Hypothèses : 1 MP en sortie, 1 MP par référence (style pour maître ;
  // identité + style pour pose). Détourage local = 0 $, Bria = 0,018 $/image.
  // Pro : 0,015 $/run + 0,015 $/MP entrée et sortie.
  // Klein 9B : 0,002 $/MP entrée + 0,015 $/MP sortie.
  // Klein 4B : 0,001 $/MP entrée et sortie.
  const modelPrice = {
    'replicate-pro': {run: 0.015, input: 0.015, output: 0.015},
    'replicate-klein-9b': {run: 0, input: 0.002, output: 0.015},
    'replicate-klein-4b': {run: 0, input: 0.001, output: 0.001}
  };
  function engineFor(asset, policy){
    if (policy === 'auto-4b') return asset.phase === 'maitre' ? 'replicate-pro' : 'replicate-klein-4b';
    if (policy === 'auto-9b') return asset.phase === 'maitre' ? 'replicate-pro' : 'replicate-klein-9b';
    return policy;
  }
  function totalQuote(assets, policy, background, fullCollection=false){
    let generation=0, detourage=0, master=0, variant=0, poses=0;
    for (const asset of assets){
      const model=modelPrice[engineFor(asset,policy)];
      if (!model) throw Error('Modèle non estimable.');
      const inputMegapixels = asset.phase === 'libre' ? 0 : (asset.phase === 'maitre' ? 1 : 2);
      generation += model.run + model.input * inputMegapixels + model.output;
      detourage += background === 'bria' ? 0.018 : 0;
      if (asset.phase === 'maitre') master++;
      else if (asset.phase === 'variante') variant++;
      else poses++;
    }
    return {total:assets.length,master,variant,poses,generation,detourage,sum:generation+detourage};
  }
  function estimate(){
    const engine=el('avatar-engine').value;
    const background=el('avatar-background').value;
    const todo=(inventory?.assets||[]).filter(a=>selected.has(a.id) && (el('avatar-overwrite').checked || !a.candidate));
    const available=todo.filter(a=>a.phase==='libre'||a.phase==='maitre'||a.master_ready);
    const blocked=todo.length-available.length;
    return {engine,background,blocked,...totalQuote(available,engine,background)};
  }
  function updateEstimate(){
    const out=el('avatar-estimate'); if(!out)return;
    const e=estimate();
    const usd=n=>n.toLocaleString('fr-CA',{style:'currency',currency:'USD'});
    if(!e.total){
      out.textContent=e.blocked ? `${e.blocked} image(s) bloquée(s) : une référence préalable manque.` : 'Coût estimé : sélectionne des images à générer.';
    } else {
      const factureDetourage = e.background === 'bria'
        ? `Détourage Bria (option payante) : ${usd(e.detourage)}. Total estimé : ${usd(e.sum)}. `
        : 'Détourage Rembg effectué localement : gratuit, non facturé par Replicate. ';
      out.textContent=`Lot sélectionné : ${e.total} image(s). Génération Replicate estimée : ${usd(e.generation)}. `+
        factureDetourage+
        (isFree() ? 'Images libres, sans référence et sans approbation préalable. ' : `${e.master} maître(s) Pro, ${e.variant} neutre(s) dérivé(s) Klein, ${e.poses} pose(s) Klein. `)+
        (e.blocked? `${e.blocked} image(s) bloquée(s) : référence préalable requise. `:'')+
        `Hypothèse : ${isFree()?'aucune image de référence,':'1 MP par référence et'} sortie de 1 MP, sans reprises ni taxes.`;
    }
    const full=el('avatar-full-estimate');
    if(full){
      if(!inventory){full.textContent='Budget indicatif de la collection entière : chargement du catalogue requis.';return;}
      const q=totalQuote(inventory.assets,e.engine,e.background,true);
      const factureDetourage = e.background === 'bria'
        ? `Détourage Bria (option payante) : ${usd(q.detourage)}. Total estimé avec Bria : ${usd(q.sum)}. `
        : 'Détourage Rembg : gratuit, effectué localement et exclu du coût Replicate. ';
      full.textContent=isFree()
        ? `Mode libre : ${q.total} illustrations indépendantes. Génération Replicate estimée : ${usd(q.generation)}. ${factureDetourage}Aucune référence visuelle, aucune étape maître. Sorties de 1 MP, reprises et taxes exclues.`
        : `Budget théorique Replicate, génération seule : ${usd(q.generation)}. `+
          `${q.master} maîtres officiels Pro + ${q.variant} portraits neutres dérivés Klein + ${q.poses} poses Klein. `+
          factureDetourage+
          `Trois étapes : maîtres approuvés → portraits dérivés → poses. Références de 1 MP, sorties de 1 MP, reprises et taxes exclues.`;
    }
  }
  function render() {
    if (!inventory) return;
    const stats = inventory.counts;
    const libre = isFree();
    el('personnages-title').textContent = libre ? '38 rôles · 8 poses variées' : '38 rôles · 5 origines · 2 versions';
    if (el('personnages-title').nextElementSibling) el('personnages-title').nextElementSibling.textContent = libre ? '304 illustrations indépendantes, avec genre et apparence variés. Aucun maître nécessaire.' : 'Mode avancé : portraits maîtres, identités suivies et variantes dérivées.';
    document.querySelector('.v6-collection-total strong').textContent = libre ? '304' : '3 040';
    document.querySelector('.v6-collection-total span').textContent = libre ? 'illustrations libres' : 'images possibles';
    document.querySelector('.v6-kpis div:first-child span').textContent = libre ? 'Maître requis' : 'Maîtres approuvés';
    document.querySelector('.v6-kpis div:last-child span').textContent = libre ? 'Images prévues' : 'Poses potentielles';
    document.querySelector('.v6-process').innerHTML = libre ? '<span><b>1</b> Choisir les variantes</span><span><b>2</b> Générer</span><span><b>3</b> Vérifier</span><span><b>4</b> Publier</span>' : '<span><b>1</b> Approuver les 76 maîtres</span><span><b>2</b> Générer les portraits dérivés</span><span><b>3</b> Générer les poses</span><span><b>4</b> Publier</span>';
    ['avatar-approve-master','avatar-select-masters','avatar-select-variants','avatar-select-poses','avatar-reference-save','avatar-target','avatar-reference-file','avatar-show-models','v6-quick-review','v6-quick-models','v6-quick-variants'].forEach(id=>{el(id).hidden=libre;});
    el('avatar-reroll').hidden=!libre;
    el('v6-references').hidden=libre;
    if(el('avatar-engine').options?.[0]) el('avatar-engine').options[0].textContent = libre ? 'Économique · Klein 4B (sans maître)' : 'Automatique économique : Pro (maîtres) + Klein 4B (poses)';
    if(el('avatar-engine').options?.[1]) el('avatar-engine').options[1].textContent = libre ? 'Qualité · Klein 9B (sans maître)' : 'Automatique qualité : Pro (maîtres) + Klein 9B (poses)';
    el('v6-quick-poses').textContent = libre ? 'Les huit poses' : 'Les poses';
    el('v6-quick-all').textContent = libre ? 'Toutes les illustrations' : 'Toutes les images';
    el('v8-mode-description').textContent = libre ? '304 images : 38 rôles × 8 poses. Répartition aléatoire stable; les personnages changent entre les poses.' : 'Mode avancé avec 76 maîtres approuvés et les variantes historiques, sans aucune suppression.';
    el('avatar-counts').textContent = libre ? `${stats.total} illustrations libres prévues, ${stats.candidats} candidats présents et ${stats.publies} publiées. Aucun portrait maître requis.` : `${stats.total} ressources prévues : ${stats.maitres} maîtres officiels, ${stats.variantes || 0} portraits dérivés, ${stats.poses} poses, ${stats.candidats} candidats présents et ${stats.publies} publiés.`;
    el('v6-masters-count').textContent = libre ? 'Non' : `${stats.maitres_approuves} / ${stats.maitres}`;
    el('v6-candidates-count').textContent = String(stats.candidats);
    el('v6-published-count').textContent = String(stats.publies);
    el('v6-poses-count').textContent = libre ? `${stats.total}` : `${inventory.assets.filter(a=>a.phase==='pose' && a.master_ready).length} / ${stats.poses}`;
    const quickViews = {'v6-quick-review':'masters-review','v6-quick-models':'masters-approved',
      'v6-quick-variants':'variants','v6-quick-poses':'compagnon','v6-quick-all':'all'};
    for (const [id,filter] of Object.entries(quickViews)) {
      const isCurrent = el('avatar-filter').value === filter;
      el(id).classList.toggle('is-current', isCurrent);
      el(id).setAttribute('aria-pressed', String(isCurrent));
    }
    const host = el('avatar-cards');
    const index = el('avatar-role-index');
    host.replaceChildren(); index.replaceChildren();
    const grouped = new Map();
    for (const asset of inventory.assets.filter(visible)) {
      if (!grouped.has(asset.role_id)) grouped.set(asset.role_id, []);
      grouped.get(asset.role_id).push(asset);
    }
    const labels = new Map((inventory.roles || []).map(r => [r.id, r.nom]));
    for (const [role, assets] of [...grouped].sort((a,b) => (labels.get(a[0])||a[0]).localeCompare(labels.get(b[0])||b[0], 'fr'))) {
      const name = labels.get(role) || assets[0].role_nom || role;
      const jump = document.createElement('button');
      jump.type = 'button'; jump.textContent = name;
      jump.setAttribute('aria-expanded', String(openRoles.has(role)));
      jump.setAttribute('aria-controls', 'avatar-role-'+role);
      jump.addEventListener('click', () => {
        openRoles.add(role);render();
        const target = document.getElementById('avatar-role-'+role);
        target?.scrollIntoView({behavior:'smooth',block:'start'});
      });
      index.append(jump);
      const section=document.createElement('details');
      section.className='avatar-role-group'; section.id='avatar-role-'+role;
      section.open=openRoles.has(role);
      const summary=document.createElement('summary');
      summary.textContent=name;
      const count=document.createElement('span');count.className='avatar-role-count';
      count.textContent=`(${assets.length} image(s))`;
      summary.append(count);section.append(summary);
      const grid=document.createElement('div');grid.className='avatar-cards';
      const fill = () => {
        if(grid.childElementCount) return;
        for(const asset of assets) {
      const article = document.createElement('article');
      const label = document.createElement('label');
      label.className = 'avatar-pick';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = asset.id;
      checkbox.checked = selected.has(asset.id);
      checkbox.disabled = busy;
      checkbox.addEventListener('change', () => {
        if (checkbox.checked) selected.add(asset.id);
        else selected.delete(asset.id);
        updateSelection();
      });
      const title = document.createElement('strong');
      title.textContent = asset.alt;
      label.append(checkbox, title);
      article.append(label);
      // La vue « images modèles » affiche le vrai portrait approuvé,
      // jamais un candidat de régénération non encore accepté.
      const showApproved = el('avatar-filter').value === 'masters-approved';
      const imageSource = showApproved ? asset.master_preview : (asset.preview || asset.master_preview);
      if (imageSource) {
        const img = document.createElement('img');
        img.alt = (showApproved ? 'Portrait maître approuvé : ' : 'Aperçu : ') + asset.alt;
        img.loading = 'lazy';
        img.src = imageSource + '?v=' + Date.now();
        article.append(img);
      } else {
        const placeholder = document.createElement('div');
        placeholder.className = 'avatar-placeholder';
        placeholder.textContent = 'À générer';
        article.append(placeholder);
      }
      const meta = document.createElement('small');
      meta.textContent = libre ? `${asset.id} · ${asset.presentation==='fille'?'fille':'garçon'} · ${asset.origine} · ${asset.candidate?'candidat prêt':'à générer'} · ${asset.statut==='pret'?'publié':'non publié'}` : showApproved
        ? `${asset.id} · modèle approuvé, référence d’identité utilisée pour ses sept poses`
        : `${asset.id} · ${asset.candidate ? 'candidat à vérifier' : 'aucun candidat'} · ${asset.phase === 'variante' ? (asset.master_ready ? 'maître original disponible' : 'maître original requis') : asset.phase === 'pose' ? (asset.master_ready ? 'référence de pose disponible' : 'neutre préalable requis') : (asset.master_ready ? 'maître approuvé' : 'maître à approuver')} · ${asset.statut === 'pret' ? 'publié' : 'non publié'}`;
      article.append(meta);
      grid.append(article);
        }
      };
      if(section.open)fill();
      section.addEventListener('toggle',()=>{
        if (!section.isConnected) return;
        if(section.open){openRoles.add(role);fill();}
        else {openRoles.delete(role);grid.replaceChildren();}
        jump.setAttribute('aria-expanded',String(section.open));
      });
      section.append(grid);host.append(section);
    }
    if(!grouped.size){const p=document.createElement('p');p.textContent='Aucune image pour les filtres choisis.';host.append(p);}
    updateSelection();
  }
  async function reload() {
    inventory = await request('charger', {root: root()});
    const allIds = new Set(inventory.assets.map(asset => asset.id));
    selected = new Set([...selected].filter(id => allIds.has(id)));
    const current = el('avatar-target').value;
    el('avatar-target').replaceChildren(...inventory.targets.map(t =>
      new Option((t.id === 'style' ? 'Style global' : t.id) + (t.present ? ' ✓ référence prête' : ' · absente'), t.id)
    ));
    if (inventory.targets.some(t => t.id === current)) el('avatar-target').value = current;
    if (!el('avatar-style').value) el('avatar-style').value = inventory.style;
    el('avatar-workspace').hidden = false;
    // À la première ouverture, placer le travail réel avant les 3 040 emplacements vides.
    if (!initialViewChosen) {
      if (isFree()) el('avatar-filter').value='all';
      else el('avatar-filter').value = inventory.assets.some(a => a.phase === 'maitre' && a.candidate && !a.master_ready)
        ? 'masters-review' : inventory.counts.maitres_approuves ? 'masters-approved' : 'role';
      initialViewChosen = true;
    }
    if (!openRoles.size) {
      const first = inventory.assets.find(visible);
      if (first) openRoles.add(first.role_id);
    }
    render();
    return inventory;
  }
  async function saveReference() {
    const file = el('avatar-reference-file').files[0];
    if (!file || file.size > 8 * 1024 * 1024) throw Error('Choisis une image maître de 8 Mo maximum.');
    const dataUrl = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(Error('Lecture de la référence impossible.'));
      reader.readAsDataURL(file);
    });
    const target = el('avatar-target').value;
    await request('reference', {root: root(), target, image: dataUrl.split(',')[1]});
    await reload();
    notice('Référence visuelle enregistrée : ' + target + '.');
  }
  async function monitor() {
    if (monitoring) return;
    monitoring = true;
    setBusy(true);
    try {
      while (true) {
        const status = await getStatus();
        const progress = el('avatar-progress');
        progress.textContent = status.message || 'Suivi de génération en cours…';
        if (!status.active) {
          if (status.mode === 'personnages') {
            const failures = status.avatars_errors || [];
            const hasFailure = failures.length > 0 || (status.avatars_failed || 0) > 0;
            progress.classList.toggle('avatar-error', hasFailure);
            // Le diagnostic reste lisible à côté du bouton Générer, même si la
            // galerie doit être rechargée ou si le filtre cache le résultat.
            notice(hasFailure ? (status.message || failures.join(' | ')) :
              `Lot terminé : ${status.avatars_done || 0} PNG candidat(s). Vérifie avant publication.`, hasFailure);
            try { await reload(); }
            catch (reloadError) { notice((status.message || 'Lot terminé.') + ' Recharge manuelle nécessaire : ' + reloadError.message, true); }
          }
          break;
        }
        await new Promise(resolve => setTimeout(resolve, 1300));
      }
    } finally {
      monitoring = false;
      setBusy(false);
      render();
    }
  }
  async function generate() {
    if (editorDirty()) throw Error('Tu as un prompt modifié non enregistré. Clique d’abord sur « Enregistrer les modifications ».');
    if (!selected.size) throw Error('Sélectionne au moins un personnage.');
    const token = el('avatar-token').value.trim();
    if (!token) throw Error('Entre ton jeton API Replicate.');
    const overwrite = el('avatar-overwrite').checked;
    const assets = inventory.assets.filter(a => selected.has(a.id));
    const count = assets.filter(a => overwrite || !a.candidate).length;
    if (!count) throw Error('Tous les candidats existent. Coche « Régénérer » pour les remplacer.');
    if (count > 1000) throw Error('Limite de sécurité : 1000 générations par lot. Utilise « Sélectionner jusqu’à 1000 poses prêtes », puis recommence.');
    updateEstimate();
    const quote=estimate();
    if (quote.blocked) throw Error(`${quote.blocked} image(s) bloquée(s). Vérifie la sélection.`);
    const background=el('avatar-background').value;
    const coutRecap = background === 'bria'
      ? `Génération Replicate : ${quote.generation.toFixed(2)} $ US.\nDétourage Bria payant : ${quote.detourage.toFixed(2)} $ US.\nTotal estimé : ${quote.sum.toFixed(2)} $ US.`
      : `Génération Replicate uniquement : ${quote.generation.toFixed(2)} $ US.\nDétourage Rembg local : gratuit (0 $ US, non facturé).`;
    if (!confirm(`Lancer ${count} génération(s) payante(s) sur Replicate ?\n${coutRecap}\n${isFree()?'304 emplacements libres, sans maître et sans référence.':`${quote.master} maître(s), ${quote.variant} neutre(s) dérivé(s), ${quote.poses} pose(s).`} Moteur : ${quote.engine}.\nSans reprises ni taxes.${background === 'local' ? ' Avant le lot, Atelier Images vérifiera la disponibilité de Rembg local.' : ''}`)) return;
    const payload = {root: root(), ids: [...selected], style: el('avatar-style').value,
      engine: el('avatar-engine').value, background, token, overwrite};
    await request('generer', payload);
    el('avatar-token').value = '';
    notice('Génération démarrée.');
    await monitor();
  }
  async function publish() {
    const assets = inventory.assets.filter(a => selected.has(a.id) && a.candidate);
    if (!assets.length) throw Error('Sélectionne les candidats PNG à publier.');
    if (!confirm(`Publier ${assets.length} PNG sélectionnés dans le dossier Ékole Québec ? Un backup du catalogue sera conservé. Vérifie que les portraits sont corrects.`)) return;
    const result = await request('publier', {root: root(), ids: assets.map(a => a.id)});
    // Approbation finale = publication : ne jamais conserver des cases cochées après.
    selected.clear();
    el('avatar-filter').value = isFree() ? 'unpublished' : 'all';
    await reload();
    const restant = inventory.assets.filter(a => a.statut !== 'pret').length;
    notice(`${result.published} PNG publiés dans Ékole Québec. ${restant} image(s) non publiée(s) restante(s). Sauvegarde du catalogue : ${result.backup}`);
  }
  const on = (id, handler) => el(id).addEventListener('click', () => attempt(handler));
  on('avatar-load', async () => {
    selected.clear();
    await reload();
    notice(inventory.style_installed ? 'Catalogue chargé. Le style Ékole du fermier a été installé automatiquement : aucune image à importer.' : 'Catalogue de personnages chargé. La référence de style existante est conservée.');
  });
  on('avatar-preview-prompt', async () => {
    const chosen = inventory.assets.find(a => selected.has(a.id));
    if (!chosen) throw Error('Sélectionne au moins un personnage pour voir son prompt.');
    const result = await request('prompt', {root: root(), id: chosen.id, style: el('avatar-style').value});
    el('avatar-prompt-preview').value = result.prompt;
    const refs = result.references.length ? result.references.join(', ') : 'aucune';
    el('avatar-prompt-meta').textContent = `${chosen.id} · Version ${result.version} · Références : ${refs}`;
    notice(result.master_required ? 'ATTENTION : un portrait maître approuvé est nécessaire avant cette pose.' :
      'Prompt préparé, aucun appel payant effectué.', Boolean(result.master_required));
  });
  on('avatar-edit-load', async () => {
    if (selected.size !== 1) throw Error('Sélectionne une seule image pour ouvrir son éditeur de prompt.');
    const chosen = inventory.assets.find(a => selected.has(a.id));
    await openPromptEditor(chosen.id);
    notice('Éditeur ouvert : la description du rôle peut être modifiée et enregistrée sans programmation.');
  });
  el('avatar-edit-scope').addEventListener('change', () => {
    const previous = editorScope;
    if (editorDirty() && !confirm('Abandonner les changements non enregistrés ?')) {
      el('avatar-edit-scope').value = previous;
      return;
    }
    showEditorScope();
  });
  on('avatar-edit-save', async () => {
    if (!editorData) throw Error('Ouvre d’abord le prompt d’un personnage.');
    if (!editorDirty()) { notice('Aucun changement à enregistrer.'); return; }
    const text = el('avatar-edit-text').value;
    if (!text.trim()) throw Error('Le texte du prompt ne peut pas être vide.');
    await request('prompt-enregistrer', {root:root(), id:editorData.id, scope:editorScope, text});
    await refreshEditor();
    notice(editorScope === 'role' ? 'Description du rôle enregistrée pour les deux genres, cinq origines et toutes les poses.' :
      'Prompt de cette image enregistré. Il sera utilisé à la prochaine génération Replicate.');
  });
  on('avatar-edit-reset', async () => {
    if (!editorData) throw Error('Ouvre d’abord le prompt d’un personnage.');
    const description = editorScope === 'role' ? 'la description du rôle commun' : 'le prompt particulier à cette image';
    if (!confirm(`Restaurer ${description} à sa version automatique ? Les images existantes ne seront pas modifiées.`)) return;
    await request('prompt-enregistrer', {root:root(), id:editorData.id, scope:editorScope, reset:true});
    await refreshEditor();
    notice('Prompt restauré. Aucun fichier image modifié.');
  });
  on('avatar-reference-save', saveReference);
  on('avatar-approve-master', async () => {
    if(isFree()) throw Error('Aucune approbation de maître n’est nécessaire en mode libre.');
    if (!inventory) throw Error('Charge d’abord le catalogue.');
    const rows = inventory.assets.filter(a => selected.has(a.id));
    if (!rows.length || rows.some(a => a.phase !== 'maitre' || !a.candidate))
      throw Error('Sélectionne uniquement les maîtres officiels (origine actuelle) avec candidat PNG, pas les variantes dérivées.');
    if (!confirm(`Tu as personnellement vérifié ces ${rows.length} portrait(s) ?\n\nLes approuver comme références maîtres des sept poses associées ?\nAucun appel payant à Replicate.`)) return;
    // Réutiliser la route d'approbation existante et son verrou pour chaque image :
    // aucune nouvelle route serveur, aucune approbation silencieuse.
    setBusy(true);
    let approved = 0;
    let failure = null;
    try {
      for (const row of rows) {
        el('avatar-progress').textContent = `Approbation ${approved + 1} / ${rows.length} : ${row.alt}`;
        try { await request('maitre', {root: root(), id: row.id}); approved++; }
        catch (error) { failure = `${row.alt} : ${error.message}`; break; }
      }
      await reload();
      if (approved) {
        const approvedCharacters = new Set(rows.slice(0, approved).map(a => a.id.slice('role-'.length)));
        el('avatar-filter').value = 'compagnon';
        selected = new Set(inventory.assets.filter(a => a.phase === 'pose' &&
          approvedCharacters.has(a.personnage) && visible(a)).map(a => a.id));
      }
      render();
      notice(failure
        ? `${approved} maître(s) approuvé(s). Arrêt sur ${failure}. Réexamine la sélection avant de recommencer.`
        : `${approved} maître(s) approuvé(s). ${selected.size} pose(s) prête(s) sélectionnée(s) : vérifie le budget avant de générer.`, Boolean(failure));
    } finally {
      el('avatar-progress').textContent = '';
      setBusy(false);
    }
  });
  on('avatar-generate', generate);
  on('avatar-recut', async () => {
    const ids=inventory.assets.filter(a=>selected.has(a.id)).map(a=>a.id);
    if(!ids.length)throw Error('Sélectionne les portraits dont tu veux refaire le détourage.');
    const background=el('avatar-background').value;
    const token=el('avatar-token').value.trim();
    if(background==='bria'&&!token)throw Error('Jeton API Replicate requis pour Bria payant.');
    const cost=background==='bria'?(ids.length*0.018).toFixed(2):'0,00';
    if(!confirm(`Redétourer ${ids.length} image(s) brutes sauvegardées ?\nNouvelle génération : 0 $. Détourage : ${cost} $ US.\nCela remplacera les candidats locaux, mais pas les images publiées.`))return;
    await request('redetourer',{root:root(),ids,background,token});
    el('avatar-token').value='';
    notice('Redétourage lancé à partir des images déjà sauvegardées, sans coût de génération.');
    await monitor();
  });

  on('avatar-publish', publish);
  el('avatar-mode').addEventListener('change',()=>attempt(async()=>{ selected.clear(); openRoles.clear(); initialViewChosen=false; el('avatar-filter').value='all'; await reload(); notice(isFree() ? 'Mode libre actif : 304 images indépendantes, aucun maître requis.' : 'Mode avancé actif : anciens portraits maîtres et poses conservés.'); }));
  on('avatar-reroll',async()=>{
    if(!isFree())throw Error('Uniquement en mode libre.');
    if(!confirm('Redistribuer aléatoirement les genres et apparences des images non générées ? Les images candidates et publiées resteront inchangées.'))return;
    const result=await request('redistribuer',{root:root()});
    selected.clear(); await reload();
    notice(`${result.changed} variante(s) redistribuée(s). ${result.locked} image(s) existante(s) préservée(s).`);
  });
  on('avatar-stop', async () => {
    const status = await getStatus();
    if (status.active && status.mode === 'personnages') {
      // La route d'arrêt est commune à tous les lots et protégée par le même jeton local.
      const response = await fetch('/api/arreter', {method:'POST',
        headers:{'Content-Type':'application/json','X-Atelier-Session': document.querySelector('meta[name="atelier-session"]').content},
        body:'{}'});
      if (!response.ok) throw Error('Impossible de demander l’arrêt.');
      notice('Arrêt demandé après le personnage en cours.');
    }
  });
  on('avatar-select-all', async () => { chosenInView().forEach(id => selected.add(id)); render(); });
  on('avatar-select-masters', async () => {
    selected=new Set(inventory.assets.filter(a=>a.phase==='maitre' && visible(a)).map(a=>a.id));render();
  });
  on('avatar-select-variants', async () => {
    selected=new Set(inventory.assets.filter(a=>a.phase==='variante' && visible(a)).map(a=>a.id));
    render();
    notice(`${selected.size} portrait(s) neutre(s) dérivé(s) sélectionné(s). FLUX.2 Klein 4B en mode économique.`);
  });
  on('avatar-select-poses', async () => {
    const ready=inventory.assets.filter(a=>a.phase==='pose' && a.master_ready && visible(a) && !a.candidate && a.statut!=='pret');
    selected=new Set(ready.slice(0,1000).map(a=>a.id));
    render();
    notice(selected.size ? `${selected.size} pose(s) prête(s) sélectionnée(s) sur ${ready.length} restant à générer. Lots plafonnés à 1000; la bonne référence est transmise automatiquement.` :
      'Aucune pose à générer avec ces filtres. Vérifie les maîtres et les portraits dérivés.', !selected.size);
  });
  on('avatar-select-candidates', async () => {
    selected = new Set(inventory.assets.filter(a => a.candidate && visible(a)).map(a => a.id)); render();
  });
  on('avatar-clear', async () => { selected.clear(); render(); });
  function filterChanged(){
    if(inventory){const permitted=new Set(inventory.assets.filter(visible).map(a=>a.id));
      selected=new Set([...selected].filter(id=>permitted.has(id)));}
    render();
  }
  el('avatar-filter').addEventListener('change', filterChanged);
  el('avatar-presentation').addEventListener('change', filterChanged);
  el('avatar-origine').addEventListener('change', filterChanged);
  el('avatar-role-search').addEventListener('input', filterChanged);
  on('avatar-show-models', async () => {
    el('avatar-filter').value = 'masters-approved';
    filterChanged();
    if (inventory) {
      const roles = new Set(inventory.assets.filter(visible).map(a => a.role_id));
      for (const role of roles) openRoles.add(role);
      render();
      notice(roles.size ? 'Images modèles approuvées : seulement les portraits maîtres réellement disponibles.' :
        'Aucun portrait maître approuvé avec les filtres choisis. Change les filtres ou approuve un portrait.');
    }
  });
  on('avatar-expand-all',async()=>{inventory?.assets.filter(visible).forEach(a=>openRoles.add(a.role_id));render();});
  on('avatar-collapse-all',async()=>{openRoles.clear();render();});
  // Navigation rapide, sans dupliquer les opérations métier.
  for (const [button, filter] of Object.entries({
    'v6-quick-review':'masters-review', 'v6-quick-models':'masters-approved',
    'v6-quick-variants':'variants', 'v6-quick-poses':'compagnon', 'v6-quick-all':'all'
  })) {
    on(button, async () => {
      el('avatar-filter').value = filter;
      filterChanged();
      const first = inventory?.assets.find(visible);
      if (first && !openRoles.has(first.role_id)) {openRoles.add(first.role_id);render();}
      el('v6-gallery-area').scrollIntoView({behavior:'smooth',block:'start'});
    });
  }
  el('avatar-engine').addEventListener('change', updateEstimate);
  el('avatar-background').addEventListener('change', updateEstimate);
  el('avatar-overwrite').addEventListener('change', updateEstimate);
})();

// Séparer les deux domaines réels de l'atelier, sans réinitialiser leurs états.
(() => {
  'use strict';
  const titles = {
    characters: ['Personnages','Prépare, approuve et publie tes compagnons, au même endroit.'],
    pedagogical: ['Images pédagogiques','Prépare tes scènes pédagogiques et compare les collections.']
  };
  function activate(area) {
    if (!(area in titles)) return;
    document.getElementById('v6-characters-area').hidden = area !== 'characters';
    document.getElementById('v6-pedagogical-area').hidden = area !== 'pedagogical';
    document.getElementById('v6-page-title').textContent = titles[area][0];
    document.getElementById('v6-page-subtitle').textContent = titles[area][1];
    document.querySelectorAll('.v6-nav-item').forEach(button => {
      const active = button.dataset.area === area;
      button.classList.toggle('is-active', active);
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    window.scrollTo({top:0,behavior:'auto'});
  }
  document.querySelectorAll('.v6-nav-item').forEach(button =>
    button.addEventListener('click', () => activate(button.dataset.area)));
})();
