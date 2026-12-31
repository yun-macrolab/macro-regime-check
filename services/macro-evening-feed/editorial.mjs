// Public attestations only. Scores and review ledgers stay with the sender.
const exact = (v, fields) => v && typeof v === 'object' && !Array.isArray(v) &&
  Object.keys(v).sort().join('|') === fields.split(' ').sort().join('|');
const text = (v, max=300) => typeof v === 'string' && v.trim() && v.length <= max &&
  !/[\x00-\x1f\x7f<>\u202a-\u202e\u2066-\u2069]/u.test(v);
function time(v) {
  if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00$/.test(v)) throw Error('time');
  const ms=Date.parse(v);
  if (!Number.isFinite(ms) || new Date(ms+32400000).toISOString().slice(0,19)!==v.slice(0,19)) throw Error('time');
  return ms;
}
function date(v) { time(v+'T00:00:00+09:00'); return v; }
export function editorial(entry, kind, cutoff) {
  if (!exact(entry, 'item review event_id claim_id evidence_published_kst data_date locator phase contribution access followup_of')) throw Error('fields');
  if (!exact(entry.review, 'method policy content_pass publication_pass') || entry.review.method!=='automated' ||
      entry.review.policy!=='editorial-2' || entry.review.content_pass!==true || entry.review.publication_pass!==true) throw Error('review');
  for (const key of ['event_id','claim_id']) if (!/^[a-z0-9][a-z0-9-]{0,79}$/.test(entry[key])) throw Error('identity');
  const released=time(entry.evidence_published_kst), published=time(entry.item.published_kst);
  if (date(entry.item.event_date)>new Date(cutoff+32400000).toISOString().slice(0,10)) throw Error('future_event');
  if (kind==='x') {
    const match=/\/status\/([1-9][0-9]*)$/.exec(entry.item.url);
    if (!match || Number((BigInt(match[1])>>22n)+1288834974657n)-published<0 ||
        Number((BigInt(match[1])>>22n)+1288834974657n)-published>=1000) throw Error('post_time');
  }
  if (released>cutoff || !text(entry.locator)) throw Error('evidence');
  date(entry.data_date);
  if (entry.data_date>entry.evidence_published_kst.slice(0,10)) throw Error('data_date');
  if (!['before_release','after_release'].includes(entry.phase) ||
      (entry.phase==='before_release' ? published>=released : published<released)) throw Error('phase');
  if (!['new_calculation','new_evidence','different_interpretation'].includes(entry.contribution)) throw Error('contribution');
  if (!['read','headline_only'].includes(entry.access) || (kind==='x' && entry.access!=='read')) throw Error('access');
  if (entry.access==='headline_only' && entry.item.claim!=='원문 미열람 — 공개 제목과 링크만 제공합니다.') throw Error('unread');
  if (entry.followup_of!==null && (!/^\d{4}-\d{2}-\d{2}$/.test(entry.followup_of) || date(entry.followup_of)>=new Date(cutoff+32400000).toISOString().slice(0,10))) throw Error('followup');
  if (/\/(?:last|latest|current)(?:\/|\.|$)/i.test(new URL(entry.item.evidence_url).pathname)) throw Error('moving_evidence');
  return entry;
}
export function aggregate(value, count) {
  if (!exact(value,'queried reviewed adopted held reasons verified') || value.verified!==true ||
      !['queried','reviewed','adopted','held'].every(k=>Number.isSafeInteger(value[k]) && value[k]>=0 && value[k]<=1000000) ||
      value.queried<value.reviewed || value.reviewed!==value.adopted+value.held || value.adopted!==count ||
      !exact(value.reasons,'content access source timing duplicate format')) throw Error('aggregate');
  if (!Object.values(value.reasons).every(n=>Number.isSafeInteger(n)&&n>=0) ||
      Object.values(value.reasons).reduce((a,b)=>a+b,0)!==value.held) throw Error('reasons');
  return value;
}
// Only constants can leave the validator. Never copy error text or input values.
const rejectionCodes = {
  source:['source'],
  aggregate:['aggregate','aggregate_required','reasons'],
  editorial:['fields','review','identity','time','future_event','post_time','evidence',
    'data_date','phase','contribution','access','unread','followup','moving_evidence'],
  item:['item','size'],
  duplicate:['duplicate']
};
function issue(issues, kind, stage, index, error, probe, input) {
  if (!issues) return;
  try {
    const code=probe?.code || rejectionCodes[stage].find(value=>value===error?.message) || 'unknown';
    issues.push({kind,stage,index,code,input});
  } catch { /* Optional diagnostics must never change validation. */ }
}
export function validateV2(input, now, validateV1, issues) {
  if (!exact(input,'schema_version cutoff_kst x foreign_press') || input.schema_version!==2) throw Error('envelope');
  const base=validateV1(JSON.stringify({schema_version:1,cutoff_kst:input.cutoff_kst,x:{status:'ok',items:[]},foreign_press:{status:'ok',items:[]}}),now);
  const seen=new Set();
  for (const [kind,max] of [['x',3],['foreign_press',1]]) {
    const s=input[kind];
    let sourceStage='source';
    try {
      if (!exact(s,'status items aggregate') || !['ok','partial','failed'].includes(s.status) || !Array.isArray(s.items) || s.items.length>max || (s.status==='failed' && s.items.length)) throw Error('source');
      sourceStage='aggregate';
      const counts=s.aggregate===null ? null : aggregate(s.aggregate,s.items.length);
      if (s.status==='ok' && !counts) throw Error('aggregate_required');
      sourceStage='source';
      const items=[]; let rejected=0;
      for (const [index,candidate] of s.items.entries()) {
        const inner=issues ? {code:null} : undefined;
        let stage='editorial';
        try {
          editorial(candidate,kind,Date.parse(input.cutoff_kst));
          stage='item';
          const probe={schema_version:1,cutoff_kst:input.cutoff_kst,x:{status:'ok',items:[]},foreign_press:{status:'ok',items:[]}};
          probe[kind].items=[candidate.item];
          const clean=validateV1(JSON.stringify(probe),now,undefined,inner)[kind].items[0];
          if (!clean) throw Error('item');
          stage='duplicate';
          const duplicate=clean.evidence_url+'|'+candidate.claim_id;
          const sameClaim=clean.evidence_url+'|'+clean.claim.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
          if (seen.has(duplicate) || seen.has(sameClaim) || seen.has(clean.url)) throw Error('duplicate');
          seen.add(duplicate); seen.add(sameClaim); seen.add(clean.url);
          items.push({...clean,editorial:Object.fromEntries(Object.entries(candidate).filter(([k])=>k!=='item'))});
        } catch (error) {
          rejected++;
          issue(issues,kind,stage,index,error,inner);
        }
      }
      if (counts) {
        counts.adopted-=rejected; counts.held+=rejected; counts.reasons.format+=rejected;
      }
      base[kind]={status:rejected?'partial':s.status,items,rejected_count:rejected,aggregate:counts};
    } catch (error) {
      base[kind]={status:'failed',items:[],rejected_count:1,aggregate:null};
      issue(issues,kind,sourceStage,null,error,null,sourceStage==='aggregate' ? s.items.length : null);
    }
  }
  base.schema_version=2;
  return base;
}
