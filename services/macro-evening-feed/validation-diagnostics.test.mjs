// Entirely offline. Exercise the post-auth response builder directly.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {example,candidate,counts} from './fixtures.mjs';
import {validate} from './feed.mjs';
import {reviewResponse,createWorker} from './worker.mjs';
import {checkValidation} from './sender-preflight.mjs';

const now=Date.parse('2026-12-27T18:00:00+09:00');
const encode=value=>new TextEncoder().encode(value);
const blank={kind:'foreign_press',input:0,passed:0,rejected:0,issues:[]};
async function check(p) {
  const raw=JSON.stringify(p), bytes=encode(raw), records=[];
  const expected=validate(raw,now);
  const body=JSON.stringify({state:'validated_only',result:expected});
  for (const sink of [undefined,report=>{records.push(report);}]) {
    const response=reviewResponse(bytes,sink,now);
    assert.equal(response.status,200);
    assert.equal(await response.text(),body);
  }
  assert.equal(records.length,1);
  const preflight=()=>checkValidation(raw,200,JSON.parse(body),now);
  if (expected.x.rejected_count || expected.foreign_press.rejected_count) {
    assert.throws(preflight,/^Error: validation_rejected$/);
  } else assert.deepEqual(preflight(),bytes);
  return {report:records[0],clean:expected};
}
test('v2 normal and sender-declared failure have no phantom rejections',async()=>{
  const p=example();
  p.foreign_press.status='failed';
  const {report}=await check(p);
  assert.deepEqual(report,[{kind:'x',input:1,passed:1,rejected:0,issues:[]},blank]);
});
test('one sanitized first failure per item, including the inner v1 probe',async()=>{
  for (const [change,stage,code] of [
    [c=>c.item.published_kst='2026-12-27T15:00:01+09:00','editorial','post_time'],
    [c=>c.review.publication_pass=false,'editorial','review'],
    [c=>c.evidence_published_kst='2026-12-27T17:00:00+09:00','editorial','evidence'],
    [c=>c.item.evidence_url='https://www.federalreserve.gov/latest/','editorial','moving_evidence'],
    [c=>c.item.evidence_url+='?synthetic=1','item','link'],
    [c=>c.item.source='synthetic-mismatch','item','source'],
    [c=>c.item.question='','item','text'],
    [c=>c.item.extra='synthetic-private','item','fields'],
    [c=>c.item.evidence_url='synthetic-invalid-url','editorial','unknown']
  ]) {
    const p=example();change(p.x.items[0]);
    const {report,clean}=await check(p);
    assert.deepEqual(report,[{kind:'x',input:1,passed:0,rejected:1,issues:[{stage,index:0,code}]},blank]);
    assert.equal(clean.x.status,'partial');
    assert.equal(clean.x.aggregate.adopted,0);
    assert.equal(clean.x.aggregate.held,1);
    assert.equal(clean.x.aggregate.reasons.format,1);
  }
});
test('source and aggregate errors keep the public sentinel separate from item counts',async()=>{
  for(const [change,stage,code,input] of [
    [p=>p.x=null,'source','source',null],
    [p=>p.x.status='failed','source','source',null],
    [p=>p.x.items=Array(4).fill(candidate()),'source','source',null],
    [p=>p.x.aggregate=null,'aggregate','aggregate_required',1],
    [p=>p.x.aggregate.held=1,'aggregate','aggregate',1],
    [p=>p.x.aggregate.reasons.content=1,'aggregate','reasons',1]
  ]) {
    const p=example();change(p);
    const {report,clean}=await check(p);
    assert.deepEqual(clean.x,{status:'failed',items:[],rejected_count:1,aggregate:null});
    assert.deepEqual(report,[{kind:'x',input,passed:null,rejected:null,issues:[{stage,index:null,code}]},blank]);
  }
});
test('mixed channels preserve positions, duplicate precedence and null aggregates',async()=>{
  const p=example(), bad=candidate();
  bad.item.question='';
  p.x={status:'partial',items:[bad,candidate(),candidate()],aggregate:null};
  const press=candidate();press.item.url='https://www.reuters.com/world/synthetic/';
  p.foreign_press={status:'ok',items:[press],aggregate:counts(1)};
  const {report,clean}=await check(p);
  assert.equal(clean.x.aggregate,null);
  assert.deepEqual(report,[
    {kind:'x',input:3,passed:1,rejected:2,issues:[
      {stage:'item',index:0,code:'text'},{stage:'duplicate',index:2,code:'duplicate'}]},
    {kind:'foreign_press',input:1,passed:0,rejected:1,issues:[{stage:'duplicate',index:0,code:'duplicate'}]}
  ]);
});
test('source failures and item rejections stay independent across channels',async()=>{
  const p=example(), press=candidate();
  p.x.aggregate.reasons.access=1;
  press.item.url='https://www.reuters.com/world/synthetic/';
  press.item.published_kst='2026-12-26T16:30:00+09:00';
  press.phase='before_release';
  p.foreign_press={status:'ok',items:[press],aggregate:counts(1)};
  const {report}=await check(p);
  assert.deepEqual(report,[
    {kind:'x',input:1,passed:null,rejected:null,issues:[{stage:'aggregate',index:null,code:'reasons'}]},
    {kind:'foreign_press',input:1,passed:0,rejected:1,issues:[{stage:'item',index:0,code:'window'}]}
  ]);
});
test('diagnostics exclude successful and rejected input, URLs, IDs and exception details',async()=>{
  const p=example(), good=p.x.items[0], bad=candidate();
  good.item.claim='synthetic-private-claim';good.event_id='synthetic-private-id';
  bad.item.title='synthetic-private-title';bad.item.source='synthetic-private-author';
  bad.item.evidence_url='synthetic-private-invalid-url';
  p.x.items.push(bad);p.x.aggregate=counts(2);
  const {report}=await check(p);
  assert.deepEqual(report,[{kind:'x',input:2,passed:1,rejected:1,
    issues:[{stage:'editorial',index:1,code:'unknown'}]},blank]);
  assert.doesNotMatch(JSON.stringify(report),/synthetic|https|Reuters|2026|Error|stack|message/i);
});
test('throwing, rejecting or mutating sinks cannot affect output or sender stop',async()=>{
  const sinks=[
    ()=>{ throw Error('synthetic'); },
    async()=>{ throw Error('synthetic'); },
    report=>{report[0].issues.length=0;report[0].passed=999;report.length=0;},
    ()=>({get then(){throw Error('synthetic');}})
  ];
  for(const mutate of [()=>{},p=>p.x.items[0].review.content_pass=false,p=>p.x.aggregate.verified=false]) {
    const p=example();mutate(p);
    const raw=JSON.stringify(p), bytes=encode(raw);
    const before=await reviewResponse(bytes,undefined,now).text();
    for(const sink of sinks) {
      const response=reviewResponse(bytes,sink,now);
      assert.equal(response.status,200);
      assert.equal(await response.text(),before);
      const reply=JSON.parse(before), preflight=()=>checkValidation(raw,200,reply,now);
      if (reply.result.x.rejected_count) assert.throws(preflight,/validation_rejected/);
      else assert.deepEqual(preflight(),bytes);
    }
  }
});
test('invalid exports and v1 stay silent, HTTP 422 remains distinct',async()=>{
  let calls=0;const sink=()=>{calls++;};
  const v1={schema_version:1,cutoff_kst:example().cutoff_kst,x:{status:'ok',items:[]},foreign_press:{status:'partial',items:[]}};
  for(const bytes of [new Uint8Array([255]),encode('{'),encode('null'),encode('{}'),
    encode(JSON.stringify({...example(),extra:true})),encode(JSON.stringify({...example(),cutoff_kst:'2030-01-01T16:30:00+09:00'}))]) {
    const response=reviewResponse(bytes,sink,now);
    assert.equal(response.status,422);
    assert.equal(await response.text(),'{"error":"invalid_export"}');
  }
  const response=reviewResponse(encode(JSON.stringify(v1)),sink,now);
  assert.equal(response.status,200);
  assert.equal(await response.text(),JSON.stringify({state:'validated_only',result:validate(JSON.stringify(v1),now)}));
  const missing=await createWorker(sink).fetch({method:'GET',url:'https://example.invalid/v1/validate'},{});
  assert.equal(missing.status,404);
  assert.equal(calls,0);
});
test('the browser and published Worker entry expose no diagnostic hook',()=>{
  const src=readFileSync(new URL('../../site/evening_desk.js',import.meta.url),'utf8');
  const context=vm.createContext({URL,TextEncoder,Date,structuredClone});
  vm.runInContext(src.split('// END GENERATED PUBLIC CONTRACT')[0],context);
  assert.deepEqual(Object.keys(context.EveningFeedContract),['validate','validatePublic']);
  const p=example();p.x.items[0].review.content_pass=false;
  const issues=[];
  context.EveningFeedContract.validate(JSON.stringify(p),now,issues);
  assert.equal(issues.length,0);
  const entry=readFileSync(new URL('./public/_worker.js',import.meta.url),'utf8');
  assert.equal(entry.trim(),"export {default} from '../worker.mjs';");
});
test('only authenticated validation reaches review, before the ingest branch',()=>{
  // Inspect order without issuing a request or accessing an environment binding.
  const route=createWorker().fetch.toString();
  const auth=route.indexOf('if (!await authenticate(');
  const review=route.indexOf("if (path === '/v1/validate') return reviewResponse(raw,sink);");
  const storage=route.indexOf('const payload=JSON.stringify(clean)');
  assert.ok(auth>=0 && auth<review && review<storage);
  assert.equal(route.match(/\breviewResponse\(/g)?.length,1);
  assert.equal(route.match(/\bsink\b/g)?.length,1);
});
