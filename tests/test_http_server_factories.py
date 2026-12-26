"""Deterministic coverage for built-in Streamable HTTP server factories."""
from __future__ import annotations

from bioimagingmcp_servers.bioimage import create_http_app as create_bioimage_http_app
from bioimagingmcp_servers.imagej import create_http_app as create_imagej_http_app


def test_bioimage_http_factory_uses_shared_transport(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "localhost")
    monkeypatch.delenv("BIOIMAGINGMCP_HTTP_MAX_CONCURRENCY", raising=False)
    app = create_bioimage_http_app()
    assert callable(app)


def test_imagej_http_factory_uses_shared_transport(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "localhost")
    monkeypatch.delenv("BIOIMAGINGMCP_HTTP_MAX_CONCURRENCY", raising=False)
    app = create_imagej_http_app()
    assert callable(app)


def test_imagej_http_factory_does_not_require_executable(monkeypatch):
    monkeypatch.setenv("BIOIMAGINGMCP_HTTP_ALLOWED_HOSTS", "localhost")
    monkeypatch.delenv("BIOIMAGINGMCP_IMAGEJ_EXECUTABLE", raising=False)
    monkeypatch.delenv("IMAGEJ_EXECUTABLE", raising=False)
    assert callable(create_imagej_http_app())
