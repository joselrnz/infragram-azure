"""A column of like rows lays out as a table.

Rows an author declares (``.row()``) and stacks in a column, each holding the
same number of children of the same kinds, were each laid out on their own:
the disaster recovery comparison came out with its five rows starting at
different x and at different widths, so it did not read as the table it is.
They now share their slots: every row as wide as the others, each child in
the column every row has it in, a card or frame as wide as its column.
"""

from __future__ import annotations

from infragram.author import Diagram, Edge
from infragram.exports.render import _scene_for
from infragram.nodes import Box, Group, reset_ids
from infragram.nodes.frames import generic
from infragram.nodes.infragram import compute, databases, identity


def _scene(rows: list[tuple[str, int, str]], *, direction: str = "down", declared: bool = True):
    reset_ids()
    with Diagram("Table", "Rows alike.", slug="table", direction=direction) as diagram:
        for index, (label, servers, caption) in enumerate(rows):
            row = Group(f"Row {index}")
            with row.row().keep_order() if declared else row:
                Box(label)
                user = identity.PublicUsers("Users")
                with generic.Region(f"Region {'x' * index}").row().keep_order() as region:
                    for _ in range(servers):
                        compute.VirtualMachine("App server")
                    databases.GenericDatabase("Database")
            user >> Edge(caption) >> region
    return _scene_for(diagram.to_project())


def _rows(scene):
    return [cluster for cluster in scene.root.children]


def test_like_rows_share_their_left_edge_width_and_columns() -> None:
    scene = _scene(
        [
            ("Short", 2, "a"),
            ("A much longer meaning than the first", 2, "a caption wider than most"),
            ("Mid-length words", 2, "b"),
        ]
    )
    rows = _rows(scene)
    assert len({row.x for row in rows}) == 1, [row.x for row in rows]
    assert len({row.width for row in rows}) == 1, [row.width for row in rows]
    for column in range(3):
        cells = [row.children[column] for row in rows]
        centres = {cell.x + cell.width // 2 for cell in cells}
        assert len(centres) == 1, (column, [(c.x, c.width) for c in cells])
    # the label boxes and the region frames take their column's width
    assert len({row.children[0].width for row in rows}) == 1
    assert len({row.children[2].width for row in rows}) == 1


def test_unlike_rows_lay_out_as_before() -> None:
    """A row with another number of children is no table: each row keeps
    its own width."""
    reset_ids()
    with Diagram("Mixed", "Rows unlike.", slug="mixed", direction="down") as diagram:
        with Group("One").row().keep_order():
            Box("Short")
            identity.PublicUsers("Users")
        with Group("Two").row().keep_order():
            Box("A much longer meaning than the first")
            identity.PublicUsers("Users")
            compute.VirtualMachine("App server")
    rows = _rows(_scene_for(diagram.to_project()))
    assert rows[0].width != rows[1].width


def test_rows_nobody_declared_are_left_alone() -> None:
    scene = _scene(
        [("Short", 2, "a"), ("A much longer meaning than the first", 2, "b")], declared=False
    )
    rows = _rows(scene)
    assert all(row._table is None for row in rows)
