import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {spawnSync} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import vm from 'node:vm';
import {validate} from './feed.mjs';
import {correction,overlay} from './corrections.mjs';
const now=Date.parse('2026-12-27T18:00:00+09:00');
import {candidate,example,counts} from './fixtures.mjs';
const run=p=>validate(JSON.stringify(p),now);
const script=readFileSync(new URL('../../site/evening_desk.js',import.meta.url),'utf8');
const context=vm.createContext({URL,TextEncoder,Date,structuredClone});
vm.runInContext(script.split('// END GENERATED PUBLIC CONTRACT')[0],context);
test('same generated browser and receiver contract, including rejected cases',()=>{
  for (const mutate of [p=>{},p=>p.x.items[0].review.content_pass=false,p=>p.x.items[0].item.evidence_url+='?track=1',p=>p.x.aggregate.held=1]) {
    const p=example();mutate(p);
    assert.deepEqual(JSON.parse(JSON.stringify(context.EveningFeedContract.validate(JSON.stringify(p),now))),run(p));
  }
});
test('v2 rejects unknown, late, moving, relay, uncertain and private fields',()=>{
  for (const mutate of [
    c=>c.review.score=8,c=>c.review.method='human',c=>c.review.publication_pass=false,
    c=>c.evidence_published_kst='2026-12-27T16:30:01+09:00',c=>c.evidence_published_kst=null,
    c=>c.data_date='2026-02-30',c=>c.phase='before_release',c=>c.contribution='relay',c=>c.contribution='forecast',
    c=>c.item.evidence_url='https://markets.newyorkfed.org/api/rates/secured/sofr/last/10.json',
    c=>c.item.evidence_url+='?filter=x',c=>c.item.evidence_url+='#page=1',c=>c.followup_of='2026-12-27',
    c=>c.access='headline_only',c=>c.item.private_notes='never exposed',
    c=>c.item.url='https://x.com/Reuters/status/123',c=>c.item.published_kst='2026-12-27T15:00:01+09:00'
  ]) {const p=example();mutate(p.x.items[0]);const out=run(p);assert.equal(out.x.items.length,0);assert.equal(out.x.status,'partial');assert.ok(!JSON.stringify(out).includes('never exposed'));}
});
test('source aggregates are explicit, balanced, independent and optional only for non-ok',()=>{
  const p=example(); p.x.items=[];p.x.aggregate=counts(0);assert.equal(run(p).x.status,'ok');
  p.x.aggregate=null;assert.equal(run(p).x.status,'failed');
  p.x.status='partial';assert.equal(run(p).x.status,'partial');
  p.x.status='failed';assert.equal(run(p).x.status,'failed');
  p.x.aggregate={...counts(0),queried:-1};assert.equal(run(p).x.status,'failed');
  assert.equal(run(p).foreign_press.status,'partial');
});
test('same evidence and claim cannot multiply through URLs or claim identifiers',()=>{
  const p=example(), other=candidate();other.item.url=other.item.url.replace(/\d+$/,s=>(BigInt(s)+1n).toString());other.claim_id='different-id';
  p.x.items.push(other);p.x.aggregate=counts(2);
  const out=run(p).x;assert.equal(out.items.length,1);assert.equal(out.rejected_count,1);assert.equal(out.aggregate.adopted,1);assert.equal(out.aggregate.reasons.format,1);
});
test('unread press remains title only with separate official evidence',()=>{
  const p=example(),c=candidate();c.claim_id='separate-press-explanation';c.item.url='https://www.reuters.com/world/synthetic-2026-12-27/';c.access='headline_only';c.item.claim='원문 미열람 — 공개 제목과 링크만 제공합니다.';
  p.foreign_press={status:'partial',items:[c],aggregate:counts(1)};
  assert.equal(run(p).foreign_press.items.length,1);
  c.item.claim='Invented article summary';assert.equal(run(p).foreign_press.items.length,0);
});
test('late evidence follows a later cutoff without rewriting the original event',()=>{
  const p=example();p.x.items[0].followup_of='2026-12-26';assert.equal(run(p).x.items[0].editorial.followup_of,'2026-12-26');
});
test('withdrawals mask immutable editions everywhere and replay cannot revive them',()=>{
  const original=run(example());
  const raw={id:'synthetic-withdrawal',sequence:1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:'withdraw',replacement:null,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'factual'};
  const change=correction(raw,original,1,now);
  for (const edition of [original,structuredClone(original),run(example())]) {
    const masked=overlay(edition,[change]);assert.equal(masked.x.items.length,0);assert.equal(masked.x.corrections[0].action,'withdraw');assert.equal(masked.x.aggregate.adopted,1);
  }
  assert.equal(original.x.items.length,1);
  assert.throws(()=>correction({...raw,sequence:2},original,1,now));
  assert.throws(()=>overlay(original,[change,change]));
  assert.throws(()=>correction({...raw,source:'telegram'},original,1,now));
  const replacement=candidate();replacement.item.evidence='Corrected synthetic evidence';
  const fixed=correction({...raw,id:'synthetic-fix',sequence:2,action:'replace',replacement},original,2,now,[change]);
  assert.equal(overlay(original,[change,fixed]).x.items[0].evidence,replacement.item.evidence);
});
test('offline administrator SQL is guarded, append-only and rejects replay',()=>{
  const directory=mkdtempSync(join(tmpdir(),'public-feed-correction-'));
  const db=new DatabaseSync(':memory:');
  try {
    const original=run(example());
    const change={id:'sql-test',sequence:1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:'withdraw',replacement:null,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'factual'};
    const paths=['edition.json','ledger.json','change.json','correction.sql'].map(n=>join(directory,n));
    for (const [i,value] of [original,[],change].entries()) writeFileSync(paths[i],JSON.stringify(value));
    const result=spawnSync(process.execPath,[new URL('./admin-correction.mjs',import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,'$1'),...paths],{encoding:'utf8'});
    assert.equal(result.status,0,result.stderr);
    const sql=readFileSync(paths[3],'utf8');db.exec(sql);
    assert.equal(db.prepare('SELECT count(*) n FROM corrections').get().n,1);
    assert.throws(()=>db.exec(sql));
    assert.equal(db.prepare('SELECT count(*) n FROM corrections').get().n,1);
  } finally {
    db.close();
    assert.ok(resolve(directory).startsWith(resolve(tmpdir())+requireSeparator()));
    rmSync(directory,{recursive:true});
  }
});
function requireSeparator(){return process.platform==='win32'?'\\':'/';}

test('fixed evidence boundaries, future events, KST and cross-source deduplication',()=>{
  for(const segment of ['latest','last','current','latest.json','last/10.json','current/']) {
    const p=example();p.x.items[0].item.evidence_url='https://www.federalreserve.gov/releases/h41/'+segment;
    assert.equal(run(p).x.rejected_count,1);
    assert.equal(context.EveningFeedContract.validate(JSON.stringify(p),now).x.rejected_count,1);
  }
  for(const segment of ['20261224/','latest-research/20261224/','lastyear/20261224/']) {
    const p=example();p.x.items[0].item.evidence_url='https://www.federalreserve.gov/releases/h41/'+segment;assert.equal(run(p).x.rejected_count,0);
  }
  const p=example();p.x.items[0].item.event_date='2026-12-28';assert.equal(run(p).x.rejected_count,1);
  p.x.items[0].item.event_date='2026-12-27';assert.equal(run(p).x.rejected_count,0);
  p.x.items[0].item.published_kst='2026-12-27T00:00:00+09:00';
  p.x.items[0].item.url='https://x.com/Reuters/status/'+((BigInt(Date.parse(p.x.items[0].item.published_kst))-1288834974657n)<<22n);
  p.x.items[0].phase='before_release';assert.equal(run(p).x.rejected_count,0);
  const q=example(), press=candidate();press.item.url='https://www.reuters.com/world/synthetic/';
  q.foreign_press={status:'ok',items:[press],aggregate:counts(1)};
  assert.equal(run(q).foreign_press.rejected_count,1);assert.equal(run(q).x.status,'ok');
  press.claim_id='separate';press.item.claim='같은 사건의 다른 해석';press.contribution='different_interpretation';
  assert.equal(run(q).foreign_press.items.length,1);
});

test('replacement validates whole edition including prior ledger and cross-channel conflicts',()=>{
  const wire=example(),second=candidate();second.item.url=second.item.url.replace(/\d+$/,s=>(BigInt(s)+1n).toString());second.claim_id='other';second.item.claim='독립된 주장';wire.x.items.push(second);wire.x.aggregate=counts(2);
  const original=run(wire),replace=candidate();replace.item.claim=second.item.claim;
  const raw={id:'collision',sequence:1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:'replace',replacement:replace,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'duplicate'};
  assert.throws(()=>correction(raw,original,1,now));
  replace.item.claim='정상 교체';const change=correction(raw,original,1,now);assert.equal(overlay(original,[change]).x.items.length,2);
  wire.foreign_press={status:'ok',items:[{...candidate(),claim_id:'press',item:{...candidate().item,url:'https://www.reuters.com/world/synthetic/',claim:'외신 별도 주장'}}],aggregate:counts(1)};
  const cross=run(wire);replace.item.claim='외신 별도 주장';assert.throws(()=>correction(raw,cross,1,now));
});

test('sender preflight requires exact validated result and zero rejections',async()=>{
  const {checkValidation}=await import('./sender-preflight.mjs');const raw=JSON.stringify(example()),good={state:'validated_only',result:run(example())};
  assert.equal(new TextDecoder().decode(checkValidation(raw,200,good,now)),raw);
  assert.throws(()=>checkValidation(raw,202,good,now));
  for(const mutate of [r=>r.state='stored',r=>r.result.x.status='partial',r=>r.result.x.aggregate.queried++,r=>r.result.foreign_press.rejected_count=1,r=>r.result.cutoff_kst='2026-12-26T16:30:00+09:00']) {const bad=structuredClone(good);mutate(bad);assert.throws(()=>checkValidation(raw,200,bad,now));}
});

test('replacement rejects full UTF-8 edition overflow and accepts prior rejection aggregates',()=>{
  const p=example();p.x.aggregate={...counts(1),queried:3,reviewed:3,held:2,reasons:{content:0,access:0,source:0,timing:0,duplicate:0,format:2}};
  const original=run(p);original.x.rejected_count=2;
  const change={id:'sized',sequence:1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:'replace',replacement:candidate(),recorded_kst:'2026-12-27T17:00:00+09:00',reason:'factual'};
  assert.equal(correction(change,original,1,now).replacement.url,change.url);
  const many=example();many.x.items=Array.from({length:3},(_,i)=>{const c=candidate();c.claim_id=('size-'+i).padEnd(80,'a');c.event_id='event'.padEnd(80,'a');c.item.url=c.item.url.replace(/\d+$/,s=>(BigInt(s)+BigInt(i)).toString());c.item.claim='한'.repeat(590)+i;c.item.title='한'.repeat(180);c.item.question='한'.repeat(300);c.locator='한'.repeat(300);c.item.evidence_url='https://www.federalreserve.gov/releases/h41/20261224/'.padEnd(1024,'a');return c;});many.x.aggregate=counts(3);
  const press=structuredClone(many.x.items[0]);press.claim_id='size-press'.padEnd(80,'a');press.item.source='한'.repeat(80);press.item.claim='日'.repeat(600);press.item.url='https://www.reuters.com/world/'.padEnd(1024,'a');many.foreign_press={status:'ok',items:[press],aggregate:counts(1)};
  let bounded;
  for(let n=100;n<=600;n++) {for(const c of [...many.x.items,...many.foreign_press.items])c.item.evidence='한'.repeat(n);try {const clean=run(many);if(Buffer.byteLength(JSON.stringify(clean))<=32768)bounded=clean;}catch {break;}}
  assert.ok(bounded);assert.ok(Buffer.byteLength(JSON.stringify(bounded))>32000);
  const item=bounded.x.items[0],replacement={item:Object.fromEntries(Object.entries(item).filter(([k])=>k!=='editorial')),...item.editorial};replacement.item.evidence='한'.repeat(600);
  assert.ok(correction({...change,target_cutoff:bounded.cutoff_kst,url:item.url,replacement},bounded,1,now));
  // Current per-field limits bound legitimate payloads below the cap; defend against oversized stored metadata as well.
  const oversized={...bounded,unexpected_metadata:'x'.repeat(1024)};
  assert.throws(()=>correction({...change,target_cutoff:bounded.cutoff_kst,url:item.url,replacement},oversized,1,now),/edition_size/);
});
