import pytest

from bioimagingmcp_servers import bioimage, imagej


def test_bioimage_uses_shared_allowed_root_policy(monkeypatch, tmp_path):
    approved = tmp_path / "approved"
    approved.mkdir()
    image = approved / "image.tif"
    image.write_bytes(b"image")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(approved))
    assert bioimage._require_path(str(image)) == image.resolve()


def test_bioimage_rejects_outside_path(monkeypatch, tmp_path):
    approved = tmp_path / "approved"
    approved.mkdir()
    outside = tmp_path / "outside.tif"
    outside.write_bytes(b"image")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(approved))
    with pytest.raises(PermissionError, match="outside configured"):
        bioimage._require_path(str(outside))


def test_imagej_rejects_outside_image_before_execution(monkeypatch, tmp_path):
    approved = tmp_path / "approved"
    approved.mkdir()
    image = tmp_path / "outside.tif"
    macro = tmp_path / "outside.ijm"
    image.write_bytes(b"image")
    macro.write_text("print('test');", encoding="utf-8")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(approved))
    monkeypatch.setenv("BIOIMAGINGMCP_IMAGEJ_EXECUTABLE", "/usr/bin/fiji")
    with pytest.raises(PermissionError, match="outside configured"):
        imagej._resolve_inputs(str(image), str(macro))


def test_imagej_resolves_both_inputs_inside_approved_root(monkeypatch, tmp_path):
    image = tmp_path / "image.tif"
    macro = tmp_path / "macro.ijm"
    image.write_bytes(b"image")
    macro.write_text("print('test');", encoding="utf-8")
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(tmp_path))
    assert imagej._resolve_inputs(str(image), str(macro)) == (image.resolve(), macro.resolve())
