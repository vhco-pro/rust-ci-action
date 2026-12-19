# Repository instructions

Read the personal conventions at
https://github.com/vhco-pro/docs/blob/bde4301e1da4e73f3fb564a1323dcaa6310819f0/AGENTS.md
and follow the relevant task routes there. Before changing the action, read
coding, testing, GitHub Actions, delivery and repository-security. Release
changes follow shared delivery. Preserve the release and checksum pins.

## Product profile

The Rust CI composite action runs blocking source and repository checks on a
caller-owned Cargo workspace. It uses the setup-rust-action component for Rust
and installs exact checksum-pinned utilities itself.

## Local verification

- Run `python3 -m unittest discover -s tests -p 'test_*.py'`.
- Run actionlint over `.github/workflows/`.
- The hosted test invokes the real composite action against `tests/fixture`,
  verifies CI evidence and requires a deliberately malformed fixture to fail.
- Keep the caller checkout read-only except build, report and tool cache paths.

## Repository maintenance

Use the [maintenance settings](.vh-adlc/maintenance.yaml) for this repository.
The owner has opted in to vh-adlc enabling the applicable GitHub security settings.
