// Server-only. The caller supplies a trusted private sink, never request data.
// Report after validation, without sharing references to the result or errors.
import {validate,validateWire} from './feed.mjs';

export function validateForReview(raw, now, sink) {
  if (typeof sink!=='function') return validate(raw,now);
  const issues=[];
  const result=validateWire(raw,now,issues);
  if (result.schema_version!==2) return result;
  try {
    const summary=['x','foreign_press'].map(kind=>{
      const source=result[kind];
      const errors=issues.filter(i=>i.kind===kind);
      // A whole-source rejection uses a legacy sentinel of one, not an item count.
      const failed=source.status==='failed' && source.rejected_count===1;
      const passed=failed ? null : source.items.length;
      const rejected=failed ? null : source.rejected_count;
      return {
        kind,
        input:failed ? (errors.find(i=>i.index===null)?.input ?? null) : passed+rejected,
        passed,rejected,
        issues:errors.map(({stage,index,code})=>({stage,index,code}))
      };
    });
    // Consume sync throws and rejected promises without waiting, logging or retrying.
    Promise.resolve(sink(summary)).catch(()=>{});
  } catch { /* Optional diagnostics must never change validation. */ }
  return result;
}
