// Synthetic stand-in for OpenClaw 2026.11's minified gateway restart lifecycle (test fixture).
const DEFAULT_RESTART_HEALTH_ATTEMPTS=60;
function resolveGatewayStartupTiming(){return{deadlineMs:18e4}}
function resolveGatewayService(){return{isLoaded:async()=>true}}
function readGatewayOwnerLease(){return null}
function postRestartHealthAttempts(){return process.platform===`win32`?Math.ceil(resolveGatewayStartupTiming().deadlineMs/500):DEFAULT_RESTART_HEALTH_ATTEMPTS}
async function runDaemonRestart(t){const r=resolveGatewayService();return{restartOwnedProcess:t?void 0:async()=>{const e=readGatewayOwnerLease();if(!e||e.state===`dead`||e.mode!==`foreground`)return null;return r}}}
export{postRestartHealthAttempts,runDaemonRestart};
