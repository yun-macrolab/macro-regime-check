import {MAX_BYTES, validate, authenticate} from './feed.mjs';
const origin = 'https://yun-macrolab.github.io';
function response(body, status=200) {
  return new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Access-Control-Allow-Origin':origin,'X-Content-Type-Options':'nosniff'}});
}
export default {
  async fetch(request,env) {
    const path = new URL(request.url).pathname;
    try {
      if (request.method === 'GET' && path === '/v1/public/latest') {
        const row = await env.FEED_DB.prepare('SELECT payload, received_at FROM editions ORDER BY cutoff DESC LIMIT 1').first();
        if (!row) return response({state:'missing'},404);
        const latest = {...JSON.parse(row.payload),received_at:row.received_at};
        const last_good = {};
        for (const kind of ['x','foreign_press']) {
          const good = await env.FEED_DB.prepare("SELECT payload, received_at FROM editions WHERE json_extract(payload, ?) = 'ok' ORDER BY cutoff DESC LIMIT 1")
            .bind(`$.${kind}.status`).first();
          last_good[kind] = good ? {cutoff_kst:JSON.parse(good.payload).cutoff_kst,received_at:good.received_at,...JSON.parse(good.payload)[kind]} : null;
        }
        return response({latest,last_good});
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
      let clean;
      try { clean=validate(new TextDecoder('utf-8',{fatal:true}).decode(raw)); }
      catch { return response({error:'invalid_export'},422); }
      if (path === '/v1/validate') return response({state:'validated_only',result:clean});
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
};
