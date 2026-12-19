// Synthetic stand-in for OpenClaw's minified transcript archive publication (test fixture).
import fs from "node:fs";import path from "node:path";import{createHash,randomUUID}from"node:crypto";
function hasErrnoCode(e,t){return e?.code===t}
function trackSqliteArchiveTemporaryFile(e,t){}
function syncDirectoryBestEffortSync(e){}
function writeDurableFileExclusive(e,t){const n=fs.openSync(e,`wx`,384);try{fs.writeFileSync(n,t);fs.fsyncSync(n)}finally{fs.closeSync(n)}}
function hashSessionArchiveBytes(e){return createHash(`sha256`).update(e).digest(`hex`)}
function publishEncodedSessionTranscriptArchive(e){const t=path.resolve(e.archiveDirectory);const n=path.resolve(t,e.archiveName);if(path.dirname(n)!==t||path.basename(n)!==e.archiveName)throw new Error(`Cannot publish SQLite transcript archive outside ${t}`);fs.mkdirSync(t,{recursive:true,mode:448});if(fs.existsSync(n)){if(hashSessionArchiveBytes(fs.readFileSync(n))!==e.sha256)throw new Error(`SQLite transcript archive collision for ${e.archiveName}`);return n}const r=`${n}.${randomUUID()}.tmp`;trackSqliteArchiveTemporaryFile(r,true);writeDurableFileExclusive(r,Buffer.from(e.bytes));try{fs.linkSync(r,n)}catch(e){if(!hasErrnoCode(e,`EEXIST`))throw e}finally{fs.rmSync(r,{force:true});trackSqliteArchiveTemporaryFile(r,false)}syncDirectoryBestEffortSync(t);if(hashSessionArchiveBytes(fs.readFileSync(n))!==e.sha256)throw new Error(`SQLite transcript archive verification failed for ${e.archiveName}`);return n}
export { hashSessionArchiveBytes, publishEncodedSessionTranscriptArchive };
