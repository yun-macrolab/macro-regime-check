// Private D1 binding only. This module has no request, HTTP route or logging.
// A cell describes a source-wide fault or the first failed check at that slot.
const allowed = {
  source: ['source'],
  aggregate: ['aggregate','aggregate_required','reasons'],
  editorial: ['fields','review','identity','time','future_event','post_time','evidence',
    'data_date','phase','contribution','access','unread','followup','moving_evidence'],
  item: ['item','size','fields','text','date','window','event','link','source','duplicate'],
  duplicate: ['duplicate']
};
const markers = Object.entries(allowed).flatMap(([stage,codes])=>
  [...codes,'unknown'].map(code=>({stage,code,value:stage+'.'+code})));

function columns(row,kind,max) {
  if (row?.kind!==kind || !Array.isArray(row.issues) || row.issues.length>max) return null;
  const {input,passed,rejected,issues}=row;
  const count=n=>Number.isInteger(n) && n>=0 && n<=max;
  const whole=passed===null && rejected===null;
  if (whole) {
    if (issues.length!==1 || (input!==null && !count(input))) return null;
  } else if (![input,passed,rejected].every(count) || passed+rejected!==input ||
             issues.length!==rejected) return null;
  const slots=Array(max).fill(null);
  for (const issue of issues) {
    const marker=markers.find(m=>m.stage===issue?.stage && m.code===issue?.code);
    if (!marker) return null;
    const {stage,index}=issue;
    if (whole) {
      if (index!==null || (input===null ? stage!=='source' : stage!=='aggregate')) return null;
    } else if (stage==='source' || stage==='aggregate' || !count(index) || index>=input) return null;
    const slot=whole ? 0 : index;
    if (slots[slot]!==null) return null;
    slots[slot]=marker.value;
  }
  return [input,passed,rejected,...slots];
}

// Only fixed names and literals are used in DDL. Bind all per-event values.
const names='x_input,x_passed,x_rejected,x_1,x_2,x_3,press_input,press_passed,press_rejected,press_1';
const codes=markers.map(m=>"'"+m.value+"'").join(',');
const definitions=names.split(',').map(name=>/_[123]$/.test(name)
  ? name+' TEXT CHECK ('+name+' IN ('+codes+'))'
  : name+' INTEGER CHECK ('+name+' BETWEEN 0 AND '+(name.startsWith('x_')?3:1)+')');
const table='CREATE TABLE IF NOT EXISTS v2_validation_events ('+
  'received_minute INTEGER NOT NULL DEFAULT (unixepoch()/60),'+definitions.join(',')+') STRICT';
const view="CREATE VIEW IF NOT EXISTS v2_validation_recent AS SELECT "+
  "strftime('%Y-%m-%d %H:%M', received_minute*60, 'unixepoch', '+9 hours') AS minute_kst,"+
  names+' FROM v2_validation_events WHERE received_minute>unixepoch()/60-1440 ORDER BY rowid DESC';
const insert='INSERT INTO v2_validation_events ('+names+') VALUES (?,?,?,?,?,?,?,?,?,?)';
// Logical expiry even while idle. The next authenticated v2 validation prunes
// expired records and caps physical rows in the same transaction as the insert.
const prune='DELETE FROM v2_validation_events WHERE received_minute<=unixepoch()/60-1440 '+
  'OR rowid IN (SELECT rowid FROM v2_validation_events ORDER BY rowid DESC LIMIT -1 OFFSET 64)';

export function enqueueValidation(summary,db,context) {
  try {
    if (typeof context?.waitUntil!=='function' || !Array.isArray(summary) || summary.length!==2) return;
    const x=columns(summary[0],'x',3), press=columns(summary[1],'foreign_press',1);
    if (!x || !press) return;
    const pending=Promise.resolve().then(()=>db.batch([
      db.prepare(table), db.prepare(view), db.prepare(insert).bind(...x,...press), db.prepare(prune)
    ])).catch(()=>{});
    context.waitUntil(pending);
  } catch { /* Never surface diagnostic errors to logs, callers or the public feed. */ }
}
