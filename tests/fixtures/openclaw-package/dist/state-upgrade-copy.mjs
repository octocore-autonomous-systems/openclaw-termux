// Synthetic stand-in for OpenClaw's minified state-upgrade table copy (test fixture).
function readSqliteRows(e,t){return e.prepare(t).all()}
function readTables(e){const t=readSqliteRows(e,`PRAGMA main.table_list`);return t.map(n=>{const r=n.type===`shadow`?[]:readSqliteRows(e,`PRAGMA main.table_xinfo(${JSON.stringify(n.name)})`);return{name:n.name,columns:r}})}
export { readTables };
