// Pure preflight comparison. No network, signing, storage, or private-ledger access.
import {validate} from './feed.mjs';
const stable=v=>JSON.stringify(v,(_,x)=>x && typeof x==='object' && !Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
export function checkValidation(raw, status, reply, now=Date.now()) {
  const expected=validate(raw,now);
  if(status!==200 || reply?.state!=='validated_only') throw Error('validation_failed');
  for(const k of ['x','foreign_press']) if(expected[k].rejected_count!==0 || reply.result?.[k]?.rejected_count!==0) throw Error('validation_rejected');
  if(stable(reply.result)!==stable(expected)) throw Error('validation_mismatch');
  return new TextEncoder().encode(raw);
}
