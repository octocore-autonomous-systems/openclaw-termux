// Synthetic stand-in for OpenClaw's minified backup archive publication (test fixture).
import{t as publishFileExclusive,n as isHardlinkFallbackError,r as getPublishFileExclusiveFailureDetails}from"./fs-publication.mjs";
function removePreparedBackupArchive(e){return Boolean(e)}
async function publishPreparedBackupArchive(e,t){const n=await publishFileExclusive({sourcePath:e.archivePath,targetPath:t.canonicalOutputPath,expectedSourceIdentity:e.identity,parentReceipt:t.parentReceipt,strategy:`link-required`,onSyncFailure:`preserve`});t.onPublished?.(n);if(!removePreparedBackupArchive(e)){throw new Error(`backup staging was not removed`)}return n}
export { getPublishFileExclusiveFailureDetails, isHardlinkFallbackError, publishPreparedBackupArchive };
