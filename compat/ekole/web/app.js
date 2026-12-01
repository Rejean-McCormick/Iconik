'use strict';

const $ = id => document.getElementById(id);
const session = document.querySelector('meta[name="atelier-session"]').content;
let profiles = {};
let engines = {};
let catalogue = null;
let polling = false;
let review = null;
let reviewBusy = false;
let reviewPage = 0;
let reviewPageSize = 100; // 100 scènes par page par défaut; réglable dans la galerie
let focusedVariantKey = null;
let lastDeleteTokens = [];
let reviewActionMessage = '';

let pqData = null;
let pqPage = 0;
let pqBusy = false;
const pqPicks = new Set(); // Sélection de génération uniquement
const pqApprovalPicks = new Map(); // key -> grade (G1/G2/G3), sélection de publication indépendante
let pqMode = 'review'; // Afficher la révision en premier : génération et publication sont distinctes

const pqGradeIds = ['g1', 'g2', 'g3', 'g4', 'g5', 'g6'];
let pqVideoObserver = null;
function syncPastoralLayout() {
  const inPedagogy = document.querySelector('.v6-nav-item[data-area="pedagogical"]')?.classList.contains('is-active');
  const pastoral = inPedagogy && $('profile').value === 'ecole-pastorale';
  document.body.classList.toggle('atelier-pastorale', Boolean(pastoral));
  const eyebrow = document.querySelector('.v6-topbar .v6-eyebrow');
  if (eyebrow) eyebrow.textContent = pastoral ? 'ÉCOLE PASTORALE · ATELIER LOCAL' : 'ÉKOLE QUÉBEC · OUTIL LOCAL';
  if (pastoral) {
    $('v6-page-title').textContent = 'École Pastorale';
    $('v6-page-subtitle').textContent = 'Un seul espace pour sélectionner, générer et comparer les illustrations.';
  } else if (inPedagogy) {
    $('v6-page-title').textContent = 'Images pédagogiques';
    $('v6-page-subtitle').textContent = 'Prépare tes scènes pédagogiques et compare les collections.';
  }
  const catalogueTitle = $('catalogue-title');
  if (catalogueTitle) catalogueTitle.textContent = pastoral ? 'Source du catalogue' : '1. Choisir un catalogue';
}
function pqSelectedGrades() { return pqGradeIds.filter(g => $('pq-' + g).checked); }

let lastStats = null;
const selectedModels = new Map();
let modelFilterControls = [];
const colorFields = ['palette-color-1', 'palette-color-2', 'palette-color-3'];
const formatCount = new Intl.NumberFormat('fr-CA');
const statsColumns = [['total', 'Total'], ['done', 'Générées'], ['pending', 'Restantes']];
let themeStatsRows = new Map();
let themeStatsLayout = '';

async function api(route, body) {
  const options = body === undefined ? {} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Atelier-Session': session},
    body: JSON.stringify(body)
  };
  const response = await fetch('/api/' + route, options);
  const payload = await response.json();
  if (!response.ok) throw Error(payload.error);
  return payload;
}

function selection() {
  return {profile: $('profile').value, root: $('root').value,
    theme: $('theme').value, branch: $('branch').value, palette: selectedPalette()};
}

function generationSelection() {
  const refresh = !$('comparison').checked && $('refresh-images').checked;
  if (!$('all-themes').checked) return {...selection(), refresh, engine: $('engine').value};
  return {profile: $('profile').value, root: $('root').value, allThemes: true, refresh, engine: $('engine').value};
}

function options(select, entries) {
  select.replaceChildren(...entries.map(([value, label]) => new Option(label, value)));
}

function report(error) {
  $('error').hidden = !error;
  $('error').textContent = error ? error.message : '';
}

function action(id, fn, event = 'click') {
  $(id).addEventListener(event, async e => {
    e.preventDefault();
    report();
    try { await fn(); } catch (error) { report(error); }
  });
}

function clearBranch() {
  $('review').hidden = true;
  review = null;
  $('links').hidden = true;
  $('progress').textContent = '';
}

function selectedPalette() {
  const choice = $('palette-choice').value;
  if (choice === 'theme') return catalogue.themes[$('theme').value].colors;
  if (choice.startsWith('preset:')) return catalogue.palettes[choice.slice(7)];

  const colors = colorFields.map(id => $(id).value.trim().toUpperCase()).filter(Boolean);
  if (!colors.length || colors.some(color => !/^#[0-9A-F]{6}$/.test(color))) {
    throw Error('Entre de 1 à 3 couleurs au format #RRGGBB.');
  }
  if (new Set(colors).size !== colors.length) throw Error('Choisis des couleurs différentes.');
  return colors;
}

function previewPalette() {
  $('palette-custom').hidden = $('palette-choice').value !== 'custom';
  const data = catalogue.themes[$('theme').value];
  let colors;
  try { colors = selectedPalette(); } catch (error) {
    $('palette-preview').textContent = error.message;
    $('prompt').value = data.prompt;
    return;
  }
  const codes = colors.join(', ');
  const swatches = colors.map(color => {
    const swatch = document.createElement('span');
    swatch.setAttribute('aria-hidden', 'true');
    Object.assign(swatch.style, {
      display: 'inline-block', width: '1em', height: '1em',
      marginRight: '0.3em', border: '1px solid currentColor', backgroundColor: color
    });
    return swatch;
  });
  $('palette-preview').replaceChildren(...swatches, ' ' + codes);
  $('prompt').value = catalogue.textOnly
    ? data.prompt + ' Palette : ' + codes + '.'
    : data.prompt.replace('Palette dominante : ' + data.colors.join(', ') + '.', 'Palette dominante : ' + codes + '.');
}

function showTheme() {
  const data = catalogue.themes[$('theme').value];
  options($('branch'), [['', 'Toutes les branches'], ...Object.entries(data.branches)
    .map(([branch, count]) => [branch, branch + ' · ' + count + ' images'])]);
  previewPalette();
  $('prompt-label').textContent = catalogue.textOnly ? 'Direction artistique du thème' : 'Prompt à copier dans ChatGPT';
  showEngine();
  $('reference-status').textContent = data.ready ? 'Référence prête.' : 'Ajoute l’image créée dans ChatGPT.';
  clearBranch();
}

function showLinks(data) {
  $('plan-link').href = data.plan;
  $('gallery-link').href = data.gallery;
  $('comparison-links').replaceChildren(...Object.entries(data.comparisons || {})
    .filter(([engine]) => visibleModel(engines[engine]))
    .map(([engine, path]) => {
    const link = document.createElement('a');
    link.id = 'compare-' + engine;
    link.textContent = 'Collection ' + engines[engine].name;
    link.href = path;
    link.target = '_blank';
    link.rel = 'noopener';
    return link;
  }));
  $('links').hidden = false;
}

function showCatalogueStats(stats) {
  for (const [key] of statsColumns) {
    $('stats-' + key).textContent = formatCount.format(stats[key]);
  }
  updateProgress($('stats-progress'), stats);
  showThemeStats(stats.themes);
  lastStats = stats;
  showEngineStatus();
  $('catalogue-stats').hidden = false;
}

function createProgress(label) {
  const bar = document.createElement('progress');
  bar.setAttribute('aria-label', label);
  return bar;
}

function updateProgress(bar, counts) {
  bar.max = counts.total || 1;
  bar.value = counts.done;
  const percent = counts.total ? Math.floor(100 * counts.done / counts.total) : 0;
  bar.dataset.complete = String(counts.total > 0 && counts.done === counts.total);
  return formatCount.format(percent) + '\u00a0%';
}

function showThemeStats(themes) {
  const layout = JSON.stringify(Object.entries(themes).map(([id, theme]) =>
    [id, theme.name, Object.keys(theme.branches)]));
  if (layout !== themeStatsLayout) {
    themeStatsRows = new Map();
    const sections = Object.entries(themes).map(([id, theme]) => {
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      const name = document.createElement('strong');
      const counts = document.createElement('span');
      const percent = document.createElement('span');
      percent.className = 'theme-percent';
      const bar = createProgress('Progression · ' + theme.name);
      name.textContent = theme.name;
      summary.append(name, percent, bar, counts);
      const table = document.createElement('table');
      table.setAttribute('aria-label', 'Branches · ' + theme.name);
      const heading = table.createTHead().insertRow();
      for (const label of ['Branche', ...statsColumns.map(([, title]) => title), 'Progression']) {
        const cell = document.createElement('th');
        cell.scope = 'col';
        cell.textContent = label;
        heading.append(cell);
      }
      const body = table.createTBody();
      const rows = new Map();
      for (const branch of Object.keys(theme.branches)) {
        const row = body.insertRow();
        const name = document.createElement('th');
        name.scope = 'row';
        name.textContent = branch;
        row.append(name);
        const cells = statsColumns.map(() => row.insertCell());
        const progressCell = row.insertCell();
        progressCell.className = 'branch-progress';
        const branchBar = createProgress('Progression · ' + theme.name + ' · ' + branch);
        const branchPercent = document.createElement('span');
        progressCell.append(branchBar, branchPercent);
        rows.set(branch, {cells, bar: branchBar, percent: branchPercent});
      }
      themeStatsRows.set(id, {counts, rows, bar, percent});
      details.append(summary, table);
      return details;
    });
    $('theme-stats').replaceChildren(...sections);
    themeStatsLayout = layout;
  }
  for (const [id, theme] of Object.entries(themes)) {
    const {counts, rows, bar, percent} = themeStatsRows.get(id);
    percent.textContent = updateProgress(bar, theme);
    counts.textContent = statsColumns.map(([key, label]) =>
      label + ' ' + formatCount.format(theme[key])).join(' · ');
    for (const [branch, values] of Object.entries(theme.branches)) {
      const row = rows.get(branch);
      statsColumns.forEach(([key], index) => {
        row.cells[index].textContent = formatCount.format(values[key]);
      });
      row.percent.textContent = updateProgress(row.bar, values);
    }
  }
}

function setBusy(busy) {
  for (const id of ['profile','root','load','theme','branch','palette-choice', ...colorFields, 'upload','engine','workflow','all-themes','comparison','refresh-images','generate','plan','view-images','approve-images','publish-images','reject-images','delete-images','select-images','undo-delete']) $(id).disabled = busy;
  for (const control of modelFilterControls) control.disabled = busy;
  for (const id of ['pq-generate','pq-token','pq-select-page','pq-clear-selection']) if ($(id)) $(id).disabled = busy || pqBusy;
  if (!busy) {
    $('comparison').disabled = $('all-themes').checked;
    $('refresh-images').disabled = $('comparison').checked;
    updateImageSelection();
    $('undo-delete').disabled = !lastDeleteTokens.length;
    if (pqData) pqRender();
  }
}

async function monitor() {
  if (polling) return;
  polling = true;
  setBusy(true);
  $('stop').hidden = false;
  try {
    while (true) {
      const status = await api('etat');
      if (status.stats) showCatalogueStats(status.stats);
      $('progress').textContent = status.stopping
        ? 'Arrêt demandé. L’image en cours peut se terminer.'
        : status.message;
      if (status.stopping) $('stop').disabled = true;
      if (!status.active) {
        if (status.plan && status.gallery) showLinks(status);
        break;
      }
      await new Promise(resolve => setTimeout(resolve, 1200));
    }
  } finally {
    polling = false;
    $('stop').hidden = true;
    $('stop').disabled = false;
    setBusy(false);
  }
}

$('profile').addEventListener('change', () => {
  const adapter = profiles[$('profile').value].adapter;
  const pastorale = adapter === 'kristals-pastorale';
  $('root-label').hidden = adapter !== 'kristals-quebec' && !pastorale;
  $('root-title').textContent = pastorale ? 'Chemin du pack local École Pastorale' : 'Chemin de la copie locale Québec';
  $('root').placeholder = pastorale ? 'C:\\mycode\\Ekole\\ecole-pastorale' : 'C:\\mycode\\Ekole\\ekole-quebec';
  $('root-hint').textContent = pastorale ? 'Contient pack.json et cours/. Vide : ../ecole-pastorale.' : 'Contient pack.json et data/univers.json. Vide : ../ekole-quebec.';
  $('root').value = '';
  $('reference').hidden = $('lot').hidden = true;
  $('catalogue-stats').hidden = true;
  clearBranch();
  $('pastorale-qualites').hidden = true;
  pqData = null; pqPicks.clear();
  $('pq-token').value = ''; // Jamais conserver le jeton lors d'un changement de projet.
  syncPastoralLayout();
  // Le profil change avant ou après le chargement du catalogue : mettre à jour le champ visible.
  if (engines[$('engine').value]) showEngine();
});
$('root').addEventListener('input', () => {
  $('reference').hidden = $('lot').hidden = true;
  $('catalogue-stats').hidden = true;
  clearBranch();
  $('pastorale-qualites').hidden = true;
  pqData = null; pqPicks.clear();
});
$('theme').addEventListener('change', showTheme);
$('palette-choice').addEventListener('change', () => {
  if ($('palette-choice').value === 'custom' && colorFields.every(id => !$(id).value.trim())) {
    $(colorFields[0]).value = catalogue.themes[$('theme').value].colors[0];
  }
  previewPalette();
  clearBranch();
});
for (const id of colorFields) {
  $(id).addEventListener('input', () => {
    previewPalette();
    clearBranch();
  });
}
$('branch').addEventListener('change', clearBranch);

action('load', async () => {
  setBusy(true);
  try {
    catalogue = await api('charger', {profile: $('profile').value, root: $('root').value});
    options($('palette-choice'), [
      ['theme', 'Palette du thème'],
      ...Object.entries(catalogue.palettes).map(([name, colors]) => ['preset:' + name, name + ' · ' + colors.length]),
      ['custom', 'Palette personnalisée']
    ]);
    colorFields.forEach(id => { $(id).value = ''; });
    options($('theme'), Object.entries(catalogue.themes).map(([id, item]) => [id, item.name]));
    showCatalogueStats(catalogue.stats);
    showTheme();
    $('reference').hidden = $('lot').hidden = false;
    syncPastoralLayout();
    if ($('profile').value === 'ecole-pastorale') await pqLoad();
    else $('pastorale-qualites').hidden = true;
  } finally { setBusy(false); }
});

action('copy', async () => {
  await navigator.clipboard.writeText($('prompt').value);
  $('reference-status').textContent = 'Prompt copié.';
});

action('upload', async () => {
  const file = $('upload').files[0];
  if (!file) return;
  if (file.size > 10 * 1024 * 1024) throw Error('Image trop volumineuse. Maximum 10 Mo.');
  const selected = selection();
  const image = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(Error('Lecture de l’image impossible.'));
    reader.readAsDataURL(file);
  });
  await api('reference', {...selected, image});
  catalogue.themes[selected.theme].ready = true;
  if ($('theme').value === selected.theme) $('reference-status').textContent = 'Référence enregistrée.';
}, 'change');

action('plan', async () => {
  const data = await api('plan', generationSelection());
  showLinks(data);
  $('progress').textContent = data.pending + ' images manquantes'
    + (data.refreshable ? ' · ' + data.refreshable + ' images à refaire.' : '.');
});

action('stop', async () => {
  $('stop').disabled = true;
  try {
    const status = await api('arreter', {});
    if (status.stopping) $('progress').textContent = 'Arrêt demandé. L’image en cours peut se terminer.';
  } catch (error) {
    $('stop').disabled = false;
    throw error;
  }
});

function updateImageSelection() {
  const boxes = [...document.querySelectorAll('#image-grid input[type="checkbox"]')];
  const count = boxes.filter(box => box.checked).length;
  $('select-images').disabled = polling || reviewBusy || !boxes.length;
  $('select-images').textContent = count && count === boxes.length
    ? 'Désélectionner tout' : 'Tout sélectionner dans cette vue';
  $('delete-images').disabled = polling || reviewBusy || !count;
  $('delete-images').textContent = count
    ? 'Corbeille : ' + count + (count === 1 ? ' image' : ' images')
    : 'Mettre la sélection à la corbeille';
}

const statusLabels = {
  nouvelle: '● À VALIDER',
  validee: '✓ VALIDÉE · pas encore intégrée',
  integree: '✓ INTÉGRÉE DANS ÉKOLE',
  'identique-publiee': '✓ IDENTIQUE À LA VERSION PUBLIÉE'
};

// Sélecteur de génération et comparaison : les collections Cloudflare restent
// sur le disque, mais ne sont plus proposées pour les nouveaux lots ni les révisions.
function visibleModel(model) {
  return model && model.mode !== 'cloudflare' && model.provider !== 'cloudflare';
}

// Prix indicatifs provenant du catalogue serveur (/api/moteurs). Pas de prix
// codé en double : un changement du tarif dans fournisseurs.py se reflète ici.
function modelPriceLabel(model) {
  if (typeof model.unit_usd === 'number' && Number.isFinite(model.unit_usd)) {
    const price = model.unit_usd.toLocaleString('fr-CA', {maximumFractionDigits: 5});
    return `≈ ${price} $ US/image (1 MP)`;
  }
  if (['upload', 'preset'].includes(model.mode) || model.provider === 'local') {
    return '0 $ US de frais API · local';
  }
  return 'Tarif non disponible';
}
function modelWithPrice(model) { return `${model.name} · ${modelPriceLabel(model)}`; }

const providerLabels = {local: 'FLUX local / ComfyUI',
  replicate: 'Replicate', bfl: 'Black Forest Labs (direct)'};

function buildCollectionFilters() {
  const groups = new Map();
  for (const [id, model] of Object.entries(engines)) {
    if (!visibleModel(model)) { selectedModels.set(id, false); continue; }
    if (!groups.has(model.provider)) groups.set(model.provider, []);
    groups.get(model.provider).push([id, model]);
    if (!selectedModels.has(id)) selectedModels.set(id, true);
  }
  modelFilterControls = [];
  const holder = $('collection-checkboxes');
  holder.replaceChildren(...Array.from(groups, ([provider, entries]) => {
    const group = document.createElement('div');
    group.className = 'engine-filter-group';
    const heading = document.createElement('label');
    heading.className = 'engine-provider-heading';
    const all = document.createElement('input');
    all.type = 'checkbox';
    all.checked = entries.every(([id]) => selectedModels.get(id));
    const title = document.createElement('strong');
    title.textContent = ' ' + (providerLabels[provider] || provider);
    heading.append(all, title);
    const choices = document.createElement('div');
    choices.className = 'engine-choices';
    const modelBoxes = entries.map(([id, engine]) => {
      const label = document.createElement('label');
      label.className = 'check';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = id;
      checkbox.checked = selectedModels.get(id);
      checkbox.addEventListener('change', () => {
        selectedModels.set(id, checkbox.checked);
        all.checked = modelBoxes.every(box => box.checked);
        all.indeterminate = !all.checked && modelBoxes.some(box => box.checked);
        if (review) renderImages();
      });
      const name = document.createElement('span');
      name.textContent = modelWithPrice(engine);
      label.append(checkbox, name);
      choices.append(label);
      modelFilterControls.push(checkbox);
      return checkbox;
    });
    all.indeterminate = !all.checked && modelBoxes.some(box => box.checked);
    all.addEventListener('change', () => {
      for (const box of modelBoxes) {
        box.checked = all.checked;
        selectedModels.set(box.value, box.checked);
      }
      all.indeterminate = false;
      if (review) renderImages();
    });
    modelFilterControls.push(all);
    group.append(heading, choices);
    return group;
  }));
}

function activeImageRows() {
  const filter = $('image-filter').value;
  return review.images.filter(row => selectedModels.get(row.engine) && (
    !filter || row.status === filter || (filter === 'publiee' && row.published)));
}

function reviewActionButton(title, actionName, row, style = '') {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'fast-review-button ' + style;
  button.textContent = title;
  button.dataset.operation = actionName;
  button.disabled = reviewBusy || polling;
  button.addEventListener('click', event => {
    event.stopPropagation();
    focusedVariantKey = row.key;
    report();
    changeImages(actionName, [row.key]).catch(report);
  });
  return button;
}

function reviewCard(row) {
  const card = document.createElement('article');
  card.dataset.variantKey = row.key;
  card.className = 'fast-review-card' + (focusedVariantKey === row.key ? ' is-focused' : '');
  card.addEventListener('click', () => { focusedVariantKey = row.key; highlightFocusedCard(); });
  const preview = document.createElement('a');
  preview.href = row.url;
  preview.target = '_blank';
  preview.rel = 'noopener';
  const img = new Image();
  img.src = row.url;
  img.alt = row.titre + ' · ' + row.engine_name;
  img.loading = 'lazy';
  img.decoding = 'async';
  preview.append(img);
  const label = document.createElement('label');
  const checkbox = document.createElement('input');
  checkbox.type = 'checkbox';
  checkbox.value = row.key;
  checkbox.addEventListener('change', updateImageSelection);
  label.append(checkbox, document.createTextNode(' ' + row.engine_name));
  const status = document.createElement('small');
  status.className = 'variant-status';
  status.dataset.status = row.status;
  status.textContent = statusLabels[row.status] || row.status;
  const details = document.createElement('details');
  details.className = 'fast-prompt';
  const summary = document.createElement('summary');
  summary.textContent = 'Prompt';
  const prompt = document.createElement('p');
  prompt.style.whiteSpace = 'pre-wrap';
  prompt.textContent = row.prompt;
  details.append(summary, prompt);
  const actions = document.createElement('div');
  actions.className = 'fast-review-actions';
  if (row.status === 'nouvelle') {
    actions.append(reviewActionButton('✓ Valider', 'valider', row, 'fast-approve'));
  }
  if (row.status === 'nouvelle' || row.status === 'validee') {
    if (review.integration && !row.covered_elsewhere) {
      const canPublish = row.status === 'nouvelle' ? 'valider_integrer' : 'integrer';
      actions.append(reviewActionButton('✓ Publier dans Ékole', canPublish, row, 'fast-publish'));
    }
    if (review.integration && row.covered_elsewhere) {
      actions.append(reviewActionButton('↔ Remplacer dans Ékole', 'remplacer', row, 'fast-replace'));
    }
  }
  actions.append(reviewActionButton('🗑 Corbeille', 'supprimer', row, 'fast-delete'));
  if (row.published) {
    const note = document.createElement('small');
    note.className = 'fast-published-note';
    note.textContent = row.same_as_published ? 'Version publiée' : 'Autre variante déjà publiée';
    card.append(note);
  }
  card.append(preview, label, status, actions, details);
  return card;
}

function highlightFocusedCard() {
  for (const card of $('image-grid').querySelectorAll('article[data-variant-key]')) {
    card.classList.toggle('is-focused', card.dataset.variantKey === focusedVariantKey);
  }
}

function updateReviewCounts() {
  if (!review) return;
  const modelRows = review.images.filter(row => selectedModels.get(row.engine));
  const unapprovedCount = modelRows.filter(row => row.status === 'nouvelle').length;
  const approvedCount = modelRows.filter(row => row.status === 'validee').length;
  const integratedCount = modelRows.filter(row => ['integree', 'identique-publiee'].includes(row.status)).length;
  $('review-counts').textContent = `${unapprovedCount.toLocaleString('fr-CA')} à valider · ${approvedCount.toLocaleString('fr-CA')} validées · ${integratedCount.toLocaleString('fr-CA')} intégrées ou identiques`;
  for (const button of document.querySelectorAll('#review-quick-filters button[data-review-filter]')) {
    const active = button.dataset.reviewFilter === $('image-filter').value;
    button.setAttribute('aria-pressed', String(active));
    button.classList.toggle('active', active);
  }
}

function renderImages() {
  if (!review) return;
  const rows = activeImageRows();
  updateReviewCounts();
  $('publish-images').hidden = !review.integration;
  $('reject-images').hidden = !rows.some(row => row.status === 'nouvelle');
  $('delete-images').hidden = !rows.length;
  const groups = new Map();
  for (const row of rows) {
    if (!groups.has(row.scene_key)) groups.set(row.scene_key, []);
    groups.get(row.scene_key).push(row);
  }
  const entries = [...groups.entries()];
  const totalPages = Math.max(1, Math.ceil(entries.length / reviewPageSize));
  reviewPage = Math.min(Math.max(reviewPage, 0), totalPages - 1);
  $('review-page-label').textContent = `Page ${reviewPage + 1} / ${totalPages} · ${rows.length.toLocaleString('fr-CA')} variantes, ${groups.size.toLocaleString('fr-CA')} scènes`;
  $('review-pager').hidden = entries.length <= reviewPageSize;
  $('review-prev').disabled = reviewBusy || reviewPage === 0;
  $('review-next').disabled = reviewBusy || reviewPage >= totalPages - 1;
  const pageGroups = entries.slice(reviewPage * reviewPageSize, (reviewPage + 1) * reviewPageSize);
  $('image-grid').replaceChildren(...pageGroups.map(([scene, variants]) => {
    const section = document.createElement('section');
    section.className = 'scene-group';
    const header = document.createElement('h3');
    header.textContent = variants[0].titre + ' · ' + variants[0].slot;
    const meta = document.createElement('small');
    meta.textContent = scene;
    const rowContainer = document.createElement('div');
    rowContainer.className = 'scene-variants';
    rowContainer.replaceChildren(...variants.map(reviewCard));
    section.append(header, meta, rowContainer);
    return section;
  }));
  if (!rows.find(row => row.key === focusedVariantKey)) {
    focusedVariantKey = pageGroups[0]?.[1][0]?.key || null;
  }
  highlightFocusedCard();
  $('review-status').textContent = reviewActionMessage || `Affichage de ${pageGroups.length} scènes de la sélection en cours · ${rows.length} variantes après filtre. Choisis « Toutes les branches » pour voir la totalité du thème.`;
  updateImageSelection();
  $('undo-delete').disabled = polling || reviewBusy || !lastDeleteTokens.length;
}

function refreshVisibleCard(row) {
  const previous = [...$('image-grid').querySelectorAll('article[data-variant-key]')]
    .find(card => card.dataset.variantKey === row.key);
  if (previous) previous.replaceWith(reviewCard(row));
}

async function refreshImages() {
  const selected = selection();
  const data = await api('revision', selected);
  if (JSON.stringify(selected) !== JSON.stringify(selection())) return;
  review = data;
  reviewPage = 0;
  reviewActionMessage = '';
  renderImages();
  $('review').hidden = false;
}

async function changeImages(actionName, explicitKeys) {
  if (reviewBusy || polling) return;
  const undoing = actionName === 'annuler_suppression';
  const keys = undoing ? [] : (explicitKeys || Array.from(
    document.querySelectorAll('#image-grid input[type="checkbox"]:checked'), input => input.value));
  if (!undoing && !keys.length) throw Error('Sélectionne au moins une image.');
  if (undoing && !lastDeleteTokens.length) return;
  // AUCUN confirm() : l'action explicite lance directement l'opération.
  const visibleKeysBefore = [...$('image-grid').querySelectorAll('article[data-variant-key]')]
    .map(card => card.dataset.variantKey);
  const focusIndexBefore = visibleKeysBefore.indexOf(keys[0]);
  const nextKeyAfter = visibleKeysBefore.slice(focusIndexBefore + 1).find(key => !keys.includes(key))
    || visibleKeysBefore.slice(0, Math.max(0, focusIndexBefore)).find(key => !keys.includes(key));
  reviewBusy = true;
  $('review-status').textContent = undoing ? 'Restauration…' : 'Traitement de ' + keys.length + ' image(s)…';
  $('undo-delete').disabled = true;
  try {
    const selected = selection();
    const data = await api('revision', undoing
      ? {...selected, action: actionName, tokens: lastDeleteTokens}
      : {...selected, action: actionName, keys});
    if (undoing && !data.errors.length) lastDeleteTokens = [];
    if (actionName === 'supprimer' && data.undo?.length) {
      lastDeleteTokens = data.undo.map(item => item.token);
    }
    if (data.errors.length) {
      // Recharger une seule fois après un succès partiel pour éviter un état local incertain.
      await refreshImages();
      throw Error(data.errors.join(' | '));
    }
    if (undoing) {
      // Réintégrer dans la liste uniquement les images restaurées.
      const changed = await api('revision', selected);
      review = changed;
    } else if (actionName === 'supprimer' || actionName === 'ecarter') {
      const removed = new Set(keys);
      review.images = review.images.filter(row => !removed.has(row.key));
    } else {
      const affectedScenes = new Set();
      for (const row of review.images) {
        if (!keys.includes(row.key)) continue;
        if (actionName === 'valider') row.status = 'validee';
        if (['integrer', 'valider_integrer', 'remplacer'].includes(actionName)) {
          row.status = 'integree';
          row.published = true;
          row.same_as_published = true;
          row.covered_elsewhere = false;
          affectedScenes.add(row.scene_key);
        }
      }
      if (affectedScenes.size) {
        for (const scene of affectedScenes) {
          const publishedRow = review.images.find(row => keys.includes(row.key) && row.scene_key === scene);
          for (const other of review.images) {
            if (other.scene_key === scene && other !== publishedRow) {
              other.published = true;
              other.same_as_published = false;
              other.covered_elsewhere = true;
              if (other.status === 'integree') other.status = 'validee';
            }
          }
        }
      }
    }
    reviewActionMessage = `✓ ${data.done} image(s) : ${({'valider':'validées', 'integrer':'intégrées', 'valider_integrer':'validées et intégrées', 'remplacer':'remplacées', 'supprimer':'mises à la corbeille', 'ecarter':'écartées', 'annuler_suppression':'restaurées'})[actionName]}.`;
    const autoNext = $('review-auto-next').checked && explicitKeys?.length === 1 && !undoing;
    if (autoNext && nextKeyAfter) focusedVariantKey = nextKeyAfter;
    if (actionName === 'valider' || actionName === 'integrer' || actionName === 'valider_integrer' || actionName === 'remplacer') {
      if ($('image-filter').value === '' || $('image-filter').value === 'publiee') {
        for (const key of keys) {
          const row = review.images.find(item => item.key === key);
          if (row) refreshVisibleCard(row);
        }
      } else renderImages();
    } else renderImages();
    updateReviewCounts();
    $('review-status').textContent = reviewActionMessage;
    if (autoNext) {
      highlightFocusedCard();
      const following = [...$('image-grid').querySelectorAll('article[data-variant-key]')]
        .find(card => card.dataset.variantKey === focusedVariantKey);
      if (following) following.scrollIntoView({block:'nearest'});
    }
    $('undo-delete').disabled = !lastDeleteTokens.length;
  } finally {
    reviewBusy = false;
    $('review-prev').disabled = reviewPage === 0;
    const groupsCount = new Set(activeImageRows().map(r => r.scene_key)).size;
    $('review-next').disabled = reviewPage >= Math.max(1, Math.ceil(groupsCount / reviewPageSize)) - 1;
    updateImageSelection();
    $('undo-delete').disabled = !lastDeleteTokens.length;
  }
}

action('view-images', refreshImages);
$('image-filter').addEventListener('change', () => { if (review) {reviewPage = 0; renderImages();} });
for (const button of document.querySelectorAll('#review-quick-filters button[data-review-filter]')) {
  button.addEventListener('click', () => {
    $('image-filter').value = button.dataset.reviewFilter;
    reviewPage = 0;
    if (review) renderImages();
  });
}
$('review-page-size').addEventListener('change', () => {
  reviewPageSize = Number($('review-page-size').value);
  reviewPage = 0;
  if (review) renderImages();
});
action('select-unapproved-page', () => {
  const byKey = new Map(review.images.map(row => [row.key, row]));
  for (const card of $('image-grid').querySelectorAll('article[data-variant-key]')) {
    const row = byKey.get(card.dataset.variantKey);
    const check = card.querySelector('input[type=checkbox]');
    if (check) check.checked = Boolean(row && row.status === 'nouvelle');
  }
  updateImageSelection();
});
action('review-prev', () => { reviewPage -= 1; renderImages(); });
action('review-next', () => { reviewPage += 1; renderImages(); });
action('undo-delete', () => changeImages('annuler_suppression'));
action('select-images', () => {
  const boxes = [...document.querySelectorAll('#image-grid input[type="checkbox"]')];
  const allChecked = boxes.every(box => box.checked);
  boxes.forEach(box => { box.checked = !allChecked; });
  updateImageSelection();
});
action('reject-images', () => changeImages('ecarter'));
action('delete-images', () => changeImages('supprimer'));
action('approve-images', () => changeImages('valider'));
action('publish-images', () => changeImages('integrer'));

// Raccourcis actifs uniquement dans la galerie, jamais dans un formulaire.
document.addEventListener('keydown', event => {
  if (!review || $('review').hidden || reviewBusy || polling || event.ctrlKey || event.metaKey || event.altKey) return;
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName) || document.activeElement?.isContentEditable) return;
  const key = event.key.toLowerCase();
  if (key === 'z' && lastDeleteTokens.length) {
    event.preventDefault(); changeImages('annuler_suppression').catch(report); return;
  }
  const cards = [...$('image-grid').querySelectorAll('article[data-variant-key]')];
  let index = cards.findIndex(card => card.dataset.variantKey === focusedVariantKey);
  if (index < 0) index = 0;
  if (key === 'j' || key === 'k') {
    event.preventDefault();
    let next = index + (key === 'j' ? 1 : -1);
    if (next >= cards.length && !$('review-next').disabled) { reviewPage++; renderImages(); next = 0; }
    else if (next < 0 && !$('review-prev').disabled) { reviewPage--; renderImages(); next = $('image-grid').querySelectorAll('article').length - 1; }
    const current = [...$('image-grid').querySelectorAll('article[data-variant-key]')][next];
    if (current) {focusedVariantKey = current.dataset.variantKey; highlightFocusedCard(); current.scrollIntoView({block:'nearest'});}
    return;
  }
  const selected = review.images.find(row => row.key === focusedVariantKey);
  if (!selected || !cards.some(card => card.dataset.variantKey === selected.key)) return;
  if (key === 'a' && selected.status === 'nouvelle') {event.preventDefault(); changeImages('valider',[selected.key]).catch(report);}
  if (key === 'p' && review.integration) {
    if (!selected.covered_elsewhere && ['nouvelle','validee'].includes(selected.status)) {
      event.preventDefault(); changeImages(selected.status === 'nouvelle' ? 'valider_integrer' : 'integrer',[selected.key]).catch(report);
    }
  }
  if (key === 'r' && review.integration && selected.covered_elsewhere && ['nouvelle','validee'].includes(selected.status)) {
    event.preventDefault(); changeImages('remplacer',[selected.key]).catch(report);
  }
  if (key === 'x') {event.preventDefault(); changeImages('supprimer',[selected.key]).catch(report);}
});

function showEngineStatus() {
  const engine = $('engine').value;
  const stats = lastStats?.engines?.[engine];
  $('engine-status').textContent = stats
    ? `Dans cette collection : ${stats.done} / ${stats.total} images générées · ${stats.pending} manquantes.`
    : '';
}

function batchEstimate() {
  const engine = engines[$('engine').value];
  if (!engine) return;
  const n = Number($('limit').value) || (catalogue ? ($('all-themes').checked
    ? catalogue.total : (catalogue.themes[$('theme').value]?.branches[$('branch').value] ||
       Object.values(catalogue.themes[$('theme').value]?.branches || {}).reduce((a,b)=>a+b,0))) : 4000);
  const price = engine.unit_usd;
  const desc = price === undefined
    ? 'Calcul local sur ton ordinateur : pas de frais API estimés (électricité et matériel exclus).'
    : `Estimation à ~1 MP sans image de référence : ${((price || 0)*n).toFixed(2)} $ US pour ${n} image(s). `
      + `4 000 images : ${(4000*price).toFixed(2)} $ US. ${engine.pricing_note} Prix indicatif, hors taxes et références.`;
  $('price-estimate').textContent = desc;
}

function showEngine() {
  const engine = engines[$('engine').value];
  if (!engine) return;
  const local = engine.mode === 'preset' || engine.mode === 'upload';
  const upload = engine.mode === 'upload';
  $('all-themes-field').hidden = false;
  $('engine-description').textContent = engine.description || '';
  $('workflow-field').hidden = !upload;
  $('workflow').required = upload;
  const needsCloudflare = engine.mode === 'cloudflare';
  $('account-field').hidden = !needsCloudflare;
  // Un seul champ de jeton affiché pour Pastorale, partagé entre les deux parcours.
  // Les autres projets conservent le champ historique dans leur formulaire.
  const pastoral = $('profile').value === 'ecole-pastorale';
  $('token-field').hidden = local || pastoral;
  $('account').required = needsCloudflare;
  $('token').required = !local && !pastoral;
  if (pastoral && $('pq-token-field')) {
    const source = needsCloudflare ? 'Cloudflare Workers AI'
      : engine.mode === 'bfl' ? 'Black Forest Labs' : 'Replicate';
    $('pq-token-field').querySelector('small').textContent =
      `Jeton pour les deux parcours. Grades 1 à 6 : Replicate. Génération classique : ${source}. `
      + 'Non enregistré sur disque; effacé à chaque lancement de lot.';
  }
  $('token-label').textContent = needsCloudflare ? 'Jeton Cloudflare Workers AI'
    : engine.mode === 'replicate' ? 'Jeton API Replicate' : 'Clé API Black Forest Labs';
  $('reference-controls').hidden = $('reference-mode').hidden = local || !!catalogue?.textOnly;
  batchEstimate();
  showEngineStatus();
}

$('engine').addEventListener('change', showEngine);
$('all-themes').addEventListener('change', () => {
  const allThemes = $('all-themes').checked;
  $('comparison').disabled = allThemes;
  if (allThemes) {
    $('comparison').checked = false;
    $('refresh-images').disabled = false;
    $('limit').value = '0';
  }
  batchEstimate();
  clearBranch();
});
$('comparison').addEventListener('change', () => {
  $('refresh-images').disabled = $('comparison').checked;
  if ($('comparison').checked) $('limit').value = '6';
  batchEstimate();
});

$('limit').addEventListener('input', batchEstimate);
$('branch').addEventListener('change', batchEstimate);

action('generation', async () => {
  const selected = generationSelection();
  const limit = Number($('limit').value);
  const engine = $('engine').value;
  const mode = engines[engine].mode;
  const comparison = $('comparison').checked;
  if (comparison && !(limit >= 1 && limit <= 24)) throw Error('Choisis entre 1 et 24 images pour comparer.');
  const data = await api('plan', selected);
  const available = data.pending + data.refreshable;
  const count = limit ? Math.min(limit, available) : available;
  if (!count) { showLinks(data); $('progress').textContent = 'Les images de ce lot sont déjà présentes.'; return; }
  const cost = (engines[engine].unit_usd === undefined)
    ? ' Calcul local sur ton ordinateur.'
    : ' Coût API estimé : ' + (count * engines[engine].unit_usd).toFixed(2) + ' $ US (1 MP, hors taxes et références).';
  const target = selected.allThemes ? ' pour tous les thèmes' : '';
  if (!window.confirm('Générer au plus ' + count + ' images' + target + ' ?' + cost)) return;
  const body = {...selected, limit, engine, comparison};
  if (mode === 'upload') {
    const file = $('workflow').files[0];
    if (!file || file.size > 1024 * 1024) throw Error('Choisis un workflow JSON de 1 Mo maximum.');
    body.workflow = JSON.parse(await file.text());
  } else if (['cloudflare','replicate','bfl'].includes(mode)) {
    body.account = $('account').value;
    const sharedField = $('profile').value === 'ecole-pastorale' ? $('pq-token') : $('token');
    if (!sharedField.value.trim()) throw Error('Inscris le jeton API dans le champ de génération.');
    body.token = sharedField.value.trim();
    body.withoutReference = selected.allThemes || catalogue.textOnly || $('without-reference').checked;
    sharedField.value = '';
  }
  await api('generer', body);
  await monitor();
  if (!comparison && !selected.allThemes) await refreshImages();
}, 'submit');


// École Pastorale : six grades comparables par prompt, avec notes et choix final.
function pqFiltered() {
  if (!pqData) return [];
  const theme = $('pq-theme').value;
  const branch = $('pq-branch').value;
  const slot = $('pq-slot').value;
  const state = $('pq-state').value;
  const rating = $('pq-rating').value;
  const publication = $('pq-publication').value;
  const missingGrade = $('pq-missing-grade').value;
  const query = $('pq-search').value.toLocaleLowerCase('fr-CA').trim();
  const onlySelected = $('pq-only-selected').checked;
  return pqData.rows.filter(row => {
    if (onlySelected && !(pqMode === 'review' ? pqApprovalPicks.has(row.key) : pqPicks.has(row.key))) return false;
    if (theme && row.theme !== theme) return false;
    if (branch && row.branch !== branch) return false;
    if (missingGrade && row.grades[missingGrade]?.present) return false;
    if (slot && row.slot !== slot) return false;
    if (publication === 'missing' && row.published) return false;
    if (publication === 'published' && !row.published) return false;
    if (query && !(row.course + ' ' + row.title + ' ' + row.theme_name + ' ' + row.key).toLocaleLowerCase('fr-CA').includes(query)) return false;
    const shown = pqGradeIds.filter(g => document.getElementById('pq-show-'+g)?.checked);
    const present = shown.filter(g => row.grades[g]?.present).length;
    const totalVisible = shown.length;
    if (state === 'missing' && present === totalVisible) return false;
    if (state === 'ready' && present !== totalVisible) return false;
    if (state === 'some' && present === 0) return false;
    if (state === 'chosen' && !row.best) return false;
    if (state === 'unchosen' && row.best) return false;
    const notes = Object.values(row.notes || {});
    if (rating === 'none' && notes.length > 0) return false;
    if (rating && rating !== 'none' && !notes.includes(Number(rating))) return false;
    return true;
  });
}
function pqElement(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
function pqUpdateOverview(filtered) {
  const stats = $('pq-grade-stats');
  const all = pqData.rows;
  const note = n => new Intl.NumberFormat('fr-CA').format(n);
  stats.replaceChildren(...pqGradeIds.filter(id => document.getElementById('pq-show-'+id)?.checked).map(id => {
    const available = all.filter(r => r.grades[id]?.present).length;
    const tile = pqElement('div', 'pq-stat-card' + (id === 'g6' ? ' pq-stat-luxe' : ''));
    const info = pqData.grades[id];
    const title = pqElement('span', 'pq-stat-caption', id === 'g6' ? 'G6 · Vidéo LUXE' : `${id.toUpperCase()} · ${info.name.replace(/^Grade \d+ · /, '')}`);
    const value = pqElement('strong', 'pq-stat-value', `${note(available)} / ${note(all.length)}`);
    const bar = document.createElement('progress'); bar.max = all.length || 1; bar.value = available;
    bar.setAttribute('aria-label', `${title.textContent} : ${note(available)} sur ${note(all.length)} réalisés`);
    tile.append(title, value, bar);
    return tile;
  }));
  const selectedGrades = pqSelectedGrades();
  const selectedRows = all.filter(row => pqPicks.has(row.key));
  const missing = selectedRows.flatMap(row => selectedGrades.filter(grade => !row.grades[grade]?.present).map(grade => [grade, row]));
  const videos = missing.filter(([grade]) => grade === 'g6').length;
  const cost = missing.reduce((sum, [grade]) => sum + (Number(pqData.grades[grade]?.unit_usd) || 0), 0);
  const budget = cost.toLocaleString('fr-CA', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  $('pq-selection-summary').textContent = `${note(selectedRows.length)} prompt(s) sélectionné(s) pour GÉNÉRER · ${selectedGrades.map(g => g.toUpperCase()).join(' + ') || 'Aucun grade'}`;
  const queued = [...pqApprovalPicks.values()];
  const countByGrade = ['g1','g2','g3'].map(g => `${g.toUpperCase()}: ${queued.filter(x => x === g).length}`).join(' · ');
  $('pq-publish-selection-summary').textContent = `${note(queued.length)} image(s) à approuver et publier · ${countByGrade}`;
  $('pq-publish').disabled = pqBusy || queued.length === 0;
  for (const id of ['pq-publish-select-page','pq-publish-select-filtered','pq-publish-clear']) $(id).disabled = pqBusy;
  const warning = videos > 5 ? ' · Maximum 5 vidéos LUXE par lot : réduis la sélection.'
    : missing.length > 768 ? ' · Maximum 768 générations par lot : réduis les grades ou les prompts.' : '';
  const estimate = $('pq-plan-preview');
  estimate.textContent = !selectedRows.length ? 'Sélectionne des prompts pour préparer un lot.'
    : !selectedGrades.length ? 'Coche un ou plusieurs grades.'
    : !missing.length ? 'Tous les résultats des grades choisis existent déjà. Rien à générer.'
    : `${note(missing.length)} résultat(s) à générer · ≈ ${budget} $ US, hors taxes et reprises${videos ? ` · dont ${videos} vidéo(s) LUXE` : ''}${warning}`;
  estimate.classList.toggle('pq-plan-warning', Boolean(warning));
  $('pq-generate').disabled = pqBusy || !selectedRows.length || !selectedGrades.length || !missing.length || Boolean(warning);
  $('pq-refresh').disabled = pqBusy;
  for (const id of ['pq-select-all-filtered', 'pq-select-missing-filtered', 'pq-only-selected', 'pq-reset-filters']) $(id).disabled = pqBusy;
}

function pqWatchVideos() {
  if (pqVideoObserver) pqVideoObserver.disconnect();
  if (!('IntersectionObserver' in window)) return;
  pqVideoObserver = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const video = entry.target;
      if (entry.isIntersecting) video.play().catch(() => {});
      else video.pause();
    }
  }, {rootMargin: '120px 0px'});
  document.querySelectorAll('#pq-rows .pq-video').forEach(video => pqVideoObserver.observe(video));
}

function pqRender() {
  if (!pqData) return;
  const reviewMode = pqMode === 'review';
  $('pq-production-area').hidden = reviewMode;
  $('pq-publish-panel').hidden = !reviewMode;
  $('pq-mode-review').setAttribute('aria-pressed', String(reviewMode));
  $('pq-mode-produce').setAttribute('aria-pressed', String(!reviewMode));
  $('pq-results-title').textContent = reviewMode ? 'Images à réviser et publier' : 'Comparer les six grades';
  $('pq-filters-title').textContent = reviewMode ? 'Filtrer les images à réviser' : 'Filtrer les prompts à générer';
  $('pq-filters-description').textContent = reviewMode ? 'Sélectionne les images correctes sous leur aperçu, puis approuve-les.' : 'Filtre les prompts pour choisir ceux à générer.';
  $('pq-results-description').textContent = reviewMode
    ? 'Chaque image possède sa propre case « À publier ». Cliquer « Choisir cette image » ne publie rien.'
    : 'Une ligne par prompt, six grades possibles. La sélection du prompt sert uniquement à générer.';
  $('pq-mode-description').textContent = reviewMode
    ? 'Choisis tes images G1, G2 ou G3 directement dans leurs cartes. Tu peux aussi sélectionner toutes les images filtrées.'
    : 'Choisis les prompts et les grades à produire; les images déjà présentes seront ignorées.';
  document.body.classList.toggle('pq-review-active', reviewMode);
  const filtered = pqFiltered();
  const pageSize = 12;
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  pqPage = Math.min(pqPage, pages - 1);
  const visible = filtered.slice(pqPage * pageSize, (pqPage + 1) * pageSize);
  $('pq-total').textContent = `${filtered.length} prompt(s) / ${pqData.total}`;
  pqUpdateOverview(filtered);
  $('pq-empty').hidden = filtered.length > 0;
  for (const id of ['pq-prev', 'pq-prev-bottom']) $(id).disabled = pqPage === 0 || pqBusy;
  for (const id of ['pq-next', 'pq-next-bottom']) $(id).disabled = pqPage === pages - 1 || pqBusy;
  for (const id of ['pq-page-label', 'pq-page-label-bottom']) $(id).textContent = `Page ${pqPage + 1} / ${pages}`;
  $('pq-rows').replaceChildren(...visible.map(row => {
    const article = pqElement('article', 'pq-row');
    const heading = pqElement('div', 'pq-row-heading');
    const pick = document.createElement('input');
    pick.setAttribute('aria-label', `Sélectionner ${row.course} · ${row.title} · ${row.slot}`);
    pick.type = 'checkbox'; pick.value = row.key; pick.checked = pqPicks.has(row.key); pick.disabled = pqBusy;
    pick.addEventListener('change', () => { if (pick.checked) pqPicks.add(row.key); else pqPicks.delete(row.key); pqRender(); });
    const title = pqElement('div', '', `${row.course} · ${row.title} · ${row.slot === 'concept' ? 'Concept' : 'Situation'}`);
    title.append(pqElement('small', 'pq-muted', `${row.theme_name} · ${row.branch} · ${row.key}`));
    if (row.published) title.append(pqElement('small','pq-muted',` ✓ Publié · ${String(row.published.grade || 'g1').toUpperCase()}`));
    if (pqMode === 'produce') heading.append(pick, title);
    else heading.append(title);
    const promptDetails = pqElement('details', 'pq-prompt');
    const promptSummary = pqElement('summary', '', 'Voir le prompt commun aux 6 grades');
    const promptText = pqElement('p', '', row.prompt);
    promptDetails.append(promptSummary, promptText);
    const scroller = pqElement('div', 'pq-scroller');
    const columns = pqElement('div', 'pq-columns');
    for (const [grade, meta] of Object.entries(pqData.grades)) {
      if (!document.getElementById('pq-show-'+grade)?.checked) continue;
      const item = row.grades[grade];
      const col = pqElement('div', 'pq-cell' + (row.best === grade ? ' pq-best' : '') + (grade === 'g6' ? ' pq-luxe' : ''));
      col.append(pqElement('strong', 'pq-grade-heading', meta.name));
      if (item.present) {
        // Révision : sélection attachée à CETTE image (prompt + grade), jamais au prompt seul.
        if (reviewMode && ['g1', 'g2', 'g3'].includes(grade)) {
          const published = Boolean(row.published);
          const canReplace = $('pq-publish-replace').checked;
          if (published) col.append(pqElement('small','pq-published-label',`✓ Publiée : ${(row.published.grade || 'g1').toUpperCase()}`));
          const choice = pqElement('label', 'pq-approval-check' + (pqApprovalPicks.get(row.key) === grade ? ' is-checked' : ''));
          const check = document.createElement('input');
          check.type = 'checkbox';
          check.checked = pqApprovalPicks.get(row.key) === grade;
          check.disabled = pqBusy || (published && !canReplace);
          check.setAttribute('aria-label', `À publier : ${row.title} ${row.slot}, ${meta.name}`);
          check.addEventListener('change', () => {
            if (check.checked) pqApprovalPicks.set(row.key, grade);
            else pqApprovalPicks.delete(row.key);
            pqRender();
          });
          choice.append(check, document.createTextNode(published && !canReplace ? 'Déjà publiée' : 'À publier'));
          col.append(choice);
        }
        if (item.kind === 'video') {
          const video = document.createElement('video');
          video.className = 'pq-video'; video.src = item.url;
          video.muted = true; video.loop = true; video.autoplay = true; video.playsInline = true;
          video.controls = true; video.preload = 'none';
          video.setAttribute('aria-label', `${row.title} : scène animée en boucle`);
          col.append(video);
          const enlarge = pqElement('button', 'pq-preview', 'Voir la vidéo en grand');
          enlarge.type = 'button';
          enlarge.addEventListener('click', () => {
            $('pq-lightbox-image').hidden = true;
            $('pq-lightbox-video').hidden = false;
            $('pq-lightbox-video').src = item.url;
            $('pq-lightbox').showModal();
            $('pq-lightbox-video').play().catch(() => {});
          });
          col.append(enlarge);
        } else {
          const previewButton = pqElement('button', 'pq-preview'); previewButton.type = 'button';
          const img = new Image(); img.src = item.url; img.alt = `${row.title} : ${meta.name}`; img.loading = 'lazy';
          previewButton.append(img);
          previewButton.addEventListener('click', () => {
            $('pq-lightbox-video').pause(); $('pq-lightbox-video').removeAttribute('src');
            $('pq-lightbox-video').hidden = true;
            $('pq-lightbox-image').hidden = false;
            $('pq-lightbox-image').src = item.url;
            $('pq-lightbox').showModal();
          });
          col.append(previewButton);
        }
        if (reviewMode && ['g1', 'g2', 'g3'].includes(grade)) {
          const publishOne = pqElement('button','pq-publish-one','✓ Approuver et publier cette image');
          publishOne.type = 'button';
          publishOne.disabled = pqBusy || (Boolean(row.published) && !$('pq-publish-replace').checked);
          publishOne.addEventListener('click', () => pqPublishItems([{key: row.key, grade}]));
          col.append(publishOne);
        }
        const label = pqElement('label', 'pq-note-label', 'Note de qualité (facultative)');
        const selector = document.createElement('select');
        for (const [v, t] of [['', 'Non notée'], ['1', '1 · faible'], ['2', '2 · passable'], ['3', '3 · bonne'], ['4', '4 · excellente']]) selector.append(new Option(t, v));
        selector.value = String(row.notes?.[grade] || '');
        selector.disabled = pqBusy;
        selector.addEventListener('change', async () => {
          report(); selector.disabled = true;
          try {
            const value = selector.value ? Number(selector.value) : null;
            await api('pastorale/qualites/noter', {profile: 'ecole-pastorale', root: $('root').value,
              key: row.key, grade, note: value, best: row.best || null});
            if (!row.notes) row.notes = {};
            if (value === null) delete row.notes[grade]; else row.notes[grade] = value;
          } catch (err) { report(err); }
          finally { selector.disabled = pqBusy; }
        });
        label.append(selector); col.append(label);
        const best = pqElement('button', 'pq-choose', row.best === grade ? '★ Préférence enregistrée (sans publication)' : '★ Marquer comme préférée (sans publier)');
        best.type = 'button'; best.disabled = pqBusy;
        best.addEventListener('click', async () => {
          report(); best.disabled = true;
          try {
            const winner = row.best === grade ? null : grade;
            await api('pastorale/qualites/noter', {profile: 'ecole-pastorale', root: $('root').value,
              key: row.key, grade, note: row.notes?.[grade] ?? null, best: winner});
            row.best = winner; pqRender();
          } catch (err) { report(err); best.disabled = pqBusy; }
        });
        col.append(best);
      } else {
        col.append(pqElement('div', 'pq-missing', grade === 'g6' ? 'Vidéo LUXE MiniMax H3 à générer après l’image grade 3 (1,04 $ US env.)' : 'Image à générer'));
      }
      columns.append(col);
    }
    const visibleCount = pqGradeIds.filter(g => document.getElementById('pq-show-'+g)?.checked).length;
    columns.style.gridTemplateColumns = `repeat(${Math.max(visibleCount, 1)}, minmax(170px, 1fr))`;
    columns.style.minWidth = `${Math.max(visibleCount, 1) * 185}px`;
    scroller.append(columns);
    article.append(heading, promptDetails, scroller);
    return article;
  }));
  pqWatchVideos();
}
async function pqLoad() {
  if ($('profile').value !== 'ecole-pastorale') return;
  pqData = await api('pastorale/qualites', {profile: 'ecole-pastorale', root: $('root').value});
  $('pastorale-qualites').hidden = false;
  if (pqMode === 'review' && !$('pq-publication').value) $('pq-publication').value = 'missing';
  syncPastoralLayout();
  const previous = $('pq-theme').value;
  const map = new Map(pqData.rows.map(r => [r.theme, r.theme_name]));
  options($('pq-theme'), [['', 'Tous les styles'], ...[...map.entries()]]);
  if (map.has(previous)) $('pq-theme').value = previous;
  pqRender();
}
for (const id of ['pq-theme', 'pq-branch', 'pq-slot', 'pq-state', 'pq-rating', 'pq-missing-grade', 'pq-publication', 'pq-search', 'pq-only-selected']) {
  $(id).addEventListener(id === 'pq-search' ? 'input' : 'change', () => { pqPage = 0; pqRender(); });
}
for (const id of ['pq-prev', 'pq-prev-bottom']) $(id).addEventListener('click', () => { pqPage -= 1; pqRender(); });
for (const id of ['pq-next', 'pq-next-bottom']) $(id).addEventListener('click', () => { pqPage += 1; pqRender(); });
$('pq-reset-filters').addEventListener('click', () => {
  for (const id of ['pq-theme', 'pq-branch', 'pq-slot', 'pq-state', 'pq-rating', 'pq-missing-grade', 'pq-publication', 'pq-search']) $(id).value = '';
  $('pq-only-selected').checked = false;
  pqPage = 0; pqRender();
});
$('pq-refresh').addEventListener('click', async () => {
  report();
  try { await pqLoad(); $('pq-progress').textContent = 'Résultats actualisés depuis les fichiers locaux.'; }
  catch (err) { report(err); }
});
$('pq-select-page').addEventListener('click', () => {
  const rows = pqFiltered().slice(pqPage * 12, (pqPage + 1) * 12);
  for (const row of rows) pqPicks.add(row.key);
  pqRender();
});
$('pq-select-all-filtered').addEventListener('click', () => {
  for (const row of pqFiltered()) pqPicks.add(row.key);
  pqRender();
});
$('pq-select-missing-filtered').addEventListener('click', () => {
  const grades = pqSelectedGrades();
  if (!grades.length) { report(new Error('Choisis un grade avant de sélectionner les images manquantes.')); return; }
  for (const row of pqFiltered()) if (grades.some(g => !row.grades[g].present)) pqPicks.add(row.key);
  pqRender();
});
$('pq-clear-selection').addEventListener('click', () => { pqPicks.clear(); pqRender(); });
for (const grade of pqGradeIds) $('pq-' + grade).addEventListener('change', pqRender);
for (const grade of pqGradeIds) {
  document.getElementById('pq-show-'+grade).addEventListener('change', () => {pqPage = 0; pqRender();});
}
function pqSelectableForApproval(row, grade) {
  return row.grades[grade]?.present && (!row.published || $('pq-publish-replace').checked);
}
function pqBulkApprove(visibleOnly) {
  if (!pqData || pqBusy) return;
  const grade = $('pq-publish-grade').value;
  const filtered = pqFiltered();
  const rows = visibleOnly ? filtered.slice(pqPage * 12, (pqPage + 1) * 12) : filtered;
  let added = 0;
  for (const row of rows) {
    if (pqSelectableForApproval(row, grade)) {
      pqApprovalPicks.set(row.key, grade);
      added += 1;
    }
  }
  $('pq-publish-status').textContent = added
    ? `${added} image(s) ${grade.toUpperCase()} ajoutée(s) à la sélection. Vérifie les cartes avant de publier.`
    : `Aucune image ${grade.toUpperCase()} disponible dans cette vue. Vérifie le filtre ou le grade.`;
  pqRender();
}
async function pqPublishItems(items) {
  if (pqBusy) return;
  report();
  const replace = $('pq-publish-replace').checked;
  try {
    if (!items.length) throw Error('Coche « À publier » sur les images désirées ou utilise la sélection rapide.');
    const byKey = new Map(pqData.rows.map(row => [row.key, row]));
    const unique = new Set();
    const groups = new Map([['g1', []], ['g2', []], ['g3', []]]);
    for (const item of items) {
      if (unique.has(item.key)) throw Error('Un seul grade peut être publié par prompt.');
      unique.add(item.key);
      const row = byKey.get(item.key);
      if (!row || !groups.has(item.grade) || !row.grades[item.grade]?.present) {
        throw Error(`Image ${item.grade.toUpperCase()} absente ou non reconnue : ${item.key}`);
      }
      if (row.published && !replace) throw Error(`Image déjà publiée : ${item.key}. Active le remplacement uniquement pour la changer.`);
      groups.get(item.grade).push(item.key);
    }
    // Pré-vérification de TOUS les groupes avant le premier changement de fichier.
    const requests = [];
    let total = 0;
    for (const [grade, keys] of groups) {
      // Les lots sont divisés en groupes prudents : une validation et une sauvegarde par paquet.
      for (let start = 0; start < keys.length; start += 40) {
        const batch = keys.slice(start, start + 40);
        const base = {profile: 'ecole-pastorale', root: $('root').value, keys: batch, grade};
        const check = await api('pastorale/publication/plan', base);
        if (check.missing) throw Error(`${check.missing} image(s) ${grade.toUpperCase()} manquante(s) : ${check.missing_keys.slice(0, 3).join(', ')}`);
        if (check.existing && !replace) throw Error(`${check.existing} image(s) déjà publiée(s). Utilise « Non publiées » ou active explicitement le remplacement.`);
        requests.push({base, count: batch.length});
        total += batch.length;
      }
    }
    const detail = requests.map(r => `${r.base.grade.toUpperCase()}: ${r.count}`).join(' · ');
    if (!confirm(`APPROBATION FINALE : publier ${total} image(s) dans École Pastorale (${detail}) ?\n${replace ? 'Les anciens fichiers seront sauvegardés avant remplacement.\n' : ''}Publication locale GRATUITE, sans Replicate. Les textes de cours ne sont pas approuvés par cette action.`)) return;
    pqBusy = true; pqRender();
    let success = 0;
    try {
      for (const {base, count} of requests) {
        $('pq-publish-status').textContent = `Publication de ${base.grade.toUpperCase()} : ${count} image(s)…`;
        const saved = await api('pastorale/publication/publier', {...base, replace});
        success += saved.published || 0;
        for (const key of base.keys) pqApprovalPicks.delete(key);
      }
      await pqLoad();
      $('pq-publish-status').textContent = `✓ ${success} image(s) approuvée(s) et publiée(s) dans Pastorale. Aucun appel Replicate.`;
    } catch (error) {
      // Les lots précédemment réussis restent publiés (sauvegarde faite par le serveur).
      await pqLoad();
      throw Error(`${success} image(s) déjà publiée(s). La suite a échoué : ${error.message}`);
    } finally {
      pqBusy = false; pqRender();
    }
  } catch (error) {
    report(error);
    $('pq-publish-status').textContent = 'Publication non effectuée ou incomplète : ' + error.message;
  }
}
$('pq-publish-select-page').addEventListener('click', () => pqBulkApprove(true));
$('pq-publish-select-filtered').addEventListener('click', () => pqBulkApprove(false));
$('pq-publish-clear').addEventListener('click', () => { pqApprovalPicks.clear(); pqRender(); });
$('pq-publish-replace').addEventListener('change', () => {
  if (!$('pq-publish-replace').checked && pqData) {
    const byKey = new Map(pqData.rows.map(row => [row.key,row]));
    for (const key of pqApprovalPicks.keys()) if (byKey.get(key)?.published) pqApprovalPicks.delete(key);
  }
  pqRender();
});
$('pq-publish').addEventListener('click', () => pqPublishItems([...pqApprovalPicks].map(([key, grade]) => ({key,grade}))));
function pqSwitchMode(mode) {
  if (!['produce','review'].includes(mode)) return;
  pqMode = mode;
  if (mode === 'review' && $('pq-publication').value === '') $('pq-publication').value = 'missing';
  if (mode === 'produce' && $('pq-publication').value === 'missing') $('pq-publication').value = '';
  $('pq-only-selected').checked = false;
  pqPage = 0;
  pqRender();
}
$('pq-mode-review').addEventListener('click', () => pqSwitchMode('review'));
$('pq-mode-produce').addEventListener('click', () => pqSwitchMode('produce'));
$('pq-lightbox-close').addEventListener('click', () => $('pq-lightbox').close());
$('pq-lightbox').addEventListener('close', () => { $('pq-lightbox-video').pause(); $('pq-lightbox-video').removeAttribute('src'); });
$('pq-stop').addEventListener('click', async () => {
  try { $('pq-stop').disabled = true; await api('arreter', {}); $('pq-progress').textContent = 'Arrêt demandé après l’image en cours.'; }
  catch (error) { report(error); $('pq-stop').disabled = false; }
});
$('pq-generate').addEventListener('click', async () => {
  report();
  try {
    if (!pqPicks.size) throw Error('Sélectionne au moins un prompt dans la grille.');
    const grades = pqSelectedGrades();
    if (!grades.length) throw Error('Coche au moins un grade à générer.');
    const keys = [...pqPicks];
    const request = {profile: 'ecole-pastorale', root: $('root').value, keys, grades};
    const plan = await api('pastorale/qualites/plan', request);
    if (!plan.missing) { $('pq-progress').textContent = 'Toutes les images des grades choisis existent déjà.'; return; }
    const expected = plan.cost_usd.toFixed(2);
    const videoCost = (plan.video_count * 1.04).toFixed(2);
    const detail = Object.entries(plan.missing_by_grade).map(([grade, count]) => `${grade.toUpperCase()}: ${count}`).join(' · ');
    if (!confirm(`Grades choisis : ${grades.join(', ')}. ${plan.prompts} prompt(s), ${plan.missing} génération(s) manquante(s) (${detail}), ${plan.existing} résultat(s) déjà présent(s) à ignorer.\nEstimation Replicate : ${expected} $ US, hors reprises et taxes.\nVidéo LUXE : ${plan.video_count} scène(s), environ ${videoCost} $ US inclus. Ce prix est indicatif. Confirmer le lot payant ?`)) return;
    if (plan.video_count && !confirm(`CONFIRMATION VIDÉO LUXE : ${plan.video_count} scène(s) animée(s) MiniMax H3 pour environ ${videoCost} $ US. Cette étape est payante et ne peut être annulée après lancement. Confirmer ?`)) return;
    const token = $('pq-token').value.trim();
    if (!token) throw Error('Inscris ton jeton API Replicate pour ce lot.');
    $('pq-token').value = '';
    const started = await api('pastorale/qualites/generer', {...request, token});
    $('pq-progress').textContent = started.message || `Génération de ${started.images} essais en cours…`;
    if (!started.started) return;
    pqBusy = true; $('pq-stop').hidden = false; pqRender();
    try {
      while (true) {
        const status = await api('etat');
        $('pq-progress').textContent = status.message || 'Génération en cours…';
        if (!status.active) break;
        await new Promise(resolve => setTimeout(resolve, 1200));
      }
    } finally {
      pqBusy = false; $('pq-stop').hidden = true; $('pq-stop').disabled = false;
      pqPicks.clear();
      await pqLoad();
    }
  } catch (error) { pqBusy = false; $('pq-progress').textContent = 'Erreur : ' + error.message; report(error); pqRender(); }
});

(async () => {
  try {
    [profiles, engines] = await Promise.all([api('profils'), api('moteurs')]);
    const availableEngines = Object.entries(engines).filter(([, engine]) => visibleModel(engine));
    if (!availableEngines.length) throw Error('Aucun moteur de génération disponible hors Cloudflare.');
    options($('engine'), availableEngines.map(([id, engine]) => [id, modelWithPrice(engine)]));
    // Par défaut, reprendre Replicate Klein 4B, comme dans la collection Québec.
    if (availableEngines.some(([id]) => id === 'replicate-klein-4b')) $('engine').value = 'replicate-klein-4b';
    buildCollectionFilters();
    options($('profile'), Object.entries(profiles).map(([id, config]) => [id, config.name]));
    if ('ecole-quebec' in profiles) $('profile').value = 'ecole-quebec';
    $('profile').dispatchEvent(new Event('change'));
    if ((await api('etat')).active) await monitor();
  } catch (error) { report(error); }
})();

// La navigation entre projets reste pilotée par personnages.js.
document.addEventListener('click', event => {
  if (event.target.closest('.v6-nav-item')) queueMicrotask(syncPastoralLayout);
});

// Atelier Images — Mode Révision express (Replicate prioritaire, sans Cloudflare).
// Extensions isolées : les écrans et raccourcis de la galerie existante sont préservés.
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const state = {
    rows: [], trash: [], tab: 'todo', index: 0, model: 'replicate-klein-4b',
    skipped: new Set(), active: false, loading: false, queue: Promise.resolve(),
    inFlight: new Set(), undo: null, scope: 'current', loadId: 0, message: '', publishing: false,
  };
  const tabs = ['todo', 'approved', 'published', 'retry', 'conflicts'];
  const tabText = {todo:'À examiner', approved:'Approuvées, à publier', published:'Publiées',
    retry:'À régénérer', conflicts:'Conflits'};
  const fmt = n => n.toLocaleString('fr-CA');
  function visibleModels() {
    return Object.entries(engines).filter(([, m]) => m && m.provider !== 'cloudflare' && m.mode !== 'cloudflare');
  }
  function engineCaption(model) {
    const price = Number.isFinite(model.unit_usd)
      ? `≈ ${model.unit_usd.toLocaleString('fr-CA', {maximumFractionDigits:5})} $ US/image`
      : 'frais API non estimés';
    return `${model.name} · ${price}`;
  }
  function payload(theme) {
    return {profile:el('profile').value, root:el('root').value,
      theme, branch:'', palette:catalogue.themes[theme].colors};
  }
  function currentThemeNames() {
    return state.scope === 'all' ? Object.keys(catalogue.themes) : [el('theme').value];
  }
  function selectedRows() { return state.rows.filter(r => r.engine === state.model && !r.expressRemoved); }
  function isIntegrated(row) { return ['integree','identique-publiee'].includes(row.status) || row.same_as_published; }
  function rowMatches(row, tab) {
    if (tab === 'todo') return row.status === 'nouvelle' && !state.skipped.has(row.key);
    if (tab === 'approved') return row.status === 'validee' && !row.covered_elsewhere && !isIntegrated(row);
    if (tab === 'published') return isIntegrated(row);
    if (tab === 'conflicts') return ['nouvelle','validee'].includes(row.status) && row.covered_elsewhere;
    return false;
  }
  function queueRows(tab=state.tab) {
    if (tab === 'retry') return state.trash.filter(r => r.engine === state.model && currentThemeNames().includes(r.theme));
    return selectedRows().filter(r => rowMatches(r,tab));
  }
  function current() { return queueRows()[state.index] || null; }
  function setMessage(msg, error=false) {
    state.message=msg;
    el('express-message').textContent=msg;
    el('express-message').dataset.error=String(error);
  }
  function updateTabs() {
    const rowSet = selectedRows();
    const totals = {
      todo:rowSet.filter(r=>r.status==='nouvelle').length,
      approved:rowSet.filter(r=>rowMatches(r,'approved')).length,
      published:rowSet.filter(r=>isIntegrated(r)).length,
      retry:state.trash.filter(r=>r.engine===state.model && currentThemeNames().includes(r.theme)).length,
      conflicts:rowSet.filter(r=>rowMatches(r,'conflicts')).length,
    };
    for (const button of document.querySelectorAll('#express-tabs button[data-express-tab]')) {
      const tab=button.dataset.expressTab;
      button.querySelector('span').textContent=fmt(totals[tab]);
      button.setAttribute('aria-pressed',String(tab===state.tab));
      button.classList.toggle('active',tab===state.tab);
    }
    const defer=state.skipped.size;
    el('express-deferred').hidden = defer===0;
    el('express-deferred').textContent = `Revoir les ${fmt(defer)} image(s) passées`;
    el('express-publish-batch').disabled = state.loading || state.publishing || state.inFlight.size>0 || !totals.approved;
    el('express-publish-batch').textContent = `Intégrer les approuvées sans conflit (${fmt(totals.approved)})`;
  }
  function makePreview(row) {
    const image=el('express-image');
    image.hidden = !row || !row.url;
    if (row?.url) {
      if (image.getAttribute('src')!==row.url) image.setAttribute('src',row.url);
      image.alt = `${row.titre||row.cours} — ${row.slot} — ${row.engine_name}`;
    } else image.removeAttribute('src');
    el('express-image-link').hidden = !row?.url;
    if (row?.url) el('express-image-link').href=row.url;
  }
  function preloadNext() {
    if (state.tab==='retry') return;
    const list=queueRows();
    for (const row of list.slice(state.index+1,state.index+4)) {
      if (row?.url) { const image=new Image(); image.decoding='async'; image.src=row.url; }
    }
  }
  function render() {
    updateTabs();
    const list=queueRows();
    state.index = Math.min(Math.max(0,state.index),Math.max(0,list.length-1));
    const row=current();
    el('express-position').textContent = list.length
      ? `${fmt(state.index+1)} / ${fmt(list.length)} · ${tabText[state.tab]}`
      : `0 / 0 · ${tabText[state.tab]}`;
    el('express-title-line').textContent = row
      ? `${catalogue.themes[row.theme]?.name || row.theme} · ${row.titre||row.cours}`
      : (state.loading ? 'Chargement du catalogue…' : 'File vide — aucune image à traiter ici');
    el('express-info').textContent = row
      ? `${row.cours||row.course} · ${row.slot||''} · ${row.engine_name||engines[row.engine]?.name||row.engine||''}`
      : '';
    el('express-state').textContent = row
      ? state.tab==='retry' ? 'En corbeille · prête pour régénération' : (statusLabels[row.status]||row.status)
      : '';
    el('express-prompt').textContent = row?.prompt || '';
    makePreview(row);
    const ready=!!row&&!state.loading;
    el('express-approve').disabled = !ready || state.tab!=='todo' || state.inFlight.has(row.key);
    el('express-discard').disabled = !ready || !['todo','approved','conflicts'].includes(state.tab) || state.inFlight.has(row.key);
    el('express-skip').disabled = !ready || state.tab!=='todo';
    el('express-previous').disabled = !ready || state.index===0;
    el('express-next').disabled = !ready || state.index>=list.length-1;
    el('express-undo').disabled = !state.undo;
    el('express-replace').hidden = state.tab!=='conflicts';
    el('express-replace').disabled = !ready || state.inFlight.has(row.key);
    el('express-retry-restore').hidden = state.tab!=='retry';
    el('express-retry-restore').disabled = !ready;
    el('express-retry-status').hidden = state.tab!=='retry';
    preloadNext();
  }
  function selectTab(tab) {state.tab=tab;state.index=0;render();}
  function nextStep() {
    if (state.index < queueRows().length-1) state.index++;
    else if (state.tab==='todo') setMessage('Fin de la file visible. Choisis un autre univers ou révise les images passées.');
    render();
  }
  function skipCurrent() {
    const row=current();if (!row)return;
    if (state.tab!=='todo') { nextStep(); return; }
    state.skipped.add(row.key);
    setMessage('Image passée, conservée dans « À examiner ».');
    render();
  }
  function prepareAction(row, action) {
    const before=state.index;
    const beforeState={status:row.status,published:row.published,same_as_published:row.same_as_published,covered_elsewhere:row.covered_elsewhere};
    if (action==='valider') row.status='validee';
    if (action==='supprimer') row.expressRemoved=true;
    if (action==='remplacer') {row.status='integree';row.published=true;row.same_as_published=true;row.covered_elsewhere=false;}
    state.inFlight.add(row.key);
    render();
    const work = async () => {
      const data=await api('revision',{...payload(row.theme),action,keys:[row.key]});
      if (data.errors?.length || data.done!==1) throw Error(data.errors?.join(' | ') || 'Opération non confirmée.');
      if (action==='supprimer') {
        const token=data.undo?.find(item=>item.key===row.key)?.token;
        if (!token) throw Error('Corbeille créée sans référence de restauration.');
        state.undo={row:{...row,expressRemoved:false},token,theme:row.theme};
        state.trash.unshift({engine:row.engine,theme:row.theme,cours:row.cours,slot:row.slot,
          titre:row.titre,key:row.key,token,date_utc:new Date().toISOString()});
      }
      if (action==='remplacer') for(const other of state.rows) {
        if (other!==row && other.scene_key===row.scene_key) {
          other.same_as_published=false;other.covered_elsewhere=true;
          if (other.status==='integree')other.status='validee';
        }
      }
      setMessage(action==='valider'?'✓ Image approuvée.':action==='supprimer'
        ?'✓ Image envoyée à la corbeille. Z pour annuler.':'✓ Variante remplacée et ancienne publication sauvegardée.');
    };
    const task=state.queue.then(work);
    state.queue=task.catch(()=>{});
    task.catch(err=>{
      if(action==='valider')row.status='nouvelle';
      if(action==='supprimer')row.expressRemoved=false;
      if(action==='remplacer') Object.assign(row,beforeState);
      setMessage(`Erreur sur ${row.cours} : ${err.message}`,true);
    }).finally(()=>{state.inFlight.delete(row.key);render();});
    state.index=before;
    render();
  }
  function approve() {const row=current();if(row&&row.status==='nouvelle'&&state.tab==='todo'&&!state.inFlight.has(row.key))prepareAction(row,'valider');}
  function discard() {const row=current();if(row&&['todo','approved','conflicts'].includes(state.tab)&&!state.inFlight.has(row.key))prepareAction(row,'supprimer');}
  async function undoDelete(entry=state.undo) {
    if(!entry)return;
    await state.queue;
    try {
      const result=await api('revision',{...payload(entry.theme),action:'annuler_suppression',tokens:[entry.token]});
      if(result.errors?.length || result.done!==1) throw Error(result.errors?.join(' | ')||'Restauration impossible.');
      const restoredKey=entry.row?.key || entry.key;
      const i=state.rows.findIndex(r=>r.key===restoredKey);
      if(entry.row && i>=0) state.rows[i]={...entry.row,expressRemoved:false};
      else {
        const fresh=await api('revision',payload(entry.theme));
        state.rows=state.rows.filter(r=>r.theme!==entry.theme).concat(fresh.images);
      }
      state.trash=state.trash.filter(r=>r.token!==entry.token);
      if(state.undo?.token===entry.token)state.undo=null;
      setMessage('✓ Image restaurée depuis la corbeille.');render();
    }catch(error){setMessage('Restauration impossible : '+error.message,true);}
  }
  async function publishApproved() {
    const candidates=selectedRows().filter(r=>rowMatches(r,'approved')&&!state.inFlight.has(r.key));
    if(!candidates.length || state.publishing)return;
    state.publishing=true;render();
    const work=async()=>{
    let published=0;let failures=[];
    const groups=new Map();
    for(const row of candidates){if(!groups.has(row.theme))groups.set(row.theme,[]);groups.get(row.theme).push(row);}
    for(const [theme,items] of groups){
      for(let i=0;i<items.length;i+=25){
        const part=items.slice(i,i+25);
        setMessage(`Publication en cours : ${published}/${candidates.length}…`);
        // Par prudence : en cas de réussite partielle, recharger ce thème pour connaître la vérité sur disque.
        try {
          const data=await api('revision',{...payload(theme),action:'integrer',keys:part.map(r=>r.key)});
          if(data.errors?.length || data.done!==part.length){
            failures.push(`${theme}: ${data.errors?.join(' | ')||'Réussite partielle'}`);
            const fresh=await api('revision',payload(theme));
            const map=new Map(fresh.images.map(r=>[r.key,r]));
            for(const old of state.rows){const n=map.get(old.key);if(n)Object.assign(old,n);}
            continue;
          }
          for(const r of part){
            r.status='integree';r.published=true;r.same_as_published=true;r.covered_elsewhere=false;
            for(const other of state.rows){
              if(other!==r && other.scene_key===r.scene_key){
                other.published=true;other.same_as_published=false;other.covered_elsewhere=true;
                if(other.status==='integree')other.status='validee';
              }
            }
          }
          published+=part.length;
        }catch(e){failures.push(`${theme}: ${e.message}`);}
        render();
      }
    }
    setMessage(`✓ ${published} publiée(s) / ${candidates.length}. ${failures.length ? failures.length+' lot(s) en erreur — consulte le message détaillé.' : 'Aucun remplacement implicite.'}`,
      failures.length>0);
    if(failures.length)el('express-error-details').textContent=failures.join('\n');
    selectTab(failures.length?'approved':'published');
    };
    const task=state.queue.then(work);
    state.queue=task.catch(()=>{});
    try {await task;} finally {state.publishing=false;render();}
  }
  async function loadTrash() {
    try{
      const data=await api('revision-express-corbeille',
        {profile:el('profile').value,root:el('root').value,allThemes:true});
      state.trash=data.trash||[];
    }catch(e){setMessage('État corbeille non disponible : '+e.message,true);}
  }
  async function reload() {
    if(!catalogue){setMessage('Charge d’abord le catalogue Ékole Québec.',true);return;}
    const load=++state.loadId;
    state.scope=el('express-scope').value;
    state.model=el('express-engine').value;
    state.rows=[];state.skipped.clear();state.index=0;state.loading=true;
    state.tab='todo';setMessage('Lecture du catalogue…');render();
    await state.queue; // Éviter de relire le disque avant la fin des décisions précédentes.
    if(load!==state.loadId)return;
    const themes=currentThemeNames();
    for(let i=0;i<themes.length;i++){
      if(load!==state.loadId)break;
      const theme=themes[i];
      try {
        const data=await api('revision',payload(theme));
        if(load!==state.loadId)break;
        state.rows.push(...data.images);
        setMessage(`Chargement ${i+1}/${themes.length} univers · ${fmt(state.rows.length)} variantes…`);
      }catch(error){setMessage(`Univers ${theme} : ${error.message}`,true);}
      render();
    }
    if(load===state.loadId){await loadTrash();state.loading=false;render();setMessage(`Prêt — ${fmt(selectedRows().length)} variantes ${engines[state.model]?.name||state.model}.`);}
  }
  function open() {
    if(!catalogue){report(Error('Clique d’abord sur « Charger le catalogue ».'));return;}
    if(el('profile').value!=='ecole-quebec'){
      report(Error('Révision express est disponible pour Ékole Québec.'));return;
    }
    el('express-review').hidden=false;
    state.active=true;
    document.body.classList.add('express-open');
    const models=visibleModels();
    el('express-engine').replaceChildren(...models.map(([id,m])=>new Option(engineCaption(m),id)));
    el('express-engine').value=models.some(([id])=>id==='replicate-klein-4b')?'replicate-klein-4b':models[0]?.[0]||'';
    el('express-scope').value='current';
    reload().catch(e=>setMessage(e.message,true));
  }
  function close() {state.loadId++;state.active=false;el('express-review').hidden=true;document.body.classList.remove('express-open');}
  document.addEventListener('keydown',e=>{
    if(!state.active||e.ctrlKey||e.altKey||e.metaKey||
      ['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName) || document.activeElement?.isContentEditable)return;
    e.stopImmediatePropagation(); // Empêcher les raccourcis de l’ancienne galerie.
    const k=e.key.toLowerCase();
    if(k==='escape'){e.preventDefault();close();return;}
    if(k==='a'){e.preventDefault();approve();}
    else if(k==='x'){e.preventDefault();discard();}
    else if(k==='z'){e.preventDefault();undoDelete();}
    else if(k==='arrowright'){e.preventDefault();skipCurrent();}
    else if(k==='arrowleft'){e.preventDefault();state.index=Math.max(0,state.index-1);render();}
    else if(k==='j'){e.preventDefault();nextStep();}
    else if(k==='k'){e.preventDefault();state.index=Math.max(0,state.index-1);render();}
  },true);
  el('open-express').addEventListener('click',open);
  el('express-close').addEventListener('click',close);
  el('express-reload').addEventListener('click',()=>reload().catch(e=>setMessage(e.message,true)));
  el('express-scope').addEventListener('change',()=>reload().catch(e=>setMessage(e.message,true)));
  el('express-engine').addEventListener('change',()=>{state.model=el('express-engine').value;state.index=0;render();});
  document.querySelectorAll('#express-tabs button[data-express-tab]').forEach(b=>b.addEventListener('click',()=>selectTab(b.dataset.expressTab)));
  el('express-approve').addEventListener('click',approve);
  el('express-discard').addEventListener('click',discard);
  el('express-skip').addEventListener('click',skipCurrent);
  el('express-next').addEventListener('click',nextStep);
  el('express-previous').addEventListener('click',()=>{state.index=Math.max(0,state.index-1);render();});
  el('express-deferred').addEventListener('click',()=>{state.skipped.clear();state.index=0;render();});
  el('express-undo').addEventListener('click',()=>undoDelete());
  el('express-retry-restore').addEventListener('click',()=>{const row=current();if(row)undoDelete(row);});
  el('express-replace').addEventListener('click',()=>{const row=current();if(row)prepareAction(row,'remplacer');});
  el('express-publish-batch').addEventListener('click',()=>publishApproved().catch(e=>setMessage(e.message,true)));
  render();
})();
