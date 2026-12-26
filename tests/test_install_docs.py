"""The PyPI name "bioimagingmcp" belongs to another project, so no page or message may send people there."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_install_commands_point_to_this_repository():
    files = [ROOT / "README.md", *(ROOT / "docs").glob("*.html"), *(ROOT / "docs").glob("*.md"), *(ROOT / "src").rglob("*.py")]
    wrong = []
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            for found in re.findall(r"pip install ['\"]?bioimagingmcp[^<`]*", line):
                if "git+https://github.com/BurhanAbdullah/Bioimaging-MCP" not in found and "does not install this one" not in line:
                    wrong.append((path.name, found[:80]))
    assert not wrong, wrong
