import os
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
