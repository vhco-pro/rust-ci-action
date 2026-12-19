#!/usr/bin/env python3
"""Install the checksum-pinned Rust verification binaries on Linux x86_64."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import tarfile
import tempfile
import tomllib
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def read_toml(path):
    with path.open("rb") as file:
        return tomllib.load(file)


def verified_download(url, checksum, cache):
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError(f"Invalid SHA-256 pin for {url}")
    cache.mkdir(parents=True, exist_ok=True)
    destination = cache / checksum
    if not destination.exists():
        request = urllib.request.Request(url, headers={"User-Agent": "vhco-rust-template"})
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    shutil.copyfileobj(response, temporary)
                temporary.flush()
                if hashlib.sha256(temporary_path.read_bytes()).hexdigest() != checksum:
                    raise ValueError(f"Checksum mismatch: {url}")
                temporary.close()
                temporary_path.replace(destination)
            finally:
                temporary_path.unlink(missing_ok=True)
    if hashlib.sha256(destination.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Cached download has the wrong checksum: {destination}")
    return destination


def add_path(directory):
    if path_file := os.environ.get("GITHUB_PATH"):
        with open(path_file, "a", encoding="utf-8") as file:
            file.write(f"{directory}\n")


def extract_binary(archive, name, bin_dir):
    with tarfile.open(archive, "r:*") as tar:
        members = [member for member in tar.getmembers() if member.isfile() and Path(member.name).name == name]
        if len(members) != 1:
            raise ValueError(f"Expected exactly one {name} executable in {archive}")
        with tar.extractfile(members[0]) as source, tempfile.NamedTemporaryFile(dir=bin_dir, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            try:
                shutil.copyfileobj(source, temporary)
                temporary.close()
                temporary_path.chmod(0o755)
                temporary_path.replace(bin_dir / name)
            finally:
                temporary_path.unlink(missing_ok=True)


def check_setup(cache, bin_dir):
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise ValueError("Full check-tool pins currently cover Linux x86_64")
    tools = read_toml(ROOT / "tools/check-tools.toml")["tools"]
    bin_dir.mkdir(parents=True, exist_ok=True)
    for tool in tools:
        tag = tool["tag"].format(version=tool["version"])
        asset = tool["asset"].format(version=tool["version"])
        url = f"https://github.com/{tool['repository']}/releases/download/{tag}/{asset}"
        print(f"Installing {tool['name']} {tool['version']}", flush=True)
        archive = verified_download(url, tool["sha256"], cache)
        extract_binary(archive, tool["name"], bin_dir)
    add_path(bin_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    state = Path(os.environ.get("RUNNER_TEMP", Path.cwd() / ".tools"))
    if "RUNNER_TEMP" in os.environ:
        state = state / "vhco-rust-ci"
    parser.add_argument("--cache", type=Path, default=state / "downloads")
    parser.add_argument("--bin-dir", type=Path, default=state / "bin")
    args = parser.parse_args()
    check_setup(args.cache.resolve(), args.bin_dir.resolve())


if __name__ == "__main__":
    main()
