import hashlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify

spec = importlib.util.spec_from_file_location("installer", ROOT / "scripts/install-tools.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InputTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {
            "GITHUB_WORKSPACE": str(ROOT),
            "RUST_CI_WORKING_DIRECTORY": "tests/fixture",
            "RUST_CI_TOOLCHAIN_FILE": "tests/fixture/rust-toolchain.toml",
            "RUST_CI_DENY_CONFIG": "",
            "RUST_CI_MIN_LINE_COVERAGE": "80",
            "RUST_CI_SOURCE_SCAN": "false",
        }

    def test_clean_fixture_uses_shared_policy(self):
        with patch.dict(os.environ, self.inputs):
            config = verify.configuration()
        self.assertEqual(config.workspace, ROOT / "tests/fixture")
        self.assertEqual(config.evidence, config.workspace / "target/ci-evidence")
        self.assertEqual(config.deny, ROOT / "tools/deny.toml")

    def test_bad_values_are_rejected(self):
        for name, value in [("RUST_CI_MIN_LINE_COVERAGE", "101"), ("RUST_CI_SOURCE_SCAN", "yes"), ("RUST_CI_WORKING_DIRECTORY", "../")]:
            with self.subTest(name=name), patch.dict(os.environ, {**self.inputs, name: value}):
                with self.assertRaises(ValueError):
                    verify.configuration()


class InstallerTests(unittest.TestCase):
    def test_cached_checksum_is_verified(self):
        data = b"fixture"
        checksum = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            asset = cache / checksum
            asset.write_bytes(data)
            self.assertEqual(installer.verified_download("unused", checksum, cache), asset)
            asset.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                installer.verified_download("unused", checksum, cache)

    def test_only_named_binary_is_extracted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "fixture.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                for name, data in [("release/tool", b"utility"), ("release/README", b"docs")]:
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    tar.addfile(entry, io.BytesIO(data))
            installer.extract_binary(archive, "tool", root)
            self.assertEqual((root / "tool").read_bytes(), b"utility")
            self.assertFalse((root / "README").exists())
            with self.assertRaises(ValueError):
                installer.extract_binary(archive, "missing", root)
