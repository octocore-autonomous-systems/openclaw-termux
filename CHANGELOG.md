# Changelog

All notable changes to this project are documented here. Version 1 has no tagged releases.

## Unreleased

### Changed

- The vendored patcher now matches the one in use on JARVIS (the 2026-11-26 Forge patch set, sha256
  `2b8f4de6c8aa541bfe41583a7566b80655ac91e19359fb848f8b6b6b3ba60681`). It adds the minified-dist
  forms of the earlier patches and six patch types: `backup` (backup archive publication), `pidns`
  (PID-namespace identity), `vtab` (state-upgrade copy of virtual tables), `preserve` (state-upgrade
  swap without `link(2)`), `vecload` (sqlite-vec platform resolution) and `vecnative` (an Android
  build of sqlite-vec's `vec0`). It reports a type as `upstream` when a release already fixes it.
- The synthetic test package carries anchors for every patch type, and a new test checks that every
  patched module still parses.
- OpenClaw 2026.12.15 support (patcher sha256
  `7f67796328d6e79c1ceeed05ca8d3679002fb1338b20c770639680abf3fd232a`): the `lifecycle` patch also
  recognizes 2026.12's gateway restart owner check, which reads the owner lease through the
  update-time startup state (`OPENCLAW_UPDATE_IN_PROGRESS`). Synthetic minified 2026.11 and 2026.12
  lifecycle forms are tested, and CI checks the patch set against 2026.12.15 as well as 2026.10.4.
- New patch type `archive` (patcher sha256
  `20764a893ee9832af1eca59208008f750ab264acedd4590327ecafcad6fffa30`): on Android, OpenClaw
  publishes transcript archives by rename when hard links are refused. Without it, cold storage of
  idle chats, on by default, fails every minute. An existing archive is never replaced.
  `openclaw-update` now copies cold archives into its rehearsal, because the database refers to
  them. The Termux-only apply test fetches the sqlite-vec platform package that 2026.12 needs.
- The real-release check expects each release's own set of needed patch types, and its fail-closed
  tests use anchors from readable and minified releases alike.

### Added

- `update/openclaw-update`, the update script in use on JARVIS, moved in byte-for-byte and then
  changed: after stopping the gateway and before `doctor --fix`, it releases database leases whose
  owner process is provably gone. This covers a PID that Android gave to another app after a reboot,
  which OpenClaw takes for a live owner. Leases of live or unknown owners are kept, and
  released rows are recorded in `~/.cache/openclaw-update/released-leases/`. New option
  `--release-dead-leases [--dry-run]` runs only that step.
- Design document for v1 ([docs/design.md](docs/design.md)): paths, command surface and exit codes,
  staged update, health gate, rollback, snapshots and state pairing, doctor, and testing.
- The Android patch set `patch/openclaw-patch-android`, moved in byte-for-byte (sha256
  `47522583f17ec9472a9065bb7874c03193e97699f94b120b7675a27821661661`), with a verifying wrapper that
  refuses to run a modified copy.
- CLI skeleton `bin/openclaw-termux`. Every command currently reports "not implemented yet".
- Fake-prefix test harness: stub `sv`, `openclaw` and `npm` over a synthetic OpenClaw package that
  carries the patcher's real anchors.
- Tests: patcher integrity, check, apply, idempotency and fail-closed behaviour, CLI, harness, an
  opt-in check against a real OpenClaw release, and a Termux-only test that applies the full patch
  set, including the native relink, to a staged copy of a real release.
- CI: shellcheck, unit and fake-prefix tests, and the real-release patch check, alongside the existing
  secret scan, Markdown lint and LICENSE check.
- README, MPL-2.0 `LICENSE`.
