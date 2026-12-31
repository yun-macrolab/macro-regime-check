// Public exports only. Never log request bodies, signatures, or rejected fields.
import {validateV2} from './editorial.mjs';
export const MAX_BYTES = 32768;
const handles = new Set('Reuters ReutersJapan business BloombergJapan NikkeiAsia FT WSJ WSJmarkets federalreserve NewYorkFed USTreasury BOJ_Japan Bank_of_Japan_e MOF_Japan TraderAlpha_ DrJStrategy Pyamatrade piyo_kabu_robo leveredmansion TipsWatch hattori0819 learning_fellow YieldDocket'.toLowerCase().split(' '));
const press = new Set('www.reuters.com www.bloomberg.com www.ft.com www.wsj.com asia.nikkei.com www.nikkei.com www.euronews.com'.split(' '));
const official = new Set('www.treasurydirect.gov treasurydirect.gov auctiondata.treasurydirect.gov fiscaldata.treasury.gov api.fiscaldata.treasury.gov home.treasury.gov www.federalreserve.gov www.newyorkfed.org markets.newyorkfed.org fred.stlouisfed.org www.boj.or.jp www.mof.go.jp www.jsda.or.jp www.sec.gov www.ecb.europa.eu www.bankofengland.co.uk www.bok.or.kr ecos.bok.or.kr'.split(' '));
const limits = {title:180, source:80, url:1024, published_kst:25, event_date:10, claim:600, evidence:600, evidence_url:1024, question:300};
function keys(value, expected) {
  return value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).sort().join('|') === [...expected].sort().join('|');
}
function timestamp(s) {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00$/.test(s)) throw Error('date');
  const ms = Date.parse(s);
  if (!Number.isFinite(ms) || new Date(ms + 32400000).toISOString().slice(0,19) !== s.slice(0,19)) throw Error('date');
  return ms;
}
function link(s, hosts) {
  const u = new URL(s);
  if (u.protocol !== 'https:' || u.username || u.password || u.port || u.search || u.hash ||
      !hosts.has(u.hostname) || u.pathname === '/' || u.href !== s ||
      /(?:redirect|\/out\/|\/share\/|\/short\/)/i.test(u.pathname)) throw Error('link');
  return u;
}
function item(value, kind, cutoff) {
  if (!keys(value,Object.keys(limits))) throw Error('fields');
  for (const [key,max] of Object.entries(limits)) {
    const s = value[key];
    if (typeof s !== 'string' || !s.trim() || s.length > max || /[\x00-\x1f\x7f<>\u202a-\u202e\u2066-\u2069]/u.test(s)) throw Error('text');
  }
  const published = timestamp(value.published_kst);
  if (published <= cutoff - 86400000 || published > cutoff) throw Error('window');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value.event_date)) throw Error('event');
  timestamp(value.event_date + 'T00:00:00+09:00');
  link(value.evidence_url,official);
  if (kind === 'x') {
    const u = link(value.url,new Set(['x.com']));
    const m = /^\/([A-Za-z0-9_]+)\/status\/([1-9][0-9]{0,24})$/.exec(u.pathname);
    if (!m || !handles.has(m[1].toLowerCase()) || value.source.replace(/^@/,'').toLowerCase() !== m[1].toLowerCase()) throw Error('source');
  } else link(value.url,press);
  return Object.fromEntries(Object.keys(limits).map(k => [k,value[k]]));
}
export function validate(raw, now = Date.now()) {
  return validateWire(raw,now);
}
// The browser exports only validate/validatePublic. Neither accepts a collector.
// Only the internal v2 probe uses the last argument, for its one v1 item.
export function validateWire(raw, now=Date.now(), issues, probe) {
  if (new TextEncoder().encode(raw).length > MAX_BYTES) throw Error('size');
  const input = JSON.parse(raw);
  if (input.schema_version === 2) return validateV2(input,now,validateWire,issues);
  if (!keys(input,['schema_version','cutoff_kst','x','foreign_press']) || input.schema_version !== 1) throw Error('envelope');
  const cutoff = timestamp(input.cutoff_kst);
  if (!input.cutoff_kst.endsWith('T16:30:00+09:00') || cutoff > now) throw Error('cutoff');
  const result = {schema_version:1,cutoff_kst:input.cutoff_kst};
  for (const [kind,max] of [['x',3],['foreign_press',1]]) {
    const source = input[kind];
    if (!keys(source,['status','items']) || !['ok','partial','failed'].includes(source.status) ||
        !Array.isArray(source.items) || source.items.length > max || (source.status === 'failed' && source.items.length)) {
      result[kind] = {status:'failed',items:[],rejected_count:1}; continue;
    }
    const items = [], seen = new Set();
    let rejected = 0;
    for (const entry of source.items) {
      try {
        const clean = item(entry,kind,cutoff);
        if (seen.has(clean.url)) throw Error('duplicate');
        seen.add(clean.url); items.push(clean);
      } catch (error) {
        rejected++;
        if (probe) probe.code=['fields','text','date','window','event','link','source','duplicate']
          .find(code=>code===error?.message) || 'unknown';
      }
    }
    result[kind] = {status: rejected ? 'partial' : source.status,items,rejected_count:rejected};
  }
  return result;
}
export function validatePublic(value, now=Date.now()) {
  if (!value || ![1,2].includes(value.schema_version)) throw Error('public_version');
  const wire={schema_version:value.schema_version,cutoff_kst:value.cutoff_kst};
  const notices={};
  for (const kind of ['x','foreign_press']) {
    const s=value[kind], max=kind==='x'?3:1;
    if (!s || !Array.isArray(s.items) || !Number.isInteger(s.rejected_count || 0) || (s.rejected_count || 0)<0) throw Error('public_source');
    notices[kind]=s.corrections || [];
    if (!Array.isArray(notices[kind]) || notices[kind].length>max) throw Error('notices');
    for (const n of notices[kind]) {
      if (!keys(n,['action','recorded_kst','reason']) || !['replace','withdraw'].includes(n.action) || !['factual','timing','source','duplicate','editorial'].includes(n.reason) || timestamp(n.recorded_kst)<timestamp(value.cutoff_kst) || timestamp(n.recorded_kst)>now) throw Error('notice');
    }
    wire[kind]={status:s.status,items:s.items.map(entry=>{
      if (!keys(entry,[...Object.keys(limits),...(value.schema_version===2?['editorial']:[])])) throw Error('public_item');
      const item=Object.fromEntries(Object.keys(limits).map(k=>[k,entry[k]]));
      return value.schema_version===2?{item,...entry.editorial}:item;
    })};
    if(value.schema_version===2) {
      wire[kind].aggregate=s.aggregate===null?null:structuredClone(s.aggregate);
      const withdrawn=notices[kind].filter(n=>n.action==='withdraw').length;
      if(wire[kind].aggregate) {
        // Validate the remaining items without changing the published review counts.
        wire[kind].aggregate.adopted-=withdrawn;
        wire[kind].aggregate.held+=withdrawn;
        wire[kind].aggregate.reasons.format+=withdrawn;
      }
    }
  }
  const clean=validate(JSON.stringify(wire),now);
  for(const kind of ['x','foreign_press']) {
    if(clean[kind].items.length!==value[kind].items.length || clean[kind].status!==value[kind].status || clean[kind].rejected_count) throw Error('public_items');
    clean[kind].rejected_count=value[kind].rejected_count || 0;
    clean[kind].corrections=notices[kind];
    if(value.schema_version===2) clean[kind].aggregate=value[kind].aggregate;
  }
  if(typeof value.received_at==='string' && Number.isFinite(Date.parse(value.received_at))) clean.received_at=value.received_at;
  return clean;
}
export async function authenticate(request, raw, publicKey, now = Date.now()) {
  if (!publicKey) return false;
  const t = request.headers.get('X-Feed-Timestamp') || '';
  const signature = request.headers.get('X-Feed-Signature') || '';
  if (!/^[0-9]{10}$/.test(t) || Math.abs(now / 1000 - Number(t)) > 300) return false;
  function bytes(s, length) {
    const b = Uint8Array.from(atob(s),c=>c.charCodeAt(0));
    if (b.length !== length || btoa(String.fromCharCode(...b)) !== s) throw Error('encoding');
    return b;
  }
  try {
    const key = await crypto.subtle.importKey('raw',bytes(publicKey,32),{name:'Ed25519'},false,['verify']);
    const path = new URL(request.url).pathname;
    const prefix = new TextEncoder().encode(`macro-evening-feed:v1\nPOST\n${path}\n${t}\n`);
    const message = new Uint8Array(prefix.length + raw.length);
    message.set(prefix); message.set(raw,prefix.length);
    return await crypto.subtle.verify('Ed25519',key,bytes(signature,64),message);
  } catch { return false; }
}
