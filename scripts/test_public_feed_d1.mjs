// Explicitly invoked local-only integration test. Pass the installed official Miniflare module file.
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {validate,validatePublic} from '../services/macro-evening-feed/feed.mjs';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';
import {legacyResponse as projectLegacy} from '../services/macro-evening-feed/worker.mjs';
import worker from '../services/macro-evening-feed/worker.mjs';
import {example} from '../services/macro-evening-feed/fixtures.mjs';
import {checkValidation} from '../services/macro-evening-feed/sender-preflight.mjs';
const {Miniflare,convertV4MiniflareOptions}=await import(pathToFileURL(process.argv[2]).href);
const temporary=mkdtempSync(join(tmpdir(),'feed-local-d1-'));
const mf=new Miniflare(convertV4MiniflareOptions({modules:true,script:'export default {fetch(){return new Response("local only")}}',compatibilityDate:'2026-12-01',d1Databases:{FEED_DB:'synthetic-feed'},resourcePersistencePath:temporary,telemetry:{enabled:false},cf:false}));
try {
  const db=await mf.getD1Database('FEED_DB');
  await db.exec(readFileSync(new URL('../services/macro-evening-feed/schema.sql',import.meta.url),'utf8').replace(/^--.*$/gm,'').replace(/\r?\n/g,' '));
  const pair=await crypto.subtle.generateKey('Ed25519',true,['sign','verify']);
  const env={FEED_DB:db,FEED_PUBLIC_KEY:Buffer.from(await crypto.subtle.exportKey('raw',pair.publicKey)).toString('base64')};
  const jobs=[];
  const context={waitUntil(p){jobs.push(p);}};
  const drained=()=>Promise.all(jobs.splice(0));
  async function post(p,path='/v1/ingest',signedPath=path,age=0) {
    const raw=JSON.stringify(p), t=String(Math.floor(Date.now()/1000)-age);
    const sig=Buffer.from(await crypto.subtle.sign('Ed25519',pair.privateKey,Buffer.from(`macro-evening-feed:v1\nPOST\n${signedPath}\n${t}\n${raw}`))).toString('base64');
    return worker.fetch(new Request('http://local.test'+path,{method:'POST',body:raw,headers:{'Content-Type':'application/json','X-Feed-Timestamp':t,'X-Feed-Signature':sig}}),env,context);
  }
  const v1={schema_version:1,cutoff_kst:'2026-12-17T16:30:00+09:00',x:{status:'ok',items:[]},foreign_press:{status:'partial',items:[]}};
  assert.equal((await post(v1)).status,200);
  const v2=example();v2.cutoff_kst='2026-12-26T16:30:00+09:00';const candidate=v2.x.items[0];candidate.item.published_kst='2026-12-26T15:00:00+09:00';candidate.evidence_published_kst='2026-12-26T14:00:00+09:00';candidate.item.url='https://x.com/Reuters/status/'+((BigInt(Date.parse(candidate.item.published_kst))-1288834974657n)<<22n);assert.equal((await post(v2)).status,200);
  const get=async()=>{const r=await worker.fetch(new Request('http://local.test/v1/public/latest?history=1'),env);assert.equal(r.status,200);return r.json();};
  let result=await get();assert.equal(result.latest.schema_version,2);assert.equal(result.history[0].schema_version,1);
  // In-memory signed requests only. No production origin, signing key or real data.
  const route='/v1/validate';
  const before=JSON.stringify(result);
  const editions=()=>db.prepare('SELECT cutoff,payload,received_at FROM editions ORDER BY cutoff').all();
  const saved=JSON.stringify((await editions()).results);
  const valid=example(),timing=example(),badSource=example(),badCounts=example();
  timing.x.items[0].item.published_kst='2026-12-27T15:00:01+09:00';
  badSource.x.status='failed';
  badCounts.x.aggregate.held=1;
  assert.equal((await post(valid,route,'/v1/ingest')).status,401);
  assert.equal((await post(valid,route,route,360)).status,401);
  assert.equal((await post({...valid,unexpected:true},route)).status,422);
  assert.equal((await post(v1,route)).status,200);
  assert.equal(jobs.length,0);
  assert.equal((await db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE name LIKE 'v2_validation_%'").first()).n,0);
  const samples=[valid,timing,badSource,badCounts];
  const responses=await Promise.all(samples.map(p=>post(p,route)));
  for(const [index,r] of responses.entries()) {
    assert.equal(r.status,200);
    const raw=JSON.stringify(samples[index]),reply=await r.json();
    assert.equal(JSON.stringify(reply),JSON.stringify({state:'validated_only',result:validate(raw)}));
    if (!index) assert.equal(new TextDecoder().decode(checkValidation(raw,200,reply)),raw);
    else assert.throws(()=>checkValidation(raw,200,reply),/validation_rejected/);
  }
  assert.equal(jobs.length,4);await drained();
  const readPrivate=async()=> (await db.prepare('SELECT * FROM v2_validation_recent').all()).results;
  const privateRows=await readPrivate();
  assert.equal(privateRows.length,4);
  assert.deepEqual(privateRows.map(r=>r.x_1 ?? '').sort(),['','aggregate.aggregate','editorial.post_time','source.source']);
  assert.equal(privateRows.find(r=>r.x_1===null).x_passed,1);
  assert.equal(privateRows.find(r=>r.x_1==='editorial.post_time').x_rejected,1);
  assert.equal(privateRows.find(r=>r.x_1==='source.source').x_rejected,null);
  assert.equal(privateRows.find(r=>r.x_1==='aggregate.aggregate').x_passed,null);
  assert.doesNotMatch(JSON.stringify(privateRows),/synthetic|https|Reuters|claim|signature|author|evidence_url/i);
  assert.equal(JSON.stringify(await get()),before);
  assert.equal(JSON.stringify((await editions()).results),saved);
  await db.prepare('UPDATE v2_validation_events SET received_minute=unixepoch()/60-1440').run();
  assert.equal((await readPrivate()).length,0);
  assert.equal((await post(timing,route)).status,200);await drained();
  assert.equal((await db.prepare('SELECT count(*) n FROM v2_validation_events').first()).n,1);
  assert.equal(JSON.stringify(await get()),before);
  const original=JSON.parse((await db.prepare('SELECT payload FROM editions WHERE cutoff=?').bind(v2.cutoff_kst).first()).payload), ledger=[];
  for (const action of ['replace','withdraw','restore','withdraw-again']) {
    const replacement=structuredClone(v2.x.items[0]);replacement.item.evidence='로컬 에뮬레이터 합성 정정';
    const change={id:'local-'+action,sequence:ledger.length+1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:action.startsWith('withdraw')?'withdraw':'replace',replacement:action.startsWith('withdraw')?null:replacement,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'factual'};
    const paths=['edition.json','ledger.json','change.json',action+'.sql'].map(p=>join(temporary,p));
    [original,ledger,change].forEach((v,i)=>writeFileSync(paths[i],JSON.stringify(v)));
    const prepared=spawnSync(process.execPath,[fileURLToPath(new URL('../services/macro-evening-feed/admin-correction.mjs',import.meta.url)),...paths],{encoding:'utf8'});
    assert.equal(prepared.status,0,prepared.stderr);
    const sql=readFileSync(paths[3],'utf8').replace(/CREATE TRIGGER[\s\S]*?END;/,s=>s.replace(/\r?\n/g,' '));await db.exec(sql);
    await assert.rejects(db.exec(sql));
    ledger.push(JSON.parse((await db.prepare('SELECT payload FROM corrections WHERE sequence=?').bind(change.sequence).first()).payload));
    result=await get();assert.equal(result.latest.x.items.length,action.startsWith('withdraw')?0:1);
    if(!action.startsWith('withdraw'))assert.equal(result.latest.x.items[0].evidence,replacement.item.evidence);
    assert.equal((await post(v2)).status,200);
  }
  result=await get();assert.equal(result.last_good.x.items.length,0);
  const failed={...v1,cutoff_kst:'2026-12-27T16:30:00+09:00'};failed.x={status:'failed',items:[]};assert.equal((await post({...failed,cutoff_kst:v2.cutoff_kst})).status,409);assert.equal((await post(failed)).status,200);const failedView=await get();assert.equal(failedView.latest.x.status,'failed');assert.equal(failedView.last_good.x.items.length,0);assert.equal(failedView.history.find(e=>e.cutoff_kst===v2.cutoff_kst).x.items.length,0);
  assert.equal((await post(v1)).status,200);
  await assert.rejects(db.prepare('INSERT INTO corrections(sequence,id,payload) VALUES(6,?,?)').bind('out-of-order','{}').run());
  assert.equal((await db.prepare('SELECT count(*) n FROM corrections').first()).n,4);
  // Multilingual immutable history exceeding the old 64 KiB reader budget.
  for(let day=18;day<=25;day++) {
    const p=example(),date='2026-12-'+day;p.cutoff_kst=date+'T16:30:00+09:00';
    p.x.items=Array.from({length:3},(_,i)=>{const c=example().x.items[0];c.item.published_kst=date+'T15:00:00+09:00';c.item.event_date=date;c.evidence_published_kst=date+'T14:00:00+09:00';c.data_date=date;c.claim_id='claim-'+i;c.item.url='https://x.com/Reuters/status/'+(((BigInt(Date.parse(c.item.published_kst))-1288834974657n)<<22n)+BigInt(i));c.item.title='합성 제목 '+i;c.item.claim='한'.repeat(590)+i;c.item.evidence='日'.repeat(600);c.item.question='질'.repeat(300);c.locator='질'.repeat(300);return c;});
    p.x.aggregate={queried:3,reviewed:3,adopted:3,held:0,reasons:{content:0,access:0,source:0,timing:0,duplicate:0,format:0},verified:true};
    assert.equal((await post(p)).status,200);
  }
  const expanded=await get();const expandedBytes=Buffer.byteLength(JSON.stringify(expanded));assert.ok(expandedBytes>65536);validatePublic(expanded.latest);for(const e of expanded.history)validatePublic(e);
  const large=expanded.history.find(e=>e.x.items.length===3);const largeLegacy=projectLegacy({latest:large,last_good:{x:{schema_version:2,cutoff_kst:large.cutoff_kst,...large.x},foreign_press:null}});assert.ok(Buffer.byteLength(JSON.stringify(largeLegacy))<=65536);assert.equal(largeLegacy.latest.x.items.length,3);
  // Owner correction collision rejected before any local D1 ledger append.
  const largeOriginal=JSON.parse((await db.prepare('SELECT payload FROM editions WHERE cutoff=?').bind(large.cutoff_kst).first()).payload);
  const toCandidate=i=>({item:Object.fromEntries(Object.entries(i).filter(([k])=>k!=='editorial')),...i.editorial});
  const colliding=toCandidate(largeOriginal.x.items[0]);colliding.item.claim=largeOriginal.x.items[1].claim;
  const rawChange={id:'d1-collision',sequence:ledger.length+1,target_cutoff:large.cutoff_kst,source:'x',url:colliding.item.url,action:'replace',replacement:colliding,recorded_kst:'2026-12-27T17:01:00+09:00',reason:'duplicate'};
  const paths=['large-original.json','full-ledger.json','collision.json','collision.sql'].map(p=>join(temporary,p));
  [largeOriginal,ledger,rawChange].forEach((v,i)=>writeFileSync(paths[i],JSON.stringify(v)));
  const refused=spawnSync(process.execPath,[fileURLToPath(new URL('../services/macro-evening-feed/admin-correction.mjs',import.meta.url)),...paths],{encoding:'utf8'});assert.notEqual(refused.status,0);assert.equal((await db.prepare('SELECT count(*) n FROM corrections').first()).n,4);
  const revised=toCandidate(largeOriginal.x.items[0]);revised.item.evidence='합성 근거를 정정했습니다.';
  writeFileSync(paths[2],JSON.stringify({...rawChange,id:'d1-valid-replacement',replacement:revised,reason:'factual'}));
  const prepared=spawnSync(process.execPath,[fileURLToPath(new URL('../services/macro-evening-feed/admin-correction.mjs',import.meta.url)),...paths],{encoding:'utf8'});assert.equal(prepared.status,0,prepared.stderr);
  await db.exec(readFileSync(paths[3],'utf8').replace(/CREATE TRIGGER[\s\S]*?END;/,s=>s.replace(/\r?\n/g,' ')));
  const after=await get();assert.equal(after.history.find(e=>e.cutoff_kst===large.cutoff_kst).x.items[0].evidence,revised.item.evidence);assert.equal(after.latest.x.items.length,0);assert.equal(after.last_good.x.items.length,0);
  const legacyResponse=await worker.fetch(new Request('http://local.test/v1/public/latest'),env);assert.equal(legacyResponse.status,200);const legacy=await legacyResponse.json();const legacyBytes=Buffer.byteLength(JSON.stringify(legacy));assert.ok(legacyBytes<=65536);assert.equal(legacy.latest.x.items.length,0);assert.equal(legacy.latest.x.status,'failed');assert.equal(legacy.last_good.x.corrections[0].action,'withdraw');
  // Execute the actual pre-upgrade readFeed (including byte stream limit), not a reimplementation.
  const oldSource=execFileSync('git',['show','dcba143:site/evening_desk.js'],{encoding:'utf8'});
  const ctx=vm.createContext({URL,Date,Response,TextDecoder,Uint8Array,AbortSignal,fetch:async()=>Response.json(legacy),byId:()=>null});
  vm.runInContext('let feed={cutoff_kst:"2000-01-01T16:30:00+09:00"},lastGood={},feedState="",nextFeedRead=0;'+oldSource.slice(oldSource.indexOf('  const feedHosts'),oldSource.indexOf('  function publicStatus(')),ctx);
  await vm.runInContext('readFeed()',ctx);assert.equal(vm.runInContext('feed.schema_version',ctx),1);assert.equal(vm.runInContext('feed.x.items.length',ctx),0);assert.equal(vm.runInContext('feedState',ctx),'클라우드 수신 확인');
  ctx.fetch=async()=>Response.json(largeLegacy);await vm.runInContext('feed.cutoff_kst="2000-01-01T16:30:00+09:00";nextFeedRead=0;readFeed()',ctx);assert.equal(vm.runInContext('feed.x.items.length',ctx),3);
  console.log('Nonempty legacy bytes: '+Buffer.byteLength(JSON.stringify(largeLegacy)));
  console.log('Response bytes: legacy='+legacyBytes+' expanded='+expandedBytes);
  assert.equal(jobs.length,0);
  assert.equal((await readPrivate()).length,1);
  console.log('PASS: official local D1, signed v2 validation, auth isolation, concurrent writes, expiry and unchanged public editions');
  console.log('PASS: v1 history, v2 ingest, correction, withdrawal, SQL replay/order, latest/last-good and immutable retransmission');
} finally {await mf.dispose();rmSync(temporary,{recursive:true});}
