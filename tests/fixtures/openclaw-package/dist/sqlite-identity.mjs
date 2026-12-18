// Synthetic stand-in for OpenClaw's SQLite file identity birthtime gate (test fixture).
const useDatabaseBirthtime = process.platform !== "linux";
export { useDatabaseBirthtime };
