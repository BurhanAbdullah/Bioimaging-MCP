import os

import pytest

from bioimagingmcp.path_policy import allowed_roots, resolve_allowed_file


def test_default_root_is_home(monkeypatch, tmp_path):
    monkeypatch.delenv("BIOIMAGINGMCP_ALLOWED_PATHS", raising=False)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    assert allowed_roots() == (tmp_path.resolve(),)


def test_multiple_roots_are_canonical_and_deduplicated(monkeypatch, tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", os.pathsep.join([str(first), str(second), str(first)]))
    assert allowed_roots() == (first.resolve(), second.resolve())


def test_empty_or_missing_root_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", f"{tmp_path}{os.pathsep}")
    with pytest.raises(ValueError, match="non-empty"):
        allowed_roots()
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="unavailable"):
        allowed_roots()


def test_non_directory_root_is_rejected(monkeypatch, tmp_path):
    file_path = tmp_path / "not-a-directory"
    file_path.write_text("x", encoding="utf-8")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(file_path))
    with pytest.raises(ValueError, match="not a directory"):
        allowed_roots()


def test_resolves_file_inside_approved_root(monkeypatch, tmp_path):
    root = tmp_path / "approved"
    root.mkdir()
    target = root / "image.tif"
    target.write_bytes(b"image")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(root))
    assert resolve_allowed_file(target) == target.resolve()


def test_rejects_file_outside_approved_root(monkeypatch, tmp_path):
    root = tmp_path / "approved"
    root.mkdir()
    outside = tmp_path / "outside.tif"
    outside.write_bytes(b"image")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(root))
    with pytest.raises(PermissionError, match="outside configured"):
        resolve_allowed_file(outside)


def test_rejects_symlink_escape(monkeypatch, tmp_path):
    root = tmp_path / "approved"
    root.mkdir()
    outside = tmp_path / "outside.tif"
    outside.write_bytes(b"image")
    link = root / "linked.tif"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable on this platform")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(root))
    with pytest.raises(PermissionError, match="outside configured"):
        resolve_allowed_file(link)
