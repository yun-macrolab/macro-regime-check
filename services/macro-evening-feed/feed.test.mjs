import test from 'node:test';
import assert from 'node:assert/strict';
import {validate,authenticate} from './feed.mjs';
import worker from './worker.mjs';
import {correction} from './corrections.mjs';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
const now=Date.parse('2026-12-27T18:00:00+09:00');
const empty=()=>({schema_version:1,cutoff_kst:'2026-12-27T16:30:00+09:00',x:{status:'ok',items:[]},foreign_press:{status:'partial',items:[]}});
const entry=()=>({title:'Synthetic test only',source:'Reuters',url:'https://x.com/Reuters/status/123',published_kst:'2026-12-27T15:00:00+09:00',event_date:'2026-12-26',claim:'Test claim',evidence:'Test evidence',evidence_url:'https://www.federalreserve.gov/newsevents/test.htm',question:'Test question?'});
const run=value=>validate(JSON.stringify(value),now);
test('normal zero differs from partial zero and failure',()=>{
  const v=run(empty()); assert.equal(v.x.status,'ok'); assert.equal(v.foreign_press.status,'partial');
  const p=empty();p.x.status='failed';assert.equal(run(p).x.status,'failed');
});
test('strict envelope and size',()=>{
  for(const modify of [p=>p.schema_version='1',p=>p.private='excluded',p=>p.cutoff_kst='2026-12-28T16:30:00+09:00',p=>p.cutoff_kst='2026-02-30T16:30:00+09:00',p=>p.cutoff_kst='2026-12-27T07:30:00Z']) {
    const p=empty();modify(p);assert.throws(()=>run(p));
  }
  assert.throws(()=>validate(' '.repeat(32769),now));
});
test('source isolation, no rejected content survives',()=>{
  const p=empty();p.x.items=[entry()];p.foreign_press={status:'ok',items:[{...entry(),url:'https://unlisted.example/news'}]};
  const v=run(p);assert.equal(v.x.items.length,1);assert.equal(v.foreign_press.status,'partial');
  assert.equal(v.foreign_press.rejected_count,1);assert.ok(!JSON.stringify(v).includes('unlisted'));
});
test('allowlist, originals, HTTPS, fields, text, dates and window',()=>{
  for (const changes of [
    {source:'unknown'}, {url:'https://x.com/unknown/status/123'}, {url:'https://x.com/Reuters/status/123?tracking=1'},
    {url:'https://x.com.evil.example/Reuters/status/123'}, {url:'http://x.com/Reuters/status/123'},
    {evidence_url:'https://www.federalreserve.gov/'}, {evidence_url:'https://www.federalreserve.gov/redirect/test'},
    {evidence_url:'https://www.federalreserve.gov@evil.example/a'}, {title:'<img>'}, {title:'x'.repeat(181)},
    {published_kst:'2026-12-26T16:30:00+09:00'}, {published_kst:'2026-12-27T16:30:01+09:00'},
    {event_date:'2026-02-30'}, {private:'not allowed'}
  ]) {
    const p=empty();p.x.items=[{...entry(),...changes}]; const v=run(p);
    assert.equal(v.x.items.length,0);assert.equal(v.x.status,'partial');assert.equal(v.foreign_press.status,'partial');
  }
  const p=empty();p.x.items=[{...entry(),source:'@reuters',published_kst:p.cutoff_kst}];assert.equal(run(p).x.items.length,1);
});
test('bounds, duplicate articles, independent malformed source',()=>{
  const p=empty();p.x.items=[entry(),entry()];assert.equal(run(p).x.rejected_count,1);
  p.x.items=Array(4).fill(entry());assert.equal(run(p).x.status,'failed');
  p.x=null;assert.equal(run(p).foreign_press.status,'partial');
});
test('signature binds raw bytes, time and endpoint; missing key is closed',async()=>{
  const pair=await crypto.subtle.generateKey('Ed25519',true,['sign','verify']);
  const publicKey=Buffer.from(await crypto.subtle.exportKey('raw',pair.publicKey)).toString('base64');
  const t=String(now/1000); const raw=new TextEncoder().encode(JSON.stringify(empty()));
  const prefix=`macro-evening-feed:v1\nPOST\n/v1/validate\n${t}\n`;
  const sig=Buffer.from(await crypto.subtle.sign('Ed25519',pair.privateKey,Buffer.concat([Buffer.from(prefix),raw]))).toString('base64');
  const request=new Request('https://example.test/v1/validate',{method:'POST',headers:{'X-Feed-Timestamp':t,'X-Feed-Signature':sig}});
  assert.equal(await authenticate(request,raw,publicKey,now),true);
  assert.equal(await authenticate(request,raw,publicKey,now+301000),false);
  assert.equal(await authenticate(request,raw,'',now),false);
  assert.equal(await authenticate(new Request('https://example.test/v1/ingest',request),raw,publicKey,now),false);
  assert.equal(await authenticate(request,new Uint8Array([...raw,32]),publicKey,now),false);
  const closed=await worker.fetch(new Request('https://example.test/v1/ingest',{method:'POST'}),{});
  assert.equal(closed.status,503);
});
test('persistent SQL: retry, conflict, reverse delivery, failure and last good date',async()=>{
  const db=new DatabaseSync(':memory:');db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'));
  const pair=await crypto.subtle.generateKey('Ed25519',true,['sign','verify']);
  const env={FEED_PUBLIC_KEY:Buffer.from(await crypto.subtle.exportKey('raw',pair.publicKey)).toString('base64'),FEED_DB:{
    prepare(sql) {
      const statement=db.prepare(sql);let args=[];
      return {bind(...values){args=values;return this;},async run(){return statement.run(...args);},async first(){return statement.get(...args)||null;},async all(){return {results:statement.all(...args)};}};
    }
  }};
  async function post(p,path='/v1/ingest') {
    const raw=JSON.stringify(p),t=String(Math.floor(Date.now()/1000));
    const signature=Buffer.from(await crypto.subtle.sign('Ed25519',pair.privateKey,Buffer.from(`macro-evening-feed:v1\nPOST\n${path}\n${t}\n${raw}`))).toString('base64');
    return worker.fetch(new Request('https://example.test'+path,{method:'POST',body:raw,headers:{'Content-Type':'application/json','X-Feed-Timestamp':t,'X-Feed-Signature':signature}}),env);
  }
  try {
    const initial=empty();initial.cutoff_kst='2020-01-02T16:30:00+09:00';
    initial.x.items=[{...entry(),published_kst:'2020-01-02T15:00:00+09:00',event_date:'2020-01-01'}];
    assert.equal((await post(initial,'/v1/validate')).status,200);
    assert.equal(db.prepare('SELECT count(*) n FROM editions').get().n,0);
    assert.equal((await post(initial)).status,200);
    assert.equal((await post(initial)).status,200);
    assert.equal(db.prepare('SELECT count(*) n FROM editions').get().n,1);
    const conflict=structuredClone(initial);conflict.x.status='failed';assert.equal((await post(conflict)).status,409);
    const older=structuredClone(initial);older.cutoff_kst='2020-01-01T16:30:00+09:00';await post(older);
    const failed=structuredClone(initial);failed.cutoff_kst='2020-01-03T16:30:00+09:00';failed.x.status='failed';await post(failed);
    const result=await (await worker.fetch(new Request('https://example.test/v1/public/latest?history=1'),env)).json();
    assert.equal(result.latest.cutoff_kst,failed.cutoff_kst);assert.equal(result.latest.x.status,'failed');
    assert.equal(result.last_good.x.cutoff_kst,initial.cutoff_kst);assert.equal(result.last_good.foreign_press,null);
    db.exec('CREATE TABLE corrections (sequence INTEGER PRIMARY KEY,id TEXT UNIQUE,payload TEXT NOT NULL)');
    const change=correction({id:'test-withdraw',sequence:1,target_cutoff:initial.cutoff_kst,source:'x',url:initial.x.items[0].url,action:'withdraw',replacement:null,recorded_kst:'2020-01-03T18:00:00+09:00',reason:'factual'},validate(JSON.stringify(initial)),1);
    db.prepare('INSERT INTO corrections VALUES(?,?,?)').run(1,change.id,JSON.stringify(change));
    assert.equal((await post(initial)).status,200);
    const masked=await (await worker.fetch(new Request('https://example.test/v1/public/latest?history=1'),env)).json();
    assert.equal(masked.last_good.x.items.length,0);
    assert.equal(masked.last_good.x.corrections[0].action,'withdraw');
    assert.equal(masked.history.find(e=>e.cutoff_kst===initial.cutoff_kst).x.items.length,0);
    assert.equal(JSON.parse(db.prepare('SELECT payload FROM editions WHERE cutoff=?').get(initial.cutoff_kst).payload).x.items.length,1);
  } finally {db.close();}
});
