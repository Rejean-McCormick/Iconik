/* Tests du filtre modèles : vrais maîtres approuvés, candidats, filtres et navigation locale. */
'use strict';
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
class Elem {
  constructor(tag='div',id=''){this.tagName=tag;this.id=id;this.children=[];this.listeners={};this.style={};this.hidden=false;this.disabled=false;this.value='';this.textContent='';this.classList={toggle(){}};this.files=[];this.checked=false;this.open=false;this.isConnected=true;}
  append(...x){this.children.push(...x)}
  replaceChildren(...x){this.children=[...x]}
  addEventListener(name,fn){this.listeners[name]=fn}
  setAttribute(k,v){this[k]=v}
  get childElementCount(){return this.children.length}
  scrollIntoView(){this.scrolled=true}
  focus(){}
}
const ids=new Map(),el=id=>{if(!ids.has(id))ids.set(id,new Elem('div',id));return ids.get(id)};
for(const [id,val] of Object.entries({'avatar-filter':'all','avatar-presentation':'all','avatar-origine':'all','avatar-engine':'auto-4b','avatar-background':'local','avatar-role-search':'','avatar-style':''}))el(id).value=val;
const docs={getElementById:el,createElement(tag){return new Elem(tag)},querySelector(){return {content:'test'}},querySelectorAll(){return []}};
const make=(id,role,genre,origine,phase,approved,candidate)=>({id,role_id:role,role_nom:role,presentation:genre,origine,
  type:phase==='maitre'?'role':'compagnon',phase,pose:phase==='maitre'?'neutre':'saluer',master_ready:approved,candidate,
  statut:approved?'pret':'a_generer',alt:id,preview:candidate?'/api/personnages/apercu/'+id:null,
  master_preview:approved&&phase==='maitre'?'/api/personnages/modele/'+id:null});
const assets=[
  make('role-bucheron','bucheron','garcon','original','maitre',true,true),
  make('role-bucheron-fille-autochtone','bucheron','fille','autochtone','maitre',true,false),
  make('role-bucheron-fille-arabe','bucheron','fille','arabe','maitre',false,true),
  make('role-origamiste','origamiste','garcon','original','maitre',false,true),
  make('compagnon-bucheron-pose-saluer','bucheron','garcon','original','pose',true,true)
];
const inventory={assets,roles:[{id:'bucheron',nom:'Bûcheron'},{id:'origamiste',nom:'Origamiste'}],targets:[],style:'test',counts:
 {total:5,maitres:4,poses:1,maitres_approuves:2,candidats:4,publies:2}};
const win={document:docs,Option:class{},fetch:async()=>({ok:true,json:async()=>inventory}),confirm:()=>true,setTimeout,console};
vm.createContext(win);
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../web/personnages.js'),'utf8'),win);
function cards(){return el('avatar-cards').children.flatMap(group=>(group.children[1]?.children||[]))}
(async()=>{
  await el('avatar-load').listeners.click();
  assert.equal(el('avatar-role-index').children.length,2);
  await el('avatar-show-models').listeners.click();
  assert.equal(el('avatar-filter').value,'masters-approved');
  assert.equal(cards().length,2,'Seulement les 2 vrais maîtres approuvés (même sans candidat)');
  const images=cards().map(c=>c.children.find(x=>x.tagName==='img'));
  assert.ok(images.every(Boolean),'Les maîtres ont de vraies images affichées');
  assert.ok(images.every(x=>x.src.includes('/api/personnages/modele/')),'La vue modèle utilise le JPEG maître, pas le candidat');
  assert.equal(el('avatar-role-index').children.length,1);
  el('avatar-presentation').value='fille';el('avatar-presentation').listeners.change();
  el('avatar-origine').value='autochtone';el('avatar-origine').listeners.change();
  assert.equal(cards().length,1,'Filtre fille autochtone combiné');
  assert.ok(cards()[0].children[0].children[1].textContent.includes('autochtone'));
  el('avatar-presentation').value='all';el('avatar-presentation').listeners.change();
  el('avatar-origine').value='all';el('avatar-origine').listeners.change();
  el('avatar-filter').value='masters-review';el('avatar-filter').listeners.change();
  el('avatar-expand-all').listeners.click();
  assert.equal(cards().length,2,'Deux portraits candidats non approuvés');
  assert.ok(cards().every(x=>x.children[1].src.includes('/api/personnages/apercu/')));
  el('avatar-role-index').children[0].listeners.click();
  assert.ok(el('avatar-cards').children[0].open,'Index reste dans la même page');
  console.log('OK: maîtres approuvés, vrais JPEG, candidats à approuver, filtres et index');
})().catch(e=>{console.error(e);process.exitCode=1});
