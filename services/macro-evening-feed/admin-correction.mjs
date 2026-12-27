// Offline preparation only. No network, credentials or database writes.
import {readFileSync,writeFileSync} from 'node:fs';
import {correction} from './corrections.mjs';
const [editionPath,ledgerPath,changePath,outputPath]=process.argv.slice(2);
if (!outputPath) throw Error('Usage: node admin-correction.mjs edition.json ledger.json change.json output.sql');
const edition=JSON.parse(readFileSync(editionPath,'utf8'));
if (edition.received_at || ['x','foreign_press'].some(k=>edition[k]?.corrections)) throw Error('immutable_db_payload_required');
const ledger=JSON.parse(readFileSync(ledgerPath,'utf8'));
if (!Array.isArray(ledger) || ledger.some((c,i)=>c.sequence!==i+1)) throw Error('ledger');
const clean=correction(JSON.parse(readFileSync(changePath,'utf8')),edition,ledger.length+1,Date.now(),ledger);
if (ledger.some(c=>c.id===clean.id)) throw Error('duplicate_id');
if (ledger.length && clean.recorded_kst<ledger.at(-1).recorded_kst) throw Error('correction_time_order');
const quote=s=>"'"+s.replaceAll("'","''")+"'";
const sql=`CREATE TABLE IF NOT EXISTS corrections (sequence INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS correction_sequence_guard BEFORE INSERT ON corrections
WHEN NEW.sequence <> (SELECT count(*)+1 FROM corrections) OR NEW.sequence <> (SELECT coalesce(max(sequence),0)+1 FROM corrections)
BEGIN SELECT RAISE(ABORT,'correction sequence conflict'); END;
INSERT INTO corrections(sequence,id,payload) VALUES(${clean.sequence},${quote(clean.id)},${quote(JSON.stringify(clean))});
`;
writeFileSync(outputPath,sql,{encoding:'utf8',flag:'wx'});
console.log('Prepared one validated correction; no database was changed.');
