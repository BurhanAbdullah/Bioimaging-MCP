from bioimagingmcp_servers.bioimage import create_server as create_bioimage
from bioimagingmcp_servers.imagej import create_server as create_imagej
from bioimagingmcp_servers.llm import create_server as create_llm


def test_all_installable_server_factories_initialize():
    for factory in (create_bioimage, create_imagej, create_llm):
        server = factory()
        assert server is not None


def test_bioimage_rejects_invalid_element_limit(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOIMAGINGMCP_MAX_IMAGE_ELEMENTS", "0")
    path = tmp_path / "image.tif"
    path.write_bytes(b"not-a-real-tiff")
    from bioimagingmcp_servers.bioimage import _load_image
    import pytest
    with pytest.raises(ValueError, match="must be positive"):
        _load_image(path)


def test_bioimage_rejects_decoded_byte_limit(monkeypatch, tmp_path):
    import numpy as np
    import pytest
    import tifffile
    from bioimagingmcp_servers.bioimage import _load_image

    path = tmp_path / "image.tif"
    tifffile.imwrite(path, np.array([[1, 2], [3, 4]], dtype=np.uint16))
    monkeypatch.setenv("BIOIMAGINGMCP_MAX_DECODED_BYTES", "7")
    with pytest.raises(ValueError, match="BIOIMAGINGMCP_MAX_DECODED_BYTES"):
        _load_image(path)


def test_imagej_macro_requires_configured_executable(monkeypatch, tmp_path):
    monkeypatch.delenv("BIOIMAGINGMCP_IMAGEJ_EXECUTABLE", raising=False)
    monkeypatch.delenv("IMAGEJ_EXECUTABLE", raising=False)
    path = tmp_path / "image.tif"
    macro = tmp_path / "macro.ijm"
    path.write_bytes(b"x")
    macro.write_text("print('x');", encoding="utf-8")
    server = create_imagej()
    assert server is not None


def test_imagej_timeout_is_structured_and_child_env_is_allowlisted(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOIMAGINGMCP_LLM_API_KEY", "do-not-leak")
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-leak")
    monkeypatch.setenv("IMAGEJ_SAFE_OPTION", "keep")
    monkeypatch.setenv("JAVA_TOOL_OPTIONS", "-Dunsafe=true")
    monkeypatch.setenv("LD_PRELOAD", "/tmp/unsafe.so")
    monkeypatch.setenv("PATH", "/safe/bin")
    image = tmp_path / "image.tif"
    macro = tmp_path / "macro.ijm"
    image.write_bytes(b"x")
    macro.write_text("print('x');", encoding="utf-8")

    import subprocess
    from bioimagingmcp_servers import imagej

    seen = {}

    def fake_run(*args, **kwargs):
        seen["env"] = kwargs["env"]
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=kwargs["timeout"], output="partial", stderr="err")

    monkeypatch.setattr(imagej.subprocess, "run", fake_run)
    value = imagej._run_macro("/usr/bin/fiji", image, macro, 3)
    assert value["timed_out"] is True
    assert value["returncode"] is None
    assert seen["env"]["PATH"] == "/safe/bin"
    assert "IMAGEJ_SAFE_OPTION" not in seen["env"]
    assert "JAVA_TOOL_OPTIONS" not in seen["env"]
    assert "LD_PRELOAD" not in seen["env"]
    assert "BIOIMAGINGMCP_LLM_API_KEY" not in seen["env"]
    assert "OPENAI_API_KEY" not in seen["env"]


def test_llm_requires_credentials(monkeypatch):
    import pytest
    from bioimagingmcp.llm import OpenAICompatibleProvider, ProviderConfig

    monkeypatch.delenv("BIOIMAGINGMCP_LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider = OpenAICompatibleProvider(
        ProviderConfig("test", "https://example.org/v1", "BIOIMAGINGMCP_LLM_API_KEY")
    )
    with pytest.raises(RuntimeError, match="API_KEY"):
        provider._headers()


def test_llm_rejects_unsafe_base_urls(monkeypatch):
    import pytest
    from bioimagingmcp.llm import OpenAICompatibleProvider, ProviderConfig

    for value in ("file:///etc/passwd", "ftp://example.org/v1", "https://user:pass@example.org/v1"):
        with pytest.raises(ValueError, match=r"HTTP\(S\) URL"):
            OpenAICompatibleProvider(ProviderConfig("test", value))


def test_llm_http_errors_do_not_echo_provider_body(monkeypatch):
    import urllib.error
    import pytest
    from bioimagingmcp.llm import OpenAICompatibleProvider, ProviderConfig

    provider = OpenAICompatibleProvider(
        ProviderConfig("test", "https://example.org/v1", "BIOIMAGINGMCP_LLM_API_KEY"),
        api_key="secret",
    )

    class FakeOpener:
        def open(self, *args, **kwargs):
            raise urllib.error.HTTPError(
                url="https://example.org/v1/models",
                code=401,
                msg="Unauthorized",
                hdrs=None,
                fp=None,
            )

    provider._opener = FakeOpener()
    with pytest.raises(RuntimeError, match=r"LLM HTTP 401") as excinfo:
        provider.request("models", retries=0)
    assert "Unauthorized" not in str(excinfo.value)
    assert "secret" not in str(excinfo.value)


def test_llm_timeout_is_sanitized(monkeypatch):
    import socket
    import pytest
    from bioimagingmcp.llm import OpenAICompatibleProvider, ProviderConfig

    provider = OpenAICompatibleProvider(
        ProviderConfig("test", "https://example.org/v1", "BIOIMAGINGMCP_LLM_API_KEY"),
        api_key="secret",
    )

    class FakeOpener:
        def open(self, *args, **kwargs):
            raise socket.timeout("sensitive socket details")

    provider._opener = FakeOpener()
    with pytest.raises(RuntimeError, match="LLM endpoint unavailable") as excinfo:
        provider.request("models", retries=0)
    assert "sensitive socket details" not in str(excinfo.value)
    assert "secret" not in str(excinfo.value)
