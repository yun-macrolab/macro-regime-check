// Local synthetic QA only. No live feed requests, keys, or production database.
import http from 'node:http';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {example,counts} from '../services/macro-evening-feed/fixtures.mjs';
import {validate} from '../services/macro-evening-feed/feed.mjs';
import {overlay,correction} from '../services/macro-evening-feed/corrections.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../site');
const now=Date.parse('2026-12-27T18:00:00+09:00');
export function scenario(name) {
  const wire=example(), good=validate(JSON.stringify(wire),now);
  let latest=structuredClone(good), history=[];
  if (['zero','partial','failed','previous','held'].includes(name)) {
    wire.x.items=[];wire.x.aggregate=counts(0);
    wire.x.status=name==='zero'?'ok':['partial','held'].includes(name)?'partial':'failed';
    if(['failed','previous'].includes(name)) wire.x.aggregate=null;
    if(name==='held') wire.x.aggregate={...counts(0),queried:2,reviewed:2,held:2,reasons:{content:1,access:0,source:0,timing:1,duplicate:0,format:0}};
    latest=validate(JSON.stringify(wire),now);
  }
  if (name==='partial') {latest.foreign_press.aggregate={...counts(0),queried:2,reviewed:2,held:2,reasons:{content:0,access:2,source:0,timing:0,duplicate:0,format:0}};}
  if (['withdrawn','corrected'].includes(name)) {
    const replacement=example().x.items[0];replacement.item.evidence='정정한 합성 공식 근거 · 실제 통계 아님';
    const change=correction({id:'qa-change',sequence:1,target_cutoff:good.cutoff_kst,source:'x',url:good.x.items[0].url,action:name==='withdrawn'?'withdraw':'replace',replacement:name==='withdrawn'?null:replacement,recorded_kst:'2026-12-27T17:00:00+09:00',reason:'factual'},good,1,now);
    latest=overlay(good,[change]);
  }
  if(name==='unread') {const c=example().x.items[0];c.claim_id='press-separate';c.item.url='https://www.reuters.com/world/synthetic/';c.access='headline_only';c.item.title='공개 제목만 확인한 외신 · 합성 예시';c.item.claim='원문 미열람 — 공개 제목과 링크만 제공합니다.';wire.foreign_press={status:'partial',items:[c],aggregate:counts(1)};latest=validate(JSON.stringify(wire),now);}
  let last_good={x:null,foreign_press:null};
  if (['previous','failed'].includes(name)) {
    latest.cutoff_kst='2026-12-28T16:30:00+09:00';
    last_good.x={schema_version:2,cutoff_kst:good.cutoff_kst,...good.x};history=[good];
  }
  if (latest.x.status==='ok') last_good.x={schema_version:2,cutoff_kst:latest.cutoff_kst,...latest.x};
  latest.received_at='2026-12-27T08:00:00Z';
  return {latest,last_good,history};
}
http.createServer((req,res)=>{
  const u=new URL(req.url,'http://127.0.0.1'),name=u.searchParams.get('case') || 'accepted';
  res.setHeader('Cache-Control','no-store');
  res.setHeader('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'");
  if (u.pathname==='/fixture') {
    res.setHeader('Content-Type','application/json');res.statusCode=name==='missing'?404:200;
    return res.end(JSON.stringify(name==='missing'?{state:'missing'}:scenario(name)));
  }
  if (u.pathname.startsWith('/data/')) {res.setHeader('Content-Type','application/json');return res.end('{}');}
  const relative=u.pathname==='/'?'index.html':u.pathname.slice(1);
  const file=path.resolve(root,relative);
  if (!file.startsWith(root+path.sep)) {res.statusCode=404;return res.end();}
  try {
    let body=readFileSync(file,'utf8');
    if (relative==='index.html') body=body.replace('<script src="charts.js">',`<script>const QAOriginalDate=Date;Date=class extends QAOriginalDate {constructor(...a){super(...(a.length?a:['2026-12-28T18:00:00+09:00']));}static now(){return QAOriginalDate.parse('2026-12-28T18:00:00+09:00');}};const qaFetch=fetch;fetch=(url,options)=>qaFetch(String(url).startsWith('https://macro-evening-feed.pages.dev/')?'/fixture?case=${encodeURIComponent(name)}':url,options);</script><script src="charts.js">`);
    res.setHeader('Content-Type',relative.endsWith('.js')?'text/javascript':relative.endsWith('.css')?'text/css':'text/html');res.end(body);
  } catch {res.statusCode=404;res.end();}
}).listen(8117,'127.0.0.1',()=>console.log('Synthetic QA: http://127.0.0.1:8117/?case=accepted#evening/x'));
