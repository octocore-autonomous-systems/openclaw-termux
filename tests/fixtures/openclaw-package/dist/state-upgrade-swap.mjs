// Synthetic stand-in for OpenClaw's minified state-upgrade swap preservation (test fixture).
import fs from "node:fs";
function fsyncPath(e){const t=fs.openSync(e,`r`);try{fs.fsyncSync(t)}finally{fs.closeSync(t)}}
function isSymlinkAt(e){try{return fs.lstatSync(e).isSymbolicLink()}catch{return false}}
function preserve(e,t){let n;try{n=fs.lstatSync(e)}catch{return}if(fs.existsSync(t)||isSymlinkAt(t))return;if(n.isSymbolicLink())fs.symlinkSync(fs.readlinkSync(e),t);else fs.linkSync(e,t)}
export { fsyncPath, preserve };
