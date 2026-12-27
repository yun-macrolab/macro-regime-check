const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../site/evening_desk.js'),'utf8');
class Element {
  constructor(tag,attrs={},...children){this.tag=tag;this.attrs=attrs;this.children=children;}
  append(...nodes){this.children.push(...nodes);}
  prepend(...nodes){this.children.unshift(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  get textContent(){return this.children.map(c=>c instanceof Element?c.textContent:String(c)).join(' ');}
}
function render(feed,sourceKind='x',history=[],lastGood={},feedState='클라우드 수신 확인') {
  const reader=new Element('main'),ids=new Map();
  const el=(tag,attrs,...nodes)=>{const e=new Element(tag,attrs,...nodes);if(attrs.id)ids.set(attrs.id,e);return e;};
  const context=vm.createContext({feed,history,lastGood,initialPublic:{cutoff_kst:'2026-12-27T16:30:00+09:00'},feedState,byId:id=>ids.get(id),el,Date,reader,sourceKind});
  vm.runInContext(source.slice(source.indexOf('  function publicStatus('),source.indexOf('  function setView('))+'\npublicStatus(reader,sourceKind);',context);
  return reader.textContent;
}
test('render zero, unknown v1 counts, partial, failure, automatic review and unread press separately',async()=>{
  const {example,counts}=await import('../services/macro-evening-feed/fixtures.mjs');
  const {validate}=await import('../services/macro-evening-feed/feed.mjs');
  const wire=example(),feed=validate(JSON.stringify(wire));
  assert.match(render(feed),/자동 심사/);assert.match(render(feed),/채택 1/);assert.match(render(feed),/근거 공표/);assert.match(render(feed),/데이터 기준일/);assert.match(render(feed),/판단할 질문/);
  wire.x.items=[];wire.x.aggregate=counts(0);
  assert.match(render(validate(JSON.stringify(wire))),/후보 없음/);
  wire.x.status='failed';assert.match(render(validate(JSON.stringify(wire))),/수집 실패.*정상 공백으로 판단하지 않음/);assert.doesNotMatch(render(validate(JSON.stringify(wire))),/후보 없음|검토 통과 수집본/);
  wire.x.status='partial';assert.match(render(validate(JSON.stringify(wire))),/일부 자료만 확인/);
  const malformed=structuredClone(wire);malformed.x.private='excluded';assert.match(render(validate(JSON.stringify(malformed))),/수신 형식 오류.*형식 거부 1건/);
  const old={schema_version:1,cutoff_kst:wire.cutoff_kst,x:{status:'ok',items:[]},foreign_press:{status:'partial',items:[]}};
  assert.match(render(old,'x',[],{},'공개 자료 미도착 — 마지막 확인본 유지'),/수신 미확인.*공개 자료 미도착/);
  assert.match(render(old),/집계 미확인/);assert.match(render(old),/제한 사유 미확인/);assert.doesNotMatch(render(old),/제한 사유 없음/);assert.doesNotMatch(render(old),/조회 0/);
  const press=example().x.items[0];press.claim_id='press-only';press.item.url='https://www.reuters.com/world/synthetic/';press.access='headline_only';press.item.claim='원문 미열람 — 공개 제목과 링크만 제공합니다.';
  wire.foreign_press={status:'partial',items:[press],aggregate:counts(1)};
  assert.match(render(validate(JSON.stringify(wire)),'foreign_press'),/기사 원문 미열람.*편집자 설명/);
});
test('withdrawal notices and original dates survive latest, last-good and archive rendering',async()=>{
  const {example}=await import('../services/macro-evening-feed/fixtures.mjs');
  const {validate}=await import('../services/macro-evening-feed/feed.mjs');
  const {overlay,correction}=await import('../services/macro-evening-feed/corrections.mjs');
  const original=validate(JSON.stringify(example()));
  const change=correction({id:'ui-withdraw',sequence:1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:'withdraw',replacement:null,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'factual'},original,1);
  const masked=overlay(original,[change]);assert.match(render(masked),/철회/);assert.doesNotMatch(render(masked),/Synthetic comparison/);
  const later=structuredClone(masked);later.cutoff_kst='2026-12-28T16:30:00+09:00';later.x.status='failed';later.x.corrections=[];
  const text=render(later,'x',[masked],{x:{cutoff_kst:masked.cutoff_kst,...masked.x}});
  assert.doesNotMatch(text,/이전 공개판 · 2026-12-27/);assert.match(text,/마지막 정상판 · 2026-12-27/);assert.match(text,/철회/);assert.doesNotMatch(text,/Synthetic comparison/);
  assert.match(render(later,'x',[masked],{}),/이전 공개판 · 2026-12-27/);
});

test('reader commits snapshots atomically, skips corrupt history and rejects reverse completion/revision',async()=>{
  const {example}=await import('../services/macro-evening-feed/fixtures.mjs');const {validate}=await import('../services/macro-evening-feed/feed.mjs');
  const {overlay,correction}=await import('../services/macro-evening-feed/corrections.mjs');
  const original=validate(JSON.stringify(example())),change=correction({id:'atomic',sequence:1,target_cutoff:original.cutoff_kst,source:'x',url:original.x.items[0].url,action:'withdraw',replacement:null,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'timing'},original,1);
  const masked=overlay(original,[change]),pending=[];
  const context=vm.createContext({URL,TextEncoder,TextDecoder,Date,structuredClone,AbortSignal,Response,fetch:()=>new Promise(r=>pending.push(r)),byId:()=>null});
  vm.runInContext(source.split('// END GENERATED PUBLIC CONTRACT')[0],context);
  vm.runInContext(`let feed=${JSON.stringify(original)},history=[],lastGood={x:null,foreign_press:null},feedState='',nextFeedRead=0;`+source.slice(source.indexOf('  function validCutoff('),source.indexOf('  function publicStatus(')),context);
  const snapshot=()=>JSON.parse(vm.runInContext('JSON.stringify({feed,history,lastGood,feedState})',context));
  const start=()=>vm.runInContext('nextFeedRead=0;readFeed()',context);
  const v1={schema_version:1,cutoff_kst:original.cutoff_kst,x:{status:'ok',items:[],rejected_count:0},foreign_press:{status:'partial',items:[],rejected_count:0}};const first=start();pending.shift()(Response.json({latest:v1,last_good:{x:{schema_version:1,cutoff_kst:v1.cutoff_kst,...v1.x}},history:[],revision:0}));await first;assert.equal(snapshot().feed.schema_version,1);assert.equal(snapshot().feedState,'클라우드 수신 확인');
  const old=start(),fresh=start();pending[1](Response.json({latest:masked,last_good:{x:{schema_version:2,cutoff_kst:masked.cutoff_kst,...masked.x}},history:[{broken:true}],revision:1}));await fresh;
  assert.equal(snapshot().feed.x.items.length,0);assert.equal(snapshot().history.length,0);
  pending[0](Response.json({latest:original,last_good:{},history:[],revision:0}));await old;assert.equal(snapshot().feed.x.items.length,0);assert.equal(snapshot().lastGood.x.items.length,0);
  const broken=start();pending[2](Response.json({latest:original,last_good:{x:{status:'ok',cutoff_kst:'bad'}},revision:2}));await broken;assert.equal(snapshot().feed.x.items.length,0);assert.equal(snapshot().lastGood.x.items.length,0);
  const regression=start();pending[3](Response.json({latest:original,last_good:{},revision:0}));await regression;assert.equal(snapshot().feed.x.items.length,0);
});
