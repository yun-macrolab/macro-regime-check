import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {enqueueValidation} from './private-validation.mjs';
import {example,candidate} from './fixtures.mjs';
import {reviewResponse} from './worker.mjs';
import {checkValidation} from './sender-preflight.mjs';

const now=Date.parse('2026-12-27T18:00:00+09:00');
const query='SELECT * FROM v2_validation_recent';
const normal=()=>[
  {kind:'x',input:1,passed:1,rejected:0,issues:[]},
  {kind:'foreign_press',input:0,passed:0,rejected:0,issues:[]}
];
function localStore(t) {
  const sqlite=new DatabaseSync(':memory:');
  t.after(()=>sqlite.close());
  const db={
    prepare(sql) {
      return {sql,args:[],bind(...args){this.args=args;return this;}};
    },
    async batch(statements) {
      sqlite.exec('BEGIN');
      try {
        for (const {sql,args} of statements) sqlite.prepare(sql).run(...args);
        sqlite.exec('COMMIT');
      } catch (error) { sqlite.exec('ROLLBACK');throw error; }
    }
  };
  const jobs=[];
  const context={waitUntil:p=>jobs.push(p)};
  const store=summary=>enqueueValidation(summary,db,context);
  const flush=async()=>{await Promise.all(jobs.splice(0));};
  return {sqlite,db,jobs,context,store,flush};
}
test('the private row contains only bounded columns, fixed markers and server minutes',async t=>{
  const {sqlite,store,flush}=localStore(t);
  const p=example(),bad=candidate();
  bad.item.published_kst='2026-12-27T15:00:01+09:00';
  bad.item.title='synthetic-untrusted-input';
  const invalid=candidate();invalid.item.evidence_url='synthetic-invalid-url';
  p.x={status:'partial',items:[candidate(),bad,invalid],aggregate:null};
  p.foreign_press={status:'ok',items:[],aggregate:null};
  const raw=JSON.stringify(p),bytes=new TextEncoder().encode(raw);
  const response=reviewResponse(bytes,store,now);
  assert.equal(response.status,200);
  const body=await response.text();
  assert.equal(body,await reviewResponse(bytes,undefined,now).text());
  assert.throws(()=>checkValidation(raw,200,JSON.parse(body),now),/validation_rejected/);
  await flush();
  const row=sqlite.prepare(query).get();
  assert.match(row.minute_kst,/^\d{4}-\d\d-\d\d \d\d:\d\d$/);
  const {minute_kst,...data}=row;
  assert.deepEqual(data,{x_input:3,x_passed:1,x_rejected:2,x_1:null,
    x_2:'editorial.post_time',x_3:'editorial.unknown',press_input:0,press_passed:null,
    press_rejected:null,press_1:'aggregate.aggregate_required'});
  const persisted=sqlite.prepare('SELECT * FROM v2_validation_events').get();
  assert.equal(Object.keys(persisted).length,11);
  assert.doesNotMatch(JSON.stringify(persisted),/synthetic|https|Reuters|url|stack|title|claim|secret|message/i);
  assert.throws(()=>sqlite.exec("UPDATE v2_validation_events SET x_1='synthetic-value'"));
  assert.throws(()=>sqlite.exec('UPDATE v2_validation_events SET press_input=2'));
});
test('malformed or untrusted diagnostic values are never bound to SQL',async t=>{
  const {sqlite,store,flush,jobs}=localStore(t);
  for (const change of [
    x=>x.kind='other',x=>x.input='1',x=>x.input=4,x=>x.passed=-1,x=>x.rejected=NaN,
    x=>x.issues=[{stage:'item',index:0,code:'link'}],
    x=>{x.passed=0;x.rejected=1;x.issues=[{stage:'item',index:1,code:'link'}];},
    x=>{x.passed=0;x.rejected=1;x.issues=[{stage:'item',index:0,code:'synthetic-value'}];},
    x=>{x.passed=0;x.rejected=1;x.issues=[{stage:'untrusted',index:0,code:'unknown'}];},
    x=>{x.passed=null;x.rejected=null;x.issues=[{stage:'source',index:null,code:'source'}];},
    x=>{x.input=2;x.passed=0;x.rejected=2;x.issues=Array(2).fill({stage:'item',index:0,code:'link'});}
  ]) {
    const report=normal();change(report[0]);store(report);
    assert.equal(jobs.length,0);
  }
  const clean=normal();
  clean[0].extra='synthetic-untrusted-input';store(clean);await flush();
  assert.doesNotMatch(JSON.stringify(sqlite.prepare(query).all()),/synthetic/);
});
test('idle view hides expired minutes and the next event prunes only the private table',async t=>{
  const {sqlite,store,flush}=localStore(t);
  sqlite.exec('CREATE TABLE editions (n INTEGER); INSERT INTO editions VALUES(7); CREATE TABLE corrections (n INTEGER); INSERT INTO corrections VALUES(8)');
  store(normal());store(normal());await flush();
  sqlite.exec('UPDATE v2_validation_events SET received_minute=unixepoch()/60-1440 WHERE rowid=1');
  assert.equal(sqlite.prepare(query).all().length,1);
  assert.equal(sqlite.prepare('SELECT count(*) n FROM v2_validation_events').get().n,2);
  store(normal());await flush();
  assert.equal(sqlite.prepare('SELECT count(*) n FROM v2_validation_events WHERE rowid=1').get().n,0);
  assert.equal(sqlite.prepare(query).all().length,2);
  for(let i=0;i<70;i++) store(normal());
  await flush();
  assert.equal(sqlite.prepare('SELECT count(*) n FROM v2_validation_events').get().n,64);
  assert.equal(sqlite.prepare('SELECT n FROM editions').get().n,7);
  assert.equal(sqlite.prepare('SELECT n FROM corrections').get().n,8);
});
test('collector errors, rejected tasks and unresolved writes cannot change the verdict',async t=>{
  const {db,context,flush}=localStore(t);
  const broken={prepare(){throw Error('synthetic failure');}};
  const reject={...db,batch:async()=>{throw Error('synthetic failure');}};
  const blocked={...db,batch:()=>new Promise(()=>{})};
  for (const mutate of [()=>{},p=>p.x.items[0].review.content_pass=false,p=>p.x.aggregate.held=1]) {
    const p=example();mutate(p);
    const raw=JSON.stringify(p),bytes=new TextEncoder().encode(raw);
    const expected=await reviewResponse(bytes,undefined,now).text();
    for(const [binding,ctx] of [[broken,context],[reject,context],[db,undefined],
      [broken,{waitUntil(){throw Error('synthetic');}}],[blocked,{waitUntil(){}}]]) {
      const response=reviewResponse(bytes,s=>enqueueValidation(s,binding,ctx),now);
      assert.equal(response.status,200);
      assert.equal(await response.text(),expected);
      if (JSON.parse(expected).result.x.rejected_count) {
        assert.throws(()=>checkValidation(raw,200,JSON.parse(expected),now),/validation_rejected/);
      }
    }
    await flush();
  }
});
test('failure midway through a batch cannot partially replace previous diagnostics',async t=>{
  const {sqlite,store,flush}=localStore(t);
  store(normal());await flush();
  sqlite.exec("CREATE TRIGGER fail_prune BEFORE DELETE ON v2_validation_events BEGIN SELECT RAISE(ABORT,'test'); END");
  sqlite.exec('UPDATE v2_validation_events SET received_minute=0');
  store(normal());await flush();
  assert.equal(sqlite.prepare(query).all().length,0);
  assert.equal(sqlite.prepare('SELECT count(*) n FROM v2_validation_events').get().n,1);
});
