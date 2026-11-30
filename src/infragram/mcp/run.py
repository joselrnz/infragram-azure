"""Running one tool: its arguments held to its schema, its command run in the
work folder (:mod:`.workdir`), and what the command printed read back as data,
every file named by its absolute path.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .tools import RETIRED, ArgumentError, Tool

#: How long one command may run: a PNG renders in a browser, a Terraform check plans.
COMMAND_TIMEOUT = 900
#: The widest preview a tool attaches; a wider PNG is scaled down when Pillow is there.
PREVIEW_WIDTH = 1600
#: The largest preview attached as it is, when it cannot be scaled down.
PREVIEW_BYTES = 2_000_000

#: A line an export or import prints for a file: ``SVG      path (123 bytes)``.
_WROTE = re.compile(r"^([A-Z][A-Z0-9-]{1,11})\s+(\S.*?)(?: \(([^()]*)\))?$")
#: A line the checker prints for a file: ``OK path: summary`` or ``FAIL path: problem``.
_VERDICT = re.compile(r"^(OK|FAIL|ERROR)\s+(\S.*?): (.*)$")


#: A priced component's line: ``PRICED   api-gateway: USD 3.50 a month (...)``.
_PRICED = re.compile(r"^PRICED\s+([^:\s]+): (\S+ [\d.,]+) a month(?: \((.*)\))?$")
#: The kinds of line that say something rather than name a file written.
_SAYING = ("NOTE", "WARN", "WARNING", "OVERRIDE", "READ", "PROJECT", "SKIP")
#: A command-line flag in what a command printed, and the value after it.
_FLAG = re.compile(r"--([a-z][a-z0-9-]*)(?: (<[^>]+>|[^\s,;:()]+))?")


def _at(rest: str, cwd: Path) -> Path | None:
    """The file or folder a printed path names, or None when there is none."""
    candidate = rest.rstrip("/\\")
    if not candidate:
        return None
    path = Path(candidate) if Path(candidate).is_absolute() else cwd / candidate
    try:
        return path.resolve() if path.exists() else None
    except (OSError, ValueError):
        return None


def _size(path: Path) -> int:
    if path.is_dir():
        return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    return path.stat().st_size


def _parameters(line: str, names: dict[str, tuple[str, bool]]) -> str:
    """*line* with each command-line flag a tool parameter stands for named as
    that parameter (``--view <frame>`` is ``view: "<frame>"``, ``--force`` is
    ``force: true``), so an answer tells a client what to send, not what to type."""

    def named(match: re.Match[str]) -> str:
        key = match[1].replace("-", "_")
        if key not in names:
            return match[0]
        shown, boolean = names[key]
        if boolean:
            return f"{shown}: true" + (f" {match[2]}" if match[2] else "")
        if match[2] is None:
            return shown
        return f'{shown}: "{match[2]}"'

    return _FLAG.sub(named, line)


def _names(tool: Tool | None) -> dict[str, tuple[str, bool]]:
    """flag name -> (the parameter as a call names it, whether it is true or false)."""
    if tool is None:
        return {}
    out = {
        key: (key, schema.get("type") == "boolean")
        for key, schema in tool.properties.items()
        if key != "export"
    }
    for key, schema in tool.export_options.items():
        out.setdefault(key, (f"export.{key}", schema.get("type") == "boolean"))
    # --prices and --no-prices are one parameter's values, not its name
    out.pop("prices", None)
    return out


def _read(
    text: str, cwd: Path, tool: Tool | None = None, lead: tuple[str, ...] = ()
) -> tuple[str, dict[str, Any]]:
    """What a command printed, as the text a client is shown and as data.

    Every file is named by its absolute path. The text leads with the
    warnings, so a note on small text is not lost below the rest, then *lead*
    (what the server did itself); each priced
    component goes to the data, and the text keeps only the price summary; a
    command-line flag a tool parameter stands for is named as the parameter.
    """
    files: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    notes: list[str] = []
    errors: list[str] = []
    prices: list[dict[str, Any]] = []
    first: list[str] = []
    rest: list[str] = []
    seen: set[str] = set()
    names = _names(tool)
    for line in text.splitlines():
        line = line.rstrip()
        priced = _PRICED.match(line)
        if priced:
            prices.append({"component": priced[1], "monthly": priced[2], "detail": priced[3] or ""})
            continue
        if line.startswith(("ERROR:", "FAIL:")):
            line = _parameters(line, names)
            errors.append(line.split(":", 1)[1].strip())
            rest.append(line)
            continue
        verdict = _VERDICT.match(line)
        if verdict:
            where = _at(verdict[2], cwd)
            path = str(where) if where else verdict[2]
            if where:
                line = line.replace(verdict[2], path, 1)
            checks.append({"path": path, "ok": verdict[1] == "OK", "message": verdict[3].strip()})
            rest.append(line)
            continue
        wrote = _WROTE.match(line)
        if wrote and wrote[1] in _SAYING:
            line = _parameters(line, names)
            notes.append(line.split(None, 1)[1] if " " in line else line)
            (first if wrote[1] in ("NOTE", "WARN", "WARNING") else rest).append(line)
            continue
        where = _at(wrote[2], cwd) if wrote else None
        if wrote and where is not None:
            line = line.replace(wrote[2].rstrip("/\\"), str(where), 1)
            if str(where) not in seen:
                seen.add(str(where))
                files.append({"kind": wrote[1], "path": str(where), "bytes": _size(where)})
        rest.append(line if where is not None else _parameters(line, names))
    body = [*lead, *rest]
    shown = "\n".join([*first, *body] if not first or not body else [*first, "", *body])
    return shown, {
        "files": files,
        "checks": checks,
        "notes": notes,
        "errors": errors,
        "prices": prices,
    }


def _read_output(text: str, cwd: Path) -> dict[str, list[Any]]:
    """The files, verdicts, notes, errors and prices a command printed, as data."""
    return _read(text, cwd)[1]


def _check_output(stdout: str) -> dict[str, list[Any]] | None:
    """What ``check --json`` printed, as the tool's data; None when it printed no report."""
    try:
        report = json.loads(stdout)
    except ValueError:
        return None
    if not isinstance(report, dict) or not isinstance(report.get("files"), list):
        return None
    checks = [
        {
            "path": str(entry.get("path", "")),
            "ok": bool(entry.get("ok")),
            "message": str(entry.get("message", "")),
            "kind": str(entry.get("kind", "")),
            "problems": [str(problem) for problem in entry.get("problems") or []],
        }
        for entry in report["files"]
        if isinstance(entry, dict)
    ]
    return {"files": [], "checks": checks, "notes": [], "errors": []}


def _check_text(checks: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for check in checks:
        lines.append(check["message"] or f"{'OK' if check['ok'] else 'FAIL'} {check['path']}")
        lines += [
            f"  - {problem}" for problem in check.get("problems", []) if problem not in lines[-1]
        ]
    return "\n".join(lines)


def _no_preview(notes: list[str], formats: Any) -> str:
    """Why there is no PNG to preview, and what to do about it."""
    missing = next((note for note in notes if note.startswith("no PNG written:")), None)
    if missing is not None:
        return (
            "no preview: this machine cannot draw a PNG, because "
            + missing.removeprefix("no PNG written:").strip()
            + ". Install that, then call again; the HTML and SVG were written"
        )
    if formats and "png" not in str(formats).replace(" ", "").split(","):
        return "no preview: formats leaves out png; add png to formats to see the picture"
    return "no preview: no PNG was written"


def _preview(
    files: list[dict[str, Any]], cwd: Path, why: str = "no preview: no PNG was written"
) -> tuple[dict[str, Any] | None, str]:
    """The first PNG written as an image block, scaled to PREVIEW_WIDTH; or why there is none."""
    png = next((entry for entry in files if entry["path"].lower().endswith(".png")), None)
    if png is None:
        return None, why
    path = Path(png["path"]) if Path(png["path"]).is_absolute() else cwd / png["path"]
    data = path.read_bytes()
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            if image.width > PREVIEW_WIDTH:
                image.thumbnail((PREVIEW_WIDTH, PREVIEW_WIDTH * 4))
                out = io.BytesIO()
                image.save(out, format="PNG", optimize=True)
                data = out.getvalue()
    except ImportError:
        if len(data) > PREVIEW_BYTES:
            return None, f"{png['path']} is too large to preview without Pillow"
    block = {
        "type": "image",
        "data": base64.b64encode(data).decode("ascii"),
        "mimeType": "image/png",
    }
    return block, ""


# ------------------------------------------------------------ running a tool
class Answer(BaseModel):
    """What a tool call answers: its text, its data, any image, and whether it failed."""

    text: str
    #: The ``structuredContent``; None for a failure the tool's own schema has no room for.
    data: dict[str, Any] | None
    failed: bool = False
    image: dict[str, Any] | None = None

    def result(self) -> dict[str, Any]:
        content: list[dict[str, Any]] = [{"type": "text", "text": self.text}]
        if self.image is not None:
            content.append(self.image)
        out: dict[str, Any] = {"content": content, "isError": self.failed}
        if self.data is not None:
            out["structuredContent"] = self.data
        return out


def _value(key: str, schema: dict[str, Any], value: Any) -> Any:
    """*value* as *schema* takes it, or the ArgumentError that says what it takes."""
    kind = schema.get("type")
    if kind == "array":
        items = [value] if isinstance(value, str) else value
        if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
            raise ArgumentError(f"{key} is a list of paths or names")
        return items
    if kind == "string":
        if not isinstance(value, str):
            raise ArgumentError(f"{key} is text")
        if "enum" in schema and value not in schema["enum"]:
            raise ArgumentError(f"{key} is one of {', '.join(schema['enum'])}, not {value!r}")
    elif kind == "boolean" and not isinstance(value, bool):
        raise ArgumentError(f"{key} is true or false")
    elif kind == "integer" and (
        isinstance(value, bool) or not isinstance(value, int) or value < schema["minimum"]
    ):
        raise ArgumentError(f"{key} is a whole number, {schema['minimum']} or more")
    elif kind == "number" and (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not _in_range(schema, value)
    ):
        raise ArgumentError(f"{key} is a number {_range_text(schema)}")
    return value


def _arguments(tool: Tool, args: dict[str, Any]) -> dict[str, Any]:
    """The arguments as the tool's schema takes them, flat: the ``export``
    group's options beside the others. A single path where a list is asked is
    a list of one; an export option named at the top, as older callers name
    it, is taken as part of the group; anything of another type, a name the
    schema does not know or a value outside its choices is refused."""
    group = tool.export_options
    args = dict(args)
    rare = args.pop("export", None) if group else None
    if rare is None:
        rare = {}
    elif not isinstance(rare, dict):
        raise ArgumentError("export is an object of export options")
    unknown_rare = sorted(set(rare) - set(group))
    if unknown_rare:
        raise ArgumentError(
            f"export takes no {', '.join(unknown_rare)}; it takes {', '.join(group)}"
        )
    flat: set[str] = set()
    for key in list(args):
        if key not in tool.properties and (key in group or (group and key in RETIRED)):
            value = args.pop(key)
            if key in group and key in rare:
                raise ArgumentError(f"{key} is given twice, on its own and in export; give it once")
            if key in group:
                rare[key] = value
                flat.add(key)
    unknown = sorted(set(args) - set(tool.properties))
    if unknown:
        raise ArgumentError(f"{tool.name} takes no {', '.join(unknown)}")
    clean: dict[str, Any] = {}
    for key, value in args.items():
        if value is not None:
            clean[key] = _value(key, tool.properties[key], value)
    for key, value in rare.items():
        if value is not None:
            clean[key] = _value(key if key in flat else f"export.{key}", group[key], value)
    missing = [
        key
        for key in tool.required
        if not (clean.get(key) if not isinstance(clean.get(key), str) else clean[key].strip())
    ]
    if missing:
        raise ArgumentError(f"missing argument: {', '.join(missing)}")
    return clean


def _command_data(command: str, exit_code: int, errors: list[str]) -> dict[str, Any]:
    from .workdir import workdir

    return {
        "command": command,
        "exit_code": exit_code,
        "ok": False,
        "workdir": str(workdir()),
        "files": [],
        "checks": [],
        "notes": [],
        "errors": errors,
    }


def _in_range(schema: dict[str, Any], value: float) -> bool:
    """Whether *value* keeps the bounds a number's schema sets, whichever it sets."""
    return (
        ("minimum" not in schema or value >= schema["minimum"])
        and ("maximum" not in schema or value <= schema["maximum"])
        and ("exclusiveMinimum" not in schema or value > schema["exclusiveMinimum"])
    )


def _range_text(schema: dict[str, Any]) -> str:
    if "minimum" in schema and "maximum" in schema:
        return f"from {schema['minimum']} through {schema['maximum']}"
    if "exclusiveMinimum" in schema:
        return f"greater than {schema['exclusiveMinimum']}"
    return f"of at least {schema.get('minimum', 0)}"


def _failure(tool: Tool, message: str) -> Answer:
    """A call refused before anything ran, or a tool that raised."""
    data = None if tool.output else _command_data("", 2, [message])
    return Answer(text=message, data=data, failed=True)


def _ours(tool: Tool, args: dict[str, Any]) -> tuple[dict[str, Any], list[Path], str]:
    """The arguments with ``force`` set when every file the command would
    refuse to replace is one this server wrote and nobody has touched since;
    the files, and a note saying so."""
    from .workdir import replaceable, resolve

    if tool.targets is None:
        return args, [], ""
    targets = [resolve(path) for path in tool.targets(args)]
    there = [path for path in targets if path.exists()]
    if there and not args.get("force") and replaceable(there):
        named = ", ".join(str(path) for path in there)
        return {**args, "force": True}, targets, f"replacing {named}, which this server wrote"
    return args, targets, ""


def _run(tool: Tool, args: dict[str, Any]) -> Answer:
    """Run the tool: its answer in-process, or its command, in the work folder."""
    from .workdir import remember, workdir

    try:
        args = _arguments(tool, args)
    except ArgumentError as error:
        return _failure(tool, str(error))
    if tool.answer is not None:
        try:
            text, data = tool.answer(args)
        except ArgumentError as error:
            return _failure(tool, str(error))
        return Answer(text=text, data=data)
    assert tool.argv is not None
    cwd = workdir()
    prepared = ""
    if tool.prepare is not None:
        try:
            prepared = tool.prepare(args)
        except ArgumentError as error:
            return _failure(tool, str(error))
    args, targets, replacing = _ours(tool, args)
    # the folder holding the infragram package: run.py sits in infragram/mcp/
    package_parent = str(Path(__file__).resolve().parents[2])
    env = dict(
        os.environ,
        PYTHONIOENCODING="utf-8",
        PYTHONPATH=os.pathsep.join(filter(None, [package_parent, os.environ.get("PYTHONPATH")])),
    )
    argv = tool.argv(args)
    # -P: the folder the command runs in is not where Python finds modules, so a
    # diagram file called logging.py does not stand in for the standard library
    command = [sys.executable, "-P", "-m", "infragram", *argv]
    shown = "infragram-azure " + " ".join(argv)
    try:
        done = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        message = f"infragram-azure {argv[0]} did not finish in {COMMAND_TIMEOUT} s"
        return Answer(text=message, data=_command_data(shown, -1, [message]), failed=True)
    lead = tuple(said for said in (prepared, replacing) if said)
    read: dict[str, Any] | None = _check_output(done.stdout) if tool.name == "check" else None
    if read is not None:
        for check in read["checks"]:
            where = _at(check["path"], cwd)
            if where is not None:
                check["message"] = check["message"].replace(check["path"], str(where), 1)
                check["path"] = str(where)
        said, more = _read(done.stderr, cwd, tool, lead)
        text = "\n".join(part for part in (said.strip(), _check_text(read["checks"])) if part)
        read["notes"] += more["notes"]
        read["errors"] += more["errors"]
    elif tool.json_result:
        try:
            result = json.loads(done.stdout) if done.stdout.strip() else None
        except ValueError:
            result = None
        said, read = _read(done.stderr, cwd, tool, lead)
        text = "\n".join(
            part
            for part in (
                said.strip(),
                json.dumps(result, indent=2, ensure_ascii=False) if result is not None else "",
            )
            if part
        )
        read["result"] = result
    else:
        printed = "\n".join(part.strip() for part in (done.stdout, done.stderr) if part.strip())
        text, read = _read(printed, cwd, tool, lead)
    read["notes"][:0] = list(lead)
    failed = done.returncode != 0
    if not tool.read_only:
        # what this call wrote is the server's to replace next time
        # (a target only once the command wrote it: refused, it is still someone else's)
        remember([Path(entry["path"]) for entry in read["files"]] + (targets if not failed else []))
    answer = Answer(
        text=f"$ {shown}\n{text or '(no output)'}\n(exit {done.returncode})",
        data={
            "command": shown,
            "exit_code": done.returncode,
            "ok": not failed,
            "workdir": str(cwd),
            **read,
        },
        failed=failed,
    )
    if args.get("preview") and not failed:
        image, why = _preview(read["files"], cwd, _no_preview(read["notes"], args.get("formats")))
        if image is not None:
            answer.image = image
        else:
            read["notes"].append(why)
            answer.text += f"\n{why}"
    return answer
