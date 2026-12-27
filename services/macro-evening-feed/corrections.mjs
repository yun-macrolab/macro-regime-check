import {validate,validatePublic,MAX_BYTES} from './feed.mjs';
const kinds=['x','foreign_press'];
export function correction(change, edition, expectedSequence, now=Date.now(), ledger=[]) {
  if (ledger.length!==expectedSequence-1 || ledger.some((r,i)=>r.sequence!==i+1)) throw Error('ledger');
  const fields='id sequence target_cutoff source url action replacement recorded_kst reason'.split(' ').sort();
  if (!change || Object.keys(change).sort().join('|')!==fields.join('|') ||
      !/^[a-z0-9-]{1,80}$/.test(change.id) || change.sequence!==expectedSequence || !Number.isSafeInteger(change.sequence) || change.sequence<1 ||
      change.target_cutoff!==edition.cutoff_kst || !kinds.includes(change.source) ||
      !edition[change.source].items.some(i=>i.url===change.url) || !['replace','withdraw'].includes(change.action) ||
      !['factual','timing','source','duplicate','editorial'].includes(change.reason) ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00$/.test(change.recorded_kst) ||
      !Number.isFinite(Date.parse(change.recorded_kst)) || Date.parse(change.recorded_kst)>now ||
      new Date(Date.parse(change.recorded_kst)+32400000).toISOString().slice(0,19)!==change.recorded_kst.slice(0,19) ||
      Date.parse(change.recorded_kst)<Date.parse(edition.cutoff_kst)) throw Error('correction');
  let replacement=null;
  if (change.action==='withdraw') {
    if (change.replacement!==null) throw Error('replacement');
  } else {
    const input={schema_version:edition.schema_version,cutoff_kst:edition.cutoff_kst,x:{status:'partial',items:[]},foreign_press:{status:'partial',items:[]}};
    if (edition.schema_version===2) for (const k of kinds) input[k].aggregate=null;
    input[change.source].items=[change.replacement];
    replacement=validate(JSON.stringify(input),now)[change.source].items[0];
    if (!replacement || replacement.url!==change.url) throw Error('replacement');
  }
  const clean={...change,replacement};
  const updated=overlay(edition,[...ledger,clean]);
  validatePublic(updated,now);
  if(new TextEncoder().encode(JSON.stringify(updated)).length>MAX_BYTES) throw Error('edition_size');
  return clean;
}
export function overlay(edition, records) {
  const clean=structuredClone(edition), latest=new Map();
  let previous=0;
  for (const record of records) {
    if (!Number.isSafeInteger(record.sequence) || record.sequence<=previous) throw Error('ledger_order');
    previous=record.sequence;
    if (record.target_cutoff===edition.cutoff_kst) latest.set(record.source+'|'+record.url,record);
  }
  for (const kind of kinds) {
    const notices=[];
    clean[kind].items=clean[kind].items.flatMap(item=>{
      const record=latest.get(kind+'|'+item.url);
      if (!record) return [item];
      notices.push({action:record.action,recorded_kst:record.recorded_kst,reason:record.reason});
      return record.action==='withdraw' ? [] : [record.replacement];
    });
    clean[kind].corrections=notices;
  }
  return clean;
}
