import os
import subprocess
import sys
from pathlib import Path

import pytest

from receipt_b import windows_paths


@pytest.mark.skipif(os.name != "nt", reason="Native drive alias behavior is Windows-specific")
def test_ascii_alias_keeps_file_identity_and_cleans_only_its_owned_mapping():
    source = windows_paths.ROOT / "configs" / "experiment.json"
    alias = windows_paths.native_path(source)
    try:
        assert alias.isascii()
        assert Path(alias).read_bytes() == source.read_bytes()
        letter = windows_paths._mapping
        if letter:
            assert windows_paths._mapping_matches(letter)
    finally:
        windows_paths._cleanup()
    if not str(source).isascii():
        assert windows_paths._mapping is None


@pytest.mark.skipif(os.name != "nt", reason="Native drive alias behavior is Windows-specific")
def test_library_imported_from_another_project_maps_that_services_workspace(tmp_path):
    workspace = tmp_path / "联调服务"
    directory = workspace / "models" / "ocr"
    directory.mkdir(parents=True)
    (directory / "marker.json").write_text('{"check":"same file"}', encoding="utf-8")
    source_package_root = str(Path(windows_paths.__file__).resolve().parent.parent)
    code = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from receipt_b import windows_paths
try:
    alias = windows_paths.native_path(Path('models/ocr/marker.json'))
    assert alias.isascii()
    assert Path(alias).read_text(encoding='utf-8') == '{"check":"same file"}'
finally:
    windows_paths._cleanup()
assert windows_paths._mapping is None
"""
    completed = subprocess.run([sys.executable, "-I", "-c", code, source_package_root],
                               cwd=workspace, capture_output=True, encoding="utf-8", errors="replace")
    assert completed.returncode == 0, completed.stderr
