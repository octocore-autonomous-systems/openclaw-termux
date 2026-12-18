// Synthetic stand-in for OpenClaw's minified sqlite-vec platform resolver (test fixture).
const PLATFORM_VARIANTS={"linux-arm64":`sqlite-vec-linux-arm64`,"linux-x64":`sqlite-vec-linux-x64`};
function resolveSqliteVecPackage(){const e=PLATFORM_VARIANTS[`${process.platform}-${process.arch}`];return e??null}
export { resolveSqliteVecPackage };
