"""export:set rebuilds the diagram folders it wrote, and only those.

Running a set again is how its README rebuilds it. A diagram folder the set
wrote, untouched since, is replaced without --force, as an export replaces
its own files; one edited since (a file added by hand) is still refused.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from infragram.cli.user.export_set import main
from infragram.paths import plugin_root

EXAMPLE = plugin_root() / "examples" / "azure_tenant_to_vm.py"


def test_a_set_rebuilds_the_folders_it_wrote_and_only_those(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setenv("INFRAGRAM_CACHE", str(tmp_path / "cache"))
    folder = tmp_path / "diagrams"
    folder.mkdir()
    shutil.copy(EXAMPLE, folder / "estate.py")
    options = [str(folder), "--formats", "template", "--passes", "0", "--no-prices"]
    assert main(options) == 0, capsys.readouterr().err
    assert main(options) == 0, capsys.readouterr().err
    (drawn,) = [path for path in folder.iterdir() if path.is_dir()]
    (drawn / "notes.txt").write_text("mine\n", encoding="utf-8")
    capsys.readouterr()
    assert main(options) == 2
    assert "refusing to replace" in capsys.readouterr().err
    assert (drawn / "notes.txt").is_file(), "the edited folder is kept"
