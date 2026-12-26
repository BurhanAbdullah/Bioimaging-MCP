"""The client must learn why a tool refused, and see the caller's folder settings."""
from bioimagingmcp.mcp_client import call_tool


def test_refusal_reason_and_allowed_paths_reach_the_server(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    fasta = data / "a.fasta"
    fasta.write_text(">a\nACGT\n")
    arguments = {"path": str(fasta)}

    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(data))
    assert call_tool("sequence", "sequence_stats", arguments)["is_error"] is False

    (tmp_path / "elsewhere").mkdir()
    monkeypatch.setenv("BIOIMAGINGMCP_ALLOWED_PATHS", str(tmp_path / "elsewhere"))
    result = call_tool("sequence", "sequence_stats", arguments)
    assert result["is_error"] is True
    assert "allowed roots" in result["content"][0]["text"]
