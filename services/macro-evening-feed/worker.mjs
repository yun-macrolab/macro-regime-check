import {MAX_BYTES, validate, authenticate} from './feed.mjs';
import {overlay} from './corrections.mjs';
import {validateForReview} from './validation-diagnostics.mjs';
import {enqueueValidation} from './private-validation.mjs';
const origin = 'https://yun-macrolab.github.io';
function response(body, status=200) {
  return new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Access-Control-Allow-Origin':origin,'X-Content-Type-Options':'nosniff'}});
}
export function legacyResponse(value) {
  const source=s=>s ? {...s,schema_version:1,items:s.items.map(item=>{
    const out=Object.fromEntries(Object.entries(item).filter(([k])=>k!=='editorial'));
    if(item.editorial) out.title='자동 심사 · '+out.title;
    return out;
  })}:null;
  const latest={...value.latest,schema_version:1,x:source(value.latest.x),foreign_press:source(value.latest.foreign_press)};
  for(const kind of ['x','foreign_press']) if(latest[kind].corrections?.some(n=>n.action==='withdraw') && !latest[kind].items.length) latest[kind].status='partial';
  return {latest,last_good:Object.fromEntries(['x','foreign_press'].map(k=>[k,source(value.last_good[k])])),revision:value.revision || 0};
}
// This internal response builder has no transport, credentials or DB access.
// The only route calling it is the authenticated validation branch below.
export function reviewResponse(raw, sink, now) {
  let clean;
  try {
    const text=new TextDecoder('utf-8',{fatal:true}).decode(raw);
    clean=validateForReview(text,now ?? Date.now(),sink);
  } catch { return response({error:'invalid_export'},422); }
  return response({state:'validated_only',result:clean});
}
// Only the post-auth validation branch calls this sink. Never pass it the request.
export default {
  fetch(request,env,context) {
    return createWorker(summary=>enqueueValidation(summary,env.FEED_DB,context)).fetch(request,env);
  }
};
export function createWorker(sink) {
  return {fetch};
  async function fetch(request,env) {
    const path = new URL(request.url).pathname;
    try {
      if (request.method === 'GET' && path === '/v1/public/latest') {
        const search=new URL(request.url).search;
        if(search && search!=='?history=1') return response({error:'query'},400);
        const row = await env.FEED_DB.prepare('SELECT payload, received_at FROM editions ORDER BY cutoff DESC LIMIT 1').first();
        if (!row) return response({state:'missing'},404);
        const table=await env.FEED_DB.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='corrections'").first();
        const records=table ? (await env.FEED_DB.prepare('SELECT payload FROM corrections ORDER BY sequence').all()).results.map(r=>JSON.parse(r.payload)) : [];
        const revision=records.at(-1)?.sequence || 0;
        const latest = {...overlay(JSON.parse(row.payload),records),received_at:row.received_at};
        const last_good = {};
        for (const kind of ['x','foreign_press']) {
          const good = await env.FEED_DB.prepare("SELECT payload, received_at FROM editions WHERE json_extract(payload, ?) = 'ok' ORDER BY cutoff DESC LIMIT 1")
            .bind(`$.${kind}.status`).first();
          last_good[kind] = good ? {schema_version:JSON.parse(good.payload).schema_version,cutoff_kst:JSON.parse(good.payload).cutoff_kst,received_at:good.received_at,...overlay(JSON.parse(good.payload),records)[kind]} : null;
        }
        if(!search) {
          const legacy=legacyResponse({latest,last_good,revision});
          if(new TextEncoder().encode(JSON.stringify(legacy)).length>65536) return response({error:'legacy_size'},503);
          return response(legacy);
        }
        const history=[];
        // Small immutable archive; every representation uses the same withdrawal overlay.
        const rows=await env.FEED_DB.prepare('SELECT payload, received_at FROM editions WHERE cutoff < ? ORDER BY cutoff DESC LIMIT 7').bind(latest.cutoff_kst).all();
        for (const old of rows.results) {
          const entry={...overlay(JSON.parse(old.payload),records),received_at:old.received_at};
          if (new TextEncoder().encode(JSON.stringify({latest,last_good,history:[...history,entry]})).length>245760) break;
          history.push(entry);
        }
        return response({latest,last_good,history,revision});
      }
      if (request.method !== 'POST' || !['/v1/ingest','/v1/validate'].includes(path)) return response({error:'not_found'},404);
      if (!env.FEED_PUBLIC_KEY) return response({error:'not_configured'},503);
      if (request.headers.get('Content-Type') !== 'application/json' || request.headers.has('Content-Encoding')) return response({error:'content_type'},415);
      const reader = request.body?.getReader();
      if (!reader) return response({error:'empty'},400);
      let size=0; const chunks=[];
      while (true) {
        const {done,value}=await reader.read(); if (done) break;
        size+=value.length;
        if (size>MAX_BYTES) { await reader.cancel(); return response({error:'size'},413); }
        chunks.push(value);
      }
      const raw=new Uint8Array(size); let offset=0;
      for (const chunk of chunks) { raw.set(chunk,offset); offset+=chunk.length; }
      if (!await authenticate(request,raw,env.FEED_PUBLIC_KEY)) return response({error:'authentication'},401);
      if (path === '/v1/validate') return reviewResponse(raw,sink);
      let clean;
      try { clean=validate(new TextDecoder('utf-8',{fatal:true}).decode(raw)); }
      catch { return response({error:'invalid_export'},422); }
      const payload=JSON.stringify(clean);
      await env.FEED_DB.prepare('CREATE TABLE IF NOT EXISTS editions (cutoff TEXT PRIMARY KEY, payload TEXT NOT NULL, received_at TEXT NOT NULL)').run();
      // Unique cutoff makes retries immutable, including concurrent requests.
      await env.FEED_DB.prepare('INSERT INTO editions(cutoff,payload,received_at) VALUES(?,?,?) ON CONFLICT(cutoff) DO NOTHING')
        .bind(clean.cutoff_kst,payload,new Date().toISOString()).run();
      const saved=await env.FEED_DB.prepare('SELECT payload FROM editions WHERE cutoff=?').bind(clean.cutoff_kst).first();
      if (saved.payload !== payload) return response({error:'cutoff_conflict'},409);
      return response({state:'stored',cutoff_kst:clean.cutoff_kst});
    } catch { return response({error:'unavailable'},503); }
  }
}
