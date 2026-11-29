"""Sequence, class and schema diagrams as one offline page to look at.

``--formats html`` writes the drawing inline in the editor's light chrome,
with zoom controls and a Download menu holding every file the diagram
exports; nothing is fetched, and nothing in a download can end the page's
script early.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from infragram.cli.user.sequence import main as sequence_main
from infragram.cli.user.uml import classes_main, erd_main
from infragram.exports.diagram_page import render_diagram_page

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
EXAMPLES = ROOT / "examples"


def _downloads(page: str) -> dict:
    found = re.search(r'<script type="application/json" id="downloads">(.*?)</script>', page, re.S)
    assert found
    return json.loads(found.group(1))


@pytest.mark.parametrize(
    ("main", "example", "kind", "json_name"),
    [
        (sequence_main, "system_design_request_flow.py", "Sequence diagram", ".sequence.json"),
        (classes_main, "system_design_classes.py", "Class diagram", ".classes.json"),
        (erd_main, "system_design_schema.py", "Schema", ".erd.json"),
    ],
)
def test_the_commands_write_a_page_with_every_download(
    tmp_path: Path, main, example: str, kind: str, json_name: str
) -> None:
    assert main([str(EXAMPLES / example), "--formats", "html", "--output-dir", str(tmp_path)]) == 0
    (written,) = tmp_path.glob("*.html")
    page = written.read_text(encoding="utf-8")
    assert f'<span class="kind">{kind}</span>' in page
    assert page.count("<svg") >= 1 and 'id="sheet"' in page
    downloads = _downloads(page)
    assert set(downloads) == {"svg", "png", "mermaid", "drawio", "json"}
    assert downloads["json"]["name"].endswith(json_name)
    assert "<mxfile" in downloads["drawio"]["text"] and json.loads(downloads["json"]["text"])
    assert 'data-kind="png"' in page and 'aria-haspopup="menu"' in page
    # offline: no script, stylesheet or font is fetched from anywhere
    assert not re.search(r'(src|href)="https?:', page)


def test_a_download_cannot_close_the_script_it_rides_in() -> None:
    page = render_diagram_page(
        slug="x",
        title="A </script> title",
        kind="Schema",
        svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>',
        texts={"mermaid": 'erDiagram\n  a ||--o{ b : "</script><b>"\n'},
    )
    assert page.count("</script>") == 2  # the data block's and the code's own
    assert _downloads(page)["mermaid"]["text"].endswith('"</script><b>"\n')
    assert "<title>A &lt;/script&gt; title</title>" in page
    assert "drawio" not in _downloads(page)  # only what was given, besides SVG and PNG


def test_a_comment_opener_in_a_download_cannot_swallow_the_page_script() -> None:
    page = render_diagram_page(
        slug="x",
        title="t",
        kind="Sequence diagram",
        svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>',
        texts={"mermaid": "sequenceDiagram\n  a->>b: <!-- <script> x\n"},
    )
    found = re.search(r'id="downloads">(.*?)</script>', page, re.S)
    assert found
    # every < is written as its escape: no </script> and no <!-- in the block
    assert "<" not in found.group(1)
    assert _downloads(page)["mermaid"]["text"].endswith("<!-- <script> x\n")
