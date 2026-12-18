// Synthetic stand-in for OpenClaw's minified PID-namespace identity (test fixture).
import fs from "node:fs";
function readPidNamespace(){try{return fs.readlinkSync(`/proc/self/ns/pid`)}catch{return null}}
export { readPidNamespace };
