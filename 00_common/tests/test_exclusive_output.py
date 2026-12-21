import hashlib

import pytest

from graal_common.io import filesystem
from graal_common.io.filesystem import atomic_output_directory


@pytest.mark.parametrize("size", [0, 2 * 1024 * 1024 + 17])
def test_streamed_sha256_matches_file_bytes_on_python_310(tmp_path, monkeypatch, size):
    source = tmp_path / "input.bin"
    payload = b"x" * size
    source.write_bytes(payload)
    monkeypatch.delattr(hashlib, "file_digest", raising=False)
    assert filesystem.sha256_file(source) == hashlib.sha256(payload).hexdigest()


def test_output_guard_protects_input_directories_and_links(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    link = source / "input"
    target = tmp_path / "target"
    target.touch()
    link.symlink_to(target)
    for path in (source, link):
        with pytest.raises(ValueError, match="output directory.*input"):
            filesystem.ensure_output_preserves_inputs(source, [path])


def test_exclusive_output_reservation_prevents_competing_writer(tmp_path):
    destination = tmp_path / "study"
    with atomic_output_directory(destination, overwrite=False) as stage:
        (stage / "result").write_text("first")
        with pytest.raises(FileExistsError):
            with atomic_output_directory(destination, overwrite=False):
                pytest.fail("competing output writer entered")
    assert (destination / "result").read_text() == "first"
    with pytest.raises(FileExistsError):
        with atomic_output_directory(destination, overwrite=False):
            pytest.fail("existing study was overwritten")
    assert (destination / "result").read_text() == "first"


def test_failed_exclusive_output_removes_only_its_empty_reservation(tmp_path):
    destination = tmp_path / "study"
    with pytest.raises(RuntimeError):
        with atomic_output_directory(destination, overwrite=False):
            raise RuntimeError("failure")
    assert not destination.exists()
    with pytest.raises(RuntimeError):
        with atomic_output_directory(destination, overwrite=False):
            (destination / "foreign").write_text("preserve")
            raise RuntimeError("failure")
    assert (destination / "foreign").read_text() == "preserve"


def test_staging_creation_failure_releases_exclusive_reservation(tmp_path, monkeypatch):
    destination = tmp_path / "study"

    def fail_to_stage(**kwargs):
        raise OSError("no space for staging")

    monkeypatch.setattr(filesystem.tempfile, "mkdtemp", fail_to_stage)
    with pytest.raises(OSError, match="no space for staging"):
        with atomic_output_directory(destination, overwrite=False):
            pytest.fail("staging should have failed")
    assert not destination.exists()
