'use strict';
const fs=require('node:fs'), vm=require('node:vm'), path=require('node:path'), assert=require('node:assert/strict');
class E {
 constructor(id=''){this.id=id;this.tagName='div';this.children=[];this.listeners={};this.value='';this.textContent='';this.checked=false;this.hidden=false;this.disabled=false;this.isConnected=true;this.open=false;this.classList={toggle(){}};this.files=[];this.style={};}
 addEventListener(k,fn){this.listeners[k]=fn;} append(...x){this.children.push(...x)}
 replaceChildren(...x){this.children=x;}setAttribute(k,v){this[k]=v;}get childElementCount(){return this.children.length;}
 scrollIntoView(){} focus(){}
}
const elements=new Map(), elem=id=>{if(!elements.has(id))elements.set(id,new E(id));return elements.get(id)};
for(const [k,v] of Object.entries({'avatar-mode':'libre','avatar-filter':'all','avatar-presentation':'all','avatar-origine':'all','avatar-engine':'auto-4b','avatar-background':'local','avatar-role-search':'','avatar-style':''}))elem(k).value=v;
const example=[{id:'libre-architecte-neutre',role_id:'architecte',role_nom:'Architecte',type:'compagnon',phase:'libre',pose:'neutre',origine:'asiatique',presentation:'fille',master_ready:true,candidate:false,statut:'a_generer',alt:'Architecte fille, asiatique'},
{id:'libre-architecte-saluer',role_id:'architecte',role_nom:'Architecte',type:'compagnon',phase:'libre',pose:'saluer',origine:'autochtone',presentation:'garcon',master_ready:true,candidate:false,statut:'a_generer',alt:'Architecte garçon, autochtone'}];
const inventory={mode:'libre',assets:example,roles:[{id:'architecte',nom:'Architecte'}],targets:[],style:'Style livre jeunesse',style_installed:false,counts:{total:304,candidats:0,publies:0,maitres:0,variantes:0,poses:304,maitres_approuves:0}};
let latestPayload=null;
const docs={getElementById:elem,createElement:tag=>{let x=new E();x.tagName=tag;return x;},querySelector:q=>({content:'session', textContent:'',}),querySelectorAll:()=>[]};
const env={document:docs, Option:class{},confirm:()=>true,setTimeout,console,fetch:async(url,{body}={})=>{
 const val=body?JSON.parse(body):{};latestPayload=val;
 return {ok:true,json:async()=>url.endsWith('redistribuer')?{changed:304,locked:0}:inventory};
}};
vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/personnages.js'),'utf8'),env);
(async()=>{
 await elem('avatar-load').listeners.click();
 assert.equal(latestPayload.mode,'libre');
 assert.equal(elem('avatar-counts').textContent.includes('304 illustrations libres'),true);
 assert.equal(elem('avatar-approve-master').hidden,true);
 assert.equal(elem('avatar-reroll').hidden,false);
 assert.equal(elem('avatar-role-index').children.length,1);
 assert.equal(elem('avatar-estimate').textContent.includes('sélectionne des images'),true);
 await elem('avatar-select-all').listeners.click();
 assert.match(elem('avatar-estimate').textContent,/sans référence/);
 assert.match(elem('avatar-estimate').textContent,/0,00/);
 elem('avatar-origine').value='asiatique';elem('avatar-origine').listeners.change();
 assert.equal(elem('avatar-selected').textContent,'1 image(s) sélectionnée(s).');
 await elem('avatar-reroll').listeners.click();
 assert.equal(latestPayload.mode,'libre');
 assert.equal(elem('avatar-selected').textContent,'0 image(s) sélectionnée(s).');
 console.log('OK V8 : mode libre par défaut, 304 tâches, filtres, coûts sans référence, validation maître masquée, tirage des variantes');
})().catch(err=>{console.error(err);process.exitCode=1});
