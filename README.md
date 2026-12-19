# Rust CI Action

Run a complete Cargo workspace check on Linux x86_64. This composite action
uses the shared Rust setup action and downloads exact versions of the other
check tools with independently pinned SHA-256 values.

## Usage

Check out the caller's repository with `fetch-depth: 0` and
`persist-credentials: false`, then call `vhco-pro/rust-ci-action` at a full
released commit SHA. The action expects a committed `Cargo.lock` and exact
stable Rust version in `rust-toolchain.toml`. Use the consumer example in
[template-rust-app](https://github.com/vhco-pro/template-rust-app).

The job only needs `contents: read`. The action does not publish artifacts to
GitHub. The caller can upload the returned evidence directory.

```yaml
name: Rust checks

on: [push, pull_request]

permissions: {}

jobs:
  verify:
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: vhco-pro/rust-ci-action@8080db47472ada7361426e27ff5b4822682f3b51 # v0.1.0
        id: verify
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: rust-ci-evidence
          path: ${{ steps.verify.outputs.evidence-dir }}
          if-no-files-found: error
```

[Release v0.1.0](https://github.com/vhco-pro/rust-ci-action/releases/tag/v0.1.0)
passed its [hosted fixture workflow](https://github.com/vhco-pro/rust-ci-action/actions/runs/50425105129).

| Input | Default | Description |
| --- | --- | --- |
| `working-directory` | `.` | Cargo workspace root relative to checkout |
| `toolchain-file` | `rust-toolchain.toml` | Toolchain file relative to checkout |
| `min-line-coverage` | `80` | Minimum line coverage percentage (integer) |
| `source-scan` | `false` | Report-only Semgrep CE checks using the existing Docker engine |
| `deny-config` | empty | Cargo-deny config relative to the workspace. An existing `deny.toml` takes precedence over the shared default policy. |

Outputs are `rust-version` and `evidence-dir` (the workspace's
`target/ci-evidence` folder relative to checkout). Workspaces with mutually
exclusive features must adjust their feature design before using this shared
all-features contract.

## Checks

- Rustfmt, Clippy, Cargo metadata and builds, cargo-hack individual feature builds
- cargo-deny security advisories, licenses, dependency sources and ban rules, cargo-machete unused dependencies
- Cargo tests, Nextest plus LLVM coverage, and Rustdoc warnings
- Actionlint and Zizmor for committed workflow files, ShellCheck for shell scripts
- Gitleaks for complete reachable HEAD history and staged changes with redacted output
- CycloneDX JSON SBOM from the exact Cargo.lock, LCOV coverage output and optional Semgrep report

Project lint policy belongs in `Cargo.toml`. The action promotes Clippy warnings
to errors, including any project-configured pedantic policy. The default
dependency policy is in `tools/deny.toml`. The Semgrep profile is intentionally
narrow and informational, while scanner errors and empty scan coverage fail.

## Verification

The same scripts can run locally from the consumer repository after installing
its pinned Rust toolchain. Install the check binaries into `.tools/bin` with
`python3 <action-checkout>/scripts/install-tools.py --cache "$PWD/.tools/downloads" --bin-dir "$PWD/.tools/bin"`,
then run `PATH="$PWD/.tools/bin:$PATH" python3 <action-checkout>/scripts/verify.py`.
The script accepts corresponding `RUST_CI_WORKING_DIRECTORY`,
`RUST_CI_TOOLCHAIN_FILE`, `RUST_CI_MIN_LINE_COVERAGE`, `RUST_CI_SOURCE_SCAN` and
`RUST_CI_DENY_CONFIG` environment variables.

The action's own tests use a small CLI fixture and a deliberate failure. Run
`python3 -m unittest discover -s tests -p 'test_*.py'` for local utility checks.
