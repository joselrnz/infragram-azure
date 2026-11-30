"""The MCP server as a client outside the project meets it.

Held here:

- the work folder: ``--workdir``, then ``INFRAGRAM_WORKDIR``, then the start
  folder; relative paths are read against it, absolute paths are taken as
  given, and every answer names files by absolute path. Claude Desktop starts
  a server in a folder the user never picks, so the start folder alone put
  diagrams somewhere unknown;
- replacing files: what the server wrote and nobody touched since
  (recorded in the user's cache, never in the work folder) is its to replace, so a fixed
  diagram is sent again without ``force``; a file someone else wrote or edited
  still needs ``force``;
- the server's name and command are ``infragram-azure``, so it does not
  replace the full edition's ``infragram`` when both are installed;
- export_azure groups by ``grouping`` (``view`` still taken), and every
  tool's hints say what it does to files;
- answers: warnings first, one price summary in the text and each
  component's price in the data, tool parameters named where the command
  line said flags, and a missing browser named as one;
- the tool list: rarely used export options grouped under ``export``, older
  flat names still taken, and the list kept small;
- the HTTP transport: localhost by default, a token anywhere else, browsers
  from other sites turned away.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from infragram.mcp import TOOLS, handle
from infragram.mcp.run import _read
from infragram.mcp.workdir import ledger, set_workdir, untouched, workdir
from infragram.paths import plugin_root

EXAMPLE = plugin_root() / "examples" / "azure_tenant_to_vm.py"
_ENV = {**os.environ, "PYTHONPATH": str(plugin_root() / "src")}
#: Every address of this machine: what a server must not listen on without a token.
EVERYWHERE = "0.0.0.0"  # noqa: S104 - the address the test expects refused
TOKEN = "test-token-not-a-secret"  # noqa: S105


@pytest.fixture(autouse=True)
def _start_folder():
    """Every test starts with no work folder chosen."""
    set_workdir(None)
    yield
    set_workdir(None)


def _call(name: str, arguments: dict) -> dict:
    answer = handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    assert answer is not None
    return answer["result"]


def _tool(name: str):
    return next(tool for tool in TOOLS if tool.name == name)


# ------------------------------------------------------------ the work folder
def test_the_work_folder_is_chosen_then_named_then_the_start_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("INFRAGRAM_WORKDIR", raising=False)
    assert workdir() == tmp_path.resolve()
    monkeypatch.setenv("INFRAGRAM_WORKDIR", str(tmp_path / "named"))
    assert workdir() == (tmp_path / "named").resolve() and (tmp_path / "named").is_dir()
    assert set_workdir(tmp_path / "chosen") == (tmp_path / "chosen").resolve()
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert str((tmp_path / "chosen").resolve()) in init["result"]["instructions"]


def test_a_diagram_lands_in_the_work_folder_whatever_the_start_folder(tmp_path, monkeypatch):
    started, work = tmp_path / "started-here", tmp_path / "work"
    started.mkdir()
    monkeypatch.chdir(started)
    set_workdir(work)
    drawn = _call(
        "compose_source",
        {
            "source": EXAMPLE.read_text(encoding="utf-8"),
            "spec": "estate.py",
            "formats": "template",
            "verify": False,
            "prices": "off",
        },
    )
    assert drawn["isError"] is False, drawn["content"][0]["text"]
    data = drawn["structuredContent"]
    assert data["workdir"] == str(work.resolve())
    assert (work / "estate.py").is_file() and not list(started.iterdir())
    (template,) = data["files"]
    assert Path(template["path"]).is_absolute() and Path(template["path"]).is_file()
    assert Path(template["path"]).is_relative_to(work.resolve() / "dist")
    assert template["path"] in drawn["content"][0]["text"], "the text names it absolutely too"
    # an absolute path is taken as it is, inside the work folder or not
    elsewhere = tmp_path / "elsewhere" / "other.py"
    other = _call(
        "compose_source",
        {
            "source": EXAMPLE.read_text(encoding="utf-8"),
            "spec": str(elsewhere),
            "formats": "template",
            "output_dir": str(tmp_path / "elsewhere" / "out"),
            "verify": False,
        },
    )
    assert other["isError"] is False, other["content"][0]["text"]
    assert elsewhere.is_file() and list((tmp_path / "elsewhere" / "out").iterdir())


def test_the_command_takes_the_work_folder(tmp_path: Path) -> None:
    work = tmp_path / "desktop-work"
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "new_diagram",
                "arguments": {"example": "azure_tenant_to_vm", "path": "mine.py"},
            },
        },
    ]
    done = subprocess.run(
        [sys.executable, "-m", "infragram", "mcp", "--workdir", str(work)],
        input="".join(json.dumps(message) + "\n" for message in messages),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=tmp_path,
        timeout=180,
        env=_ENV,
    )
    assert done.returncode == 0, done.stderr
    first, second = (json.loads(line) for line in done.stdout.splitlines())
    assert first["result"]["serverInfo"]["name"] == "infragram-azure"
    assert str(work.resolve()) in first["result"]["instructions"]
    assert second["result"]["isError"] is False, second["result"]["content"][0]["text"]
    assert (work / "mine.py").is_file() and not (tmp_path / "mine.py").exists()


# ------------------------------------------------------------ replacing files
def test_a_fixed_diagram_is_sent_again_without_force(tmp_path):
    set_workdir(tmp_path)
    broken = "from infragram.author import Diagram\nwith Diagram('Shop') as d:\n    nope(\n"
    failed = _call("compose_source", {"source": broken, "spec": "shop.py", "formats": "template"})
    assert failed["isError"] is True
    fixed = _call(
        "compose_source",
        {
            "source": EXAMPLE.read_text(encoding="utf-8"),
            "spec": "shop.py",
            "formats": "template",
            "verify": False,
        },
    )
    assert fixed["isError"] is False, fixed["content"][0]["text"]
    assert "replacing what this server wrote there" in fixed["structuredContent"]["notes"][0]
    record = json.loads(ledger(tmp_path).read_text(encoding="utf-8"))
    assert "shop.py" in record["files"] and any(key.startswith("dist/") for key in record["files"])
    # the record lives in the cache, never in the user's folder
    assert not (tmp_path / ".infragram").exists()
    # edited since: the server no longer replaces it on its own
    (tmp_path / "shop.py").write_text("# the user's own edit\n", encoding="utf-8")
    refused = _call("compose_source", {"source": broken, "spec": "shop.py"})
    assert refused["isError"] is True and "force: true" in refused["content"][0]["text"]
    assert (tmp_path / "shop.py").read_text(encoding="utf-8") == "# the user's own edit\n"
    forced = _call(
        "compose_source",
        {"source": broken, "spec": "shop.py", "force": True, "formats": "template"},
    )
    assert "replacing the file there (force)" in forced["structuredContent"]["notes"][0]


def test_sending_a_users_file_unchanged_does_not_make_it_the_servers(tmp_path):
    """compose_source with the exact text of a file the user wrote writes
    nothing, and the file stays theirs: a later change still needs force."""
    set_workdir(tmp_path)
    mine = tmp_path / "mine.py"
    text = "# the user's own" + chr(10)
    mine.write_text(text, encoding="utf-8", newline=chr(10))
    same = _call("compose_source", {"source": text, "spec": "mine.py"})
    assert "unchanged" in same["structuredContent"]["notes"][0]
    assert not untouched(mine)
    changed = _call("compose_source", {"source": "# changed" + chr(10), "spec": "mine.py"})
    assert changed["isError"] is True and "force: true" in changed["content"][0]["text"]
    assert mine.read_text(encoding="utf-8") == text


def test_a_command_that_refuses_any_existing_file_gets_force_for_the_servers_own(tmp_path):
    """``new`` refuses an existing file whatever wrote it; the server passes
    --force only for a file still as it wrote it."""
    set_workdir(tmp_path)
    first = _call("new_diagram", {"example": "azure_tenant_to_vm", "path": "start.py"})
    assert first["isError"] is False, first["content"][0]["text"]
    again = _call(
        "new_diagram", {"example": "azure_tenant_to_vm", "path": "start.py", "title": "B"}
    )
    assert again["isError"] is False, again["content"][0]["text"]
    assert "--force" in again["structuredContent"]["command"]
    assert "which this server wrote" in again["structuredContent"]["notes"][0]
    (tmp_path / "start.py").write_text("# mine\n", encoding="utf-8")
    refused = _call("new_diagram", {"example": "azure_tenant_to_vm", "path": "start.py"})
    assert refused["isError"] is True and "--force" not in refused["structuredContent"]["command"]
    assert (tmp_path / "start.py").read_text(encoding="utf-8") == "# mine\n"
    # a refusal never records the user's file as the server's
    assert not untouched(tmp_path / "start.py")
    assert _tool("draw_recipe").targets({"svg": "rack"}) == ["rack.svg"]


# ------------------------------------------------------------ names and hints
def test_the_server_is_infragram_azure_everywhere() -> None:
    root = plugin_root()
    for manifest in (".mcp.json", "mcp.json"):
        servers = json.loads((root / manifest).read_text(encoding="utf-8"))["mcpServers"]
        assert list(servers) == ["infragram-azure"], manifest
        assert servers["infragram-azure"]["args"][-2:] == ["infragram-azure", "mcp"], manifest
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert 'infragram-azure = "infragram.cli:main"' in pyproject
    # the full edition's command name stays free, so both editions install side by side
    assert '\ninfragram = "infragram.cli:main"' not in pyproject
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "infragram-azure"


def test_export_azure_groups_by_grouping_and_still_takes_view() -> None:
    tool = _tool("export_azure")
    assert "grouping" in tool.properties
    assert "deprecated" in tool.properties["view"]["description"]
    assert tool.argv({"grouping": "groups"})[:3] == ["export:azure", "--grouping", "groups"]
    assert tool.argv({"view": "both"})[:3] == ["export:azure", "--grouping", "both"]
    assert "--no-title" in tool.argv({"no_title": True})


def test_every_tool_says_what_it_does_to_files() -> None:
    for tool in TOOLS:
        hints = tool.listing()["annotations"]
        writes = not hints["readOnlyHint"]
        if "force" in tool.properties or tool.targets is not None:
            assert writes and hints["destructiveHint"], tool.name
        if hints["readOnlyHint"]:
            assert not hints["destructiveHint"], tool.name
            assert "output_dir" not in tool.properties, f"{tool.name} writes with output_dir"
    assert [tool.name for tool in TOOLS if tool.listing()["annotations"]["openWorldHint"]] == [
        "discover",
        "export_azure",
    ]
    assert all("no_title" in tool.properties for tool in TOOLS if "formats" in tool.properties)


# ------------------------------------------------------------ answers
PRINTED = """PROJECT  shop | single-cloud | azure | 9 elements
PRICED   appgw: USD 22.27 a month (Application Gateway, per hour)
PRICED   sql: USD 759.74 a month (Azure SQL Database)
PRICED   2 of 3 cloud components: about USD 782.01 a month, on-demand list prices
SVG      dist/shop.svg (6 bytes)
NOTE     slide-16x9: the smallest text comes out about 3.5 px high; draw one part on its own with --view <frame>, or keep --size fit
ERROR: refusing to overwrite dist/x.png (pass --force to replace them)"""


def test_warnings_come_first_and_prices_come_as_data(tmp_path):
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "shop.svg").write_text("<svg/>", encoding="utf-8")
    text, data = _read(PRINTED, tmp_path, _tool("compose"))
    lines = text.splitlines()
    assert lines[0].startswith("NOTE     slide-16x9"), "the warning leads"
    assert 'with view: "<frame>"' in lines[0] and 'keep size: "fit"' in lines[0]
    assert "--" not in lines[0]
    assert "PRICED   2 of 3 cloud components" in text and "appgw:" not in text
    assert data["prices"] == [
        {
            "component": "appgw",
            "monthly": "USD 22.27",
            "detail": "Application Gateway, per hour",
        },
        {"component": "sql", "monthly": "USD 759.74", "detail": "Azure SQL Database"},
    ]
    assert str((tmp_path / "dist" / "shop.svg").resolve()) in text
    assert data["errors"] == ["refusing to overwrite dist/x.png (pass force: true to replace them)"]


def test_a_missing_browser_is_named_as_one(tmp_path, monkeypatch):
    from infragram.mcp.run import _no_preview

    notes = ["no PNG written: Playwright isn't installed (python -m pip install playwright)"]
    why = _no_preview(notes, None)
    assert "cannot draw a PNG" in why and "Playwright isn't installed" in why
    assert "add png to formats" not in why
    assert "add png to formats" in _no_preview([], "html,svg")


# ------------------------------------------------------------ the tool list
def test_the_rare_export_options_are_one_group_and_old_names_still_work(tmp_path, monkeypatch):
    compose = _tool("compose")
    assert "scale" not in compose.properties and "scale" in compose.export_options
    assert "offline" not in compose.properties and "offline" not in compose.export_options
    argv = compose.argv
    from infragram.mcp.run import _arguments

    grouped = _arguments(compose, {"spec": "a.py", "export": {"scale": 2, "routing": "direct"}})
    flat = _arguments(compose, {"spec": "a.py", "scale": 2, "routing": "direct", "offline": True})
    assert grouped == flat == {"spec": "a.py", "scale": 2, "routing": "direct"}
    assert argv(grouped)[:6] == ["compose", "a.py", "--scale", "2", "--routing", "direct"]
    for arguments, says in (
        ({"spec": "a.py", "export": {"nope": 1}}, "export takes no nope"),
        ({"spec": "a.py", "export": {"scale": 9}}, "export.scale is a number from 1 through 4"),
        ({"spec": "a.py", "export": "dark"}, "export is an object"),
        (
            {"spec": "a.py", "scale": 2, "export": {"scale": 3}},
            "scale is given twice, on its own and in export",
        ),
    ):
        answer = _call("compose", arguments)
        assert answer["isError"] and says in answer["content"][0]["text"], arguments


def test_the_tool_list_stays_small() -> None:
    listing = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]
    size = len(json.dumps(listing, ensure_ascii=False))
    # 78,234 characters (about 19,000 tokens) before the export options were grouped
    assert size < 55_000, size


# ------------------------------------------------------------ HTTP
def _post(url: str, body, headers: dict | None = None):
    request = urllib.request.Request(  # noqa: S310 - a localhost http URL the test made
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        return error.code, None


@pytest.fixture
def http_server():
    from infragram.mcp.http_server import make_server

    servers = []

    def start(token: str | None = None, host: str = "127.0.0.1"):
        server = make_server(host, 0, token)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}/mcp"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_http_turns_a_chunked_message_away_with_what_to_send(http_server):
    """A chunked body has no Content-Length: 411 says so, not a parse error."""
    import http.client
    from urllib.parse import urlsplit

    url = urlsplit(http_server())
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=60)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8")
    connection.request(
        "POST",
        url.path,
        body=iter([body]),
        headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"},
        encode_chunked=True,
    )
    response = connection.getresponse()
    assert response.status == 411
    assert "Content-Length" in json.loads(response.read())["error"]
    connection.close()


def test_http_answers_the_protocol_on_localhost(http_server):
    url = http_server()
    status, init = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert status == 200 and init["result"]["serverInfo"]["name"] == "infragram-azure"
    status, listed = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert status == 200 and len(listed["result"]["tools"]) == len(TOOLS)
    assert _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, None)
    status, batch = _post(url, [{"jsonrpc": "2.0", "id": 3, "method": "ping"}])
    assert status == 200 and batch == [{"jsonrpc": "2.0", "id": 3, "result": {}}]
    assert (
        _post(
            url, {"jsonrpc": "2.0", "id": 4, "method": "ping"}, {"Origin": "https://evil.example"}
        )[0]
        == 403
    )
    assert (
        _post(
            url, {"jsonrpc": "2.0", "id": 5, "method": "ping"}, {"Origin": "http://localhost:3000"}
        )[0]
        == 200
    )
    assert (
        _post(url.replace("/mcp", "/other"), {"jsonrpc": "2.0", "id": 6, "method": "ping"})[0]
        == 404
    )
    with pytest.raises(urllib.error.HTTPError) as got:
        urllib.request.urlopen(url, timeout=30)  # noqa: S310
    assert got.value.code == 405


def test_http_with_a_token_needs_it(http_server):
    url = http_server(token=TOKEN)
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    assert _post(url, ping)[0] == 401
    assert _post(url, ping, {"Authorization": "Bearer wrong"})[0] == 401
    assert _post(url, ping, {"Authorization": f"Bearer {TOKEN}"}) == (
        200,
        {"jsonrpc": "2.0", "id": 1, "result": {}},
    )


def test_listing_beyond_this_machine_needs_a_token(tmp_path):
    from infragram.mcp.http_server import is_loopback, make_server

    assert is_loopback("127.0.0.1") and is_loopback("::1") and is_loopback("localhost")
    assert not is_loopback(EVERYWHERE) and not is_loopback("192.168.1.5")
    with pytest.raises(ValueError, match="INFRAGRAM_MCP_TOKEN"):
        make_server(EVERYWHERE, 0, None)
    done = subprocess.run(
        [sys.executable, "-m", "infragram", "mcp", "--http", "--host", EVERYWHERE, "--port", "0"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=tmp_path,
        timeout=120,
        env={key: value for key, value in _ENV.items() if key != "INFRAGRAM_MCP_TOKEN"},
    )
    assert done.returncode == 2 and "INFRAGRAM_MCP_TOKEN" in done.stderr


def test_a_port_another_program_holds_is_refused() -> None:
    """On Windows a second server could bind a taken port and never be reached."""
    import socket

    from infragram.mcp.http_server import make_server

    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    holder.listen()
    try:
        with pytest.raises(OSError):
            make_server("127.0.0.1", holder.getsockname()[1], None)
    finally:
        holder.close()
