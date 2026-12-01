'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const s=fs.readFileSync(require('node:path').join(__dirname,'../web/personnages.js'),'utf8');
const begin=s.indexOf('  const modelPrice = {'), end=s.indexOf('  function estimate()',begin);
assert(begin>=0 && end>begin);
const quote=vm.runInNewContext(s.slice(begin,end)+'\n({totalQuote,engineFor})');
const assets=[
  ...Array.from({length:76},()=>({phase:'maitre',origine:'original'})),
  ...Array.from({length:304},()=>({phase:'variante',origine:'arabe',template_ready:true})),
  ...Array.from({length:2660},()=>({phase:'pose',origine:'arabe',master_ready:true}))
];
const result=quote.totalQuote(assets,'auto-4b','local',true);
assert.equal(result.master,76);assert.equal(result.variant,304);assert.equal(result.poses,2660);
assert.equal(result.detourage,0);
assert(Math.abs(result.generation-12.312)<1e-7,result.generation);
assert.equal(quote.engineFor(assets[0],'auto-4b'),'replicate-pro');
assert.equal(quote.engineFor(assets[76],'auto-4b'),'replicate-klein-4b');
console.log('OK : 76 maîtres Pro, 304 dérivés Klein, 2660 poses Klein = 12,312 USD; Rembg 0.');
