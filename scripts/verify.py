#!/usr/bin/env python3
"""Run the Rust and Git repository checks in a caller's workspace."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import re
import subprocess

ACTION = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Config:
    root: Path
    workspace: Path
    toolchain: Path
    deny: Path
    minimum: str
    source_scan: bool

    @property
    def evidence(self):
        return self.workspace / "target/ci-evidence"


def relative_path(root, value, name):
    if not value or Path(value).is_absolute() or any(char in value for char in "\r\n\0"):
        raise ValueError(f"{name} must be a nonempty relative path")
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{name} must remain within the checkout")
    return path


def configuration():
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise ValueError("Rust CI requires a Linux x86_64 runner")
    caller = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd())).resolve()
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=caller, text=True).strip()).resolve()
    workspace = relative_path(root, os.environ.get("RUST_CI_WORKING_DIRECTORY", "."), "working-directory")
    toolchain = relative_path(root, os.environ.get("RUST_CI_TOOLCHAIN_FILE", "rust-toolchain.toml"), "toolchain-file")
    for path in (workspace / "Cargo.toml", workspace / "Cargo.lock", toolchain):
        if not path.is_file():
            raise ValueError(f"Required file missing: {path}")
    deny_value = os.environ.get("RUST_CI_DENY_CONFIG", "")
    default_deny = workspace / "deny.toml"
    deny = relative_path(workspace, deny_value, "deny-config") if deny_value else (default_deny if default_deny.is_file() else ACTION / "tools/deny.toml")
    if not deny.is_file():
        raise ValueError(f"Cargo-deny configuration missing: {deny}")
    minimum = os.environ.get("RUST_CI_MIN_LINE_COVERAGE", "80")
    if not re.fullmatch(r"(?:0|[1-9][0-9]?|100)", minimum):
        raise ValueError("min-line-coverage must be an integer from 0 to 100")
    source_scan = os.environ.get("RUST_CI_SOURCE_SCAN", "false")
    if source_scan not in {"true", "false"}:
        raise ValueError("source-scan must be true or false")
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"], cwd=root, text=True).strip() != "false":
        raise ValueError("Complete checkout history is required for Gitleaks (fetch-depth: 0)")
    return Config(root, workspace, toolchain, deny, minimum, source_scan == "true")


def run(cwd, *args, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def heading(title):
    print(f"\n== {title} ==", flush=True)


def tracked(root):
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return [Path(os.fsdecode(value)) for value in raw.split(b"\0") if value]


def repository_checks(config):
    heading("Workflow and shell checks")
    files = [path for path in tracked(config.root) if (config.root / path).is_file()]
    workflows = [str(path) for path in files if path.suffix in {".yml", ".yaml"} and ".github/workflows/" in path.as_posix()]
    actions = [str(path) for path in files if path.name in {"action.yml", "action.yaml"}]
    scripts = [str(path) for path in files if path.suffix == ".sh" or path.parts[0] == ".githooks"]
    if workflows:
        run(config.root, "actionlint", *workflows)
    if scripts:
        run(config.root, "shellcheck", *scripts)
    if workflows or actions:
        run(config.root, "zizmor", "--offline", *workflows, *actions)
    heading("Secret scan (complete reachable HEAD history and staged changes)")
    run(config.root, "gitleaks", "git", "--log-opts=HEAD", "--redact", "--no-banner", ".")
    run(config.root, "gitleaks", "git", "--pre-commit", "--staged", "--redact", "--no-banner", ".")


def source_scan(config):
    heading("Rust source security review")
    image = 'semgrep/semgrep:1.189.0@sha256:2408c330d17e5454690bb878ecbe48161ca20dca131c763128f0dc4b01e27d40'
    result = config.evidence / "semgrep.json"
    rules = ACTION / "tools/semgrep-rust.yml"
    with result.open("w", encoding="utf-8") as output:
        run(config.workspace, "docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--volume", f"{config.workspace}:/src:ro", "--volume", f"{rules}:/rules.yml:ro", image, "semgrep", "scan",
            "--config", "/rules.yml", "--include", "*.rs", "--exclude", "target", "--exclude", ".tools",
            "--metrics", "off", "--disable-version-check", "--strict", "--json", "/src", stdout=output)
    report = json.loads(result.read_text(encoding="utf-8"))
    scanned = report.get("paths", {}).get("scanned", [])
    if report.get("errors") or not scanned:
        raise ValueError("Semgrep coverage incomplete")
    print(f"Semgrep reviewed {len(scanned)} files with {len(report.get('results', []))} findings")


def verify(config):
    workspace = config.workspace
    config.evidence.mkdir(parents=True, exist_ok=True)
    heading("Formatting and locked dependencies")
    run(workspace, "cargo", "fmt", "--all", "--", "--check")
    run(workspace, "cargo", "metadata", "--locked", "--format-version", "1", stdout=subprocess.DEVNULL)
    heading("Clippy (default and all features)")
    run(workspace, "cargo", "clippy", "--locked", "--workspace", "--all-targets", "--", "-D", "warnings")
    run(workspace, "cargo", "clippy", "--locked", "--workspace", "--all-targets", "--all-features", "--", "-D", "warnings")
    heading("Individual Cargo feature builds")
    run(workspace, "cargo", "hack", "check", "--locked", "--workspace", "--each-feature", "--all-targets")
    heading("Dependency security, licenses and sources")
    run(workspace, "cargo", "deny", "--locked", "--workspace", "--all-features", "--config", str(config.deny), "check")
    run(workspace, "cargo", "machete")
    heading("Tests and coverage")
    run(workspace, "cargo", "test", "--locked", "--workspace", "--all-targets")
    coverage = config.evidence / "lcov.info"
    run(workspace, "cargo", "llvm-cov", "nextest", "--locked", "--workspace", "--all-features", "--all-targets",
        "--no-tests=fail", "--fail-under-lines", config.minimum, "--lcov", "--output-path", str(coverage))
    run(workspace, "cargo", "test", "--locked", "--workspace", "--all-features", "--doc")
    heading("Documentation and build")
    run(workspace, "cargo", "doc", "--locked", "--workspace", "--all-features", "--no-deps", env={**os.environ, "RUSTDOCFLAGS": "-D warnings"})
    run(workspace, "cargo", "build", "--locked", "--workspace", "--all-targets")
    repository_checks(config)
    heading("Cargo dependency SBOM")
    sbom = config.evidence / "sbom.cdx.json"
    run(workspace, "syft", "scan", "file:Cargo.lock", "--source-name", "cargo-workspace-lock",
        "--override-default-catalogers", "rust-cargo-lock-cataloger", "-o", f"cyclonedx-json={sbom}",
        env={**os.environ, "SYFT_CHECK_FOR_APP_UPDATE": "false"})
    value = json.loads(sbom.read_text(encoding="utf-8"))
    if value.get("bomFormat") != "CycloneDX" or not any(component.get("type") == "library" and component.get("version") for component in value.get("components", [])):
        raise ValueError("Expected a CycloneDX SBOM with Cargo package components")
    if not coverage.is_file() or coverage.stat().st_size == 0:
        raise ValueError("Coverage evidence missing")
    if config.source_scan:
        source_scan(config)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", action="store_true", help="Validate inputs without running checks")
    args = parser.parse_args()
    config = configuration()
    if args.validate:
        return
    verify(config)
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"evidence-dir={config.evidence.relative_to(config.root).as_posix()}\n")


if __name__ == "__main__":
    main()
