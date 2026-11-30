"""The MCP server's tools: each one's schema, the command line it runs or the
answer it gives in-process, and what it answers with.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..cli.user.options import (
    CROSSINGS,
    DISPLAYS,
    LIBRARIES,
    RENDERERS,
    ROUTINGS,
    SIZES,
    THEMES,
)


class Tool(BaseModel):
    """One tool: its schema for the client, and the command line it runs."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    name: str
    title: str
    description: str
    properties: dict[str, dict[str, Any]]
    required: tuple[str, ...] = ()
    #: Writes nothing (the hints a client shows before a call).
    read_only: bool = False
    #: Can replace a file that is there: with ``force``, or one it always rewrites.
    destructive: bool = False
    #: The same call twice leaves what one call left.
    idempotent: bool = True
    #: Reaches past this machine (a live cloud account).
    open_world: bool = False
    #: The ``infragram`` command line for the arguments, or None for a tool answered in-process.
    argv: Callable[[dict[str, Any]], list[str]] | None = None
    #: An in-process answer, for a tool that runs no command: its text and its data.
    answer: Callable[[dict[str, Any]], tuple[str, dict[str, Any]]] | None = None
    #: What a tool does before its command runs (compose_source writes the file); says what it did.
    prepare: Callable[[dict[str, Any]], str] | None = None
    #: The files a command refuses to replace without ``--force`` whatever wrote
    #: them: the server passes ``--force`` when each is still as the server wrote it.
    targets: Callable[[dict[str, Any]], list[str]] | None = None
    #: The schema of the tool's ``structuredContent``.
    output: dict[str, Any] = Field(default_factory=dict)
    #: The command is run with ``--json``: what it prints on stdout comes back
    #: as the data's ``result``, and its other lines (files written, notes)
    #: are read from stderr as usual.
    json_result: bool = False

    @property
    def export_options(self) -> dict[str, dict[str, Any]]:
        """The options grouped under ``export``, or none."""
        return self.properties.get("export", {}).get("properties", {})

    def listing(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": self.properties,
                "required": list(self.required),
                "additionalProperties": False,
            },
            "outputSchema": self.output or _COMMAND_OUTPUT,
            "annotations": {
                "readOnlyHint": self.read_only,
                "destructiveHint": self.destructive,
                "idempotentHint": self.idempotent,
                "openWorldHint": self.open_world,
            },
        }


# ------------------------------------------------------------ arguments
def _string(description: str, **extra: Any) -> dict[str, Any]:
    return {"type": "string", "description": description, **extra}


def _strings(description: str) -> dict[str, Any]:
    return {"type": "array", "items": {"type": "string"}, "description": description}


def _flag(description: str, default: bool = False) -> dict[str, Any]:
    flag: dict[str, Any] = {"type": "boolean", "description": description}
    return {**flag, "default": True} if default else flag


def _price_flags(value: Any) -> list[str]:
    """``prices`` as flags; ``true`` from a client of the old flag means live."""
    from ..cli.user.options import price_flags

    if value is True:
        value = "live"
    return price_flags(value if isinstance(value, str) else "table")


def _count(description: str) -> dict[str, Any]:
    return {"type": "integer", "minimum": 1, "description": description}


#: Replacing files: what every writing tool says about ``force``.
_FORCE = _flag(
    "replace a file the server did not write, or one edited since; only when the user asked"
)
_PRICES = _string(
    "Azure component prices: the shipped tables (default, offline), Azure's live public "
    "prices, or off",
    enum=["table", "live", "off"],
)
_INFRACOST = _string("price from an `infracost breakdown --format json` file")

#: The export options a call names most, at the top of each export tool.
_COMMON = {
    "formats": _string(
        "comma-separated: template, html, svg, png, drawio, mermaid, terraform, terraform-modules "
        "(default html,svg,png)"
    ),
    "output_dir": _string("where the files go (default dist)"),
    "theme": _string("the SVG and PNG theme", enum=list(THEMES)),
    "display": _string("how components draw in the SVG and PNG", enum=list(DISPLAYS)),
    "size": _string(
        "canvas: fit (default) or a preset the drawing is scaled into", enum=list(SIZES)
    ),
    "view": _string(
        "draw one part: a frame id or caption, a declared view, a rule (tag:env=prod, "
        "category:networking), or all"
    ),
    "no_title": _flag("draw no title and description above the picture"),
    "preview": _flag("attach the PNG written"),
    "force": _FORCE,
}

#: The export options a call rarely names, grouped under ``export``.
_TEXT: dict[str, Any] = {"type": "string"}
_BOOL: dict[str, Any] = {"type": "boolean"}


def _choice(values: Any) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


#: The export options a call rarely names, grouped under ``export``; the
#: group's description says what each is, so each costs a client little.
_RARE: dict[str, dict[str, Any]] = {
    "write_looks": _choice(["both", "document"]),
    "scale": {"type": "number", "minimum": 1, "maximum": 4},
    "background": _TEXT,
    "libraries": _choice(LIBRARIES),
    "drawio_icons": _choice(["native", "embedded"]),
    "no_embed": _BOOL,
    "verify": {"type": "boolean", "default": True},
    "prices": _choice(["table", "live", "off"]),
    "infracost": _TEXT,
    "renderer": _choice(RENDERERS),
    "routing": _choice(ROUTINGS),
    "crossings": _choice(CROSSINGS),
    "terraform_zip": _BOOL,
    "title": _TEXT,
    "status": _TEXT,
    "timeout": {"type": "number", "exclusiveMinimum": 0},
}
_RARE_TEXT = (
    "rarely needed: write_looks (with display both: both looks or the document's own); "
    "scale (PNG, default 3); background (paper, transparent or a hex colour); "
    "libraries the HTML embeds; drawio_icons (draw.io stencils or Infragram artwork); "
    "no_embed (pictures without their document); verify (check what is written); prices "
    "(shipped tables, live public prices, or off); infracost (an infracost breakdown JSON); "
    "renderer; routing (wires around cards or direct); crossings (gap, bridge or plain, in "
    "place of the diagram's own); terraform_zip; title (in place of the "
    "document's); status (drawn on the picture, e.g. TARGET); timeout (seconds a page may take)"
)


#: Accepted from older callers and ignored: a render never loads anything from elsewhere.
RETIRED = ("offline",)


def _export(*leave_out: str) -> dict[str, dict[str, Any]]:
    """The export arguments: the common ones, and the rare ones as one ``export`` object."""
    rare = {key: value for key, value in _RARE.items() if key not in leave_out}
    text = _RARE_TEXT
    for key in leave_out:
        text = re.sub(rf"; {key}( \([^)]*\))?", "", text)
    return {
        **{key: value for key, value in _COMMON.items() if key not in leave_out},
        "export": {
            "type": "object",
            "description": text,
            "properties": rare,
            "additionalProperties": False,
        },
    }


_EXPORT = _export()


def _export_options(args: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for key, flag in (
        ("formats", "--formats"),
        ("output_dir", "--output-dir"),
        ("display", "--display"),
        ("write_looks", "--write-looks"),
        ("theme", "--theme"),
        ("scale", "--scale"),
        ("background", "--background"),
        ("libraries", "--libraries"),
        ("drawio_icons", "--drawio-icons"),
        ("infracost", "--infracost"),
        ("view", "--view"),
        ("size", "--size"),
        ("renderer", "--renderer"),
        ("routing", "--routing"),
        ("crossings", "--crossings"),
        ("title", "--title"),
        ("status", "--status"),
        ("timeout", "--timeout"),
    ):
        if args.get(key):
            out += [flag, str(args[key])]
    for key, flag in (
        ("no_embed", "--no-embed"),
        ("no_title", "--no-title"),
        ("terraform_zip", "--terraform-zip"),
    ):
        if args.get(key):
            out.append(flag)
    if args.get("verify", True):
        out.append("--verify")
    out += _price_flags(args.get("prices"))
    if args.get("force"):
        out.append("--force")
    return out


_IMPORT = {
    "title": _string("the diagram's title (default: what was read)"),
    "spec": _string("where the diagram file goes (default <output_dir>/<slug>.py)"),
    "no_export": _flag("write the diagram file and report only"),
}


def _import_options(args: dict[str, Any]) -> list[str]:
    # the import's --title is the export's own flag, which _export_options passes
    return [
        *_optional("--spec", args.get("spec")),
        *(["--no-export"] if args.get("no_export") else []),
        *_export_options(args),
    ]


def _repeat(flag: str, values: Any) -> list[str]:
    return [part for value in (values or []) for part in (flag, str(value))]


def _optional(flag: str, value: Any) -> list[str]:
    return [flag, str(value)] if value not in (None, "") else []


# ------------------------------------------------------------ what a tool answers with
#: What a command tool answers with as data. Kept to names and types: the
#: listing is read by every client on every start, and the text says the rest.
_LIST: dict[str, Any] = {"type": "array", "items": {"type": "object"}}
_WORDS: dict[str, Any] = {"type": "array", "items": {"type": "string"}}
_COMMAND_OUTPUT: dict[str, Any] = {
    "type": "object",
    "properties": {
        "command": {"type": "string"},
        "exit_code": {"type": "integer"},
        "ok": {"type": "boolean"},
        "workdir": {"type": "string"},
        "files": _LIST,
        "checks": _LIST,
        "notes": _WORDS,
        "errors": _WORDS,
        "prices": _LIST,
    },
    "required": ["command", "exit_code", "ok", "files", "checks", "notes", "errors"],
}
#: A command that prints JSON (``--json``): the usual record, and what it printed.
_JSON_OUTPUT: dict[str, Any] = {
    **_COMMAND_OUTPUT,
    "properties": {
        **_COMMAND_OUTPUT["properties"],
        "result": {"type": ["object", "array", "null"]},
    },
}


class ArgumentError(ValueError):
    """Arguments a tool's schema does not take."""


# ------------------------------------------------------------ read-only tools
def _templates(_args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    from ..paths import skill_assets

    inventory = json.loads(
        (skill_assets() / "catalog" / "inventory.json").read_text(encoding="utf-8")
    )
    folder = skill_assets() / "templates" / "cloud"
    lines = [f"{len(inventory['templates'])} templates in {folder}:"]
    templates = []
    for template in inventory["templates"]:
        lines.append(
            f"- {template['file']}: {template['title']} ({template['kind']}; "
            f"{', '.join(template['libraries'])}; {template['elements']} elements)"
        )
        templates.append(
            {
                key: template[key]
                for key in ("file", "title", "kind", "libraries", "elements")
                if key in template
            }
            | {
                "name": template["file"].removesuffix(".infragram.json"),
                "uri": f"infragram://templates/{template['file']}",
            }
        )
    return "\n".join(lines), {"folder": str(folder), "templates": templates}


def _find(args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """``infragram find``: the classes and patterns a query names, every class
    of one library when there is no query, or the libraries themselves."""
    from ..catalog.find import find, find_patterns, libraries, library_classes

    if args.get("libraries"):
        known = libraries()
        rows = [item.model_dump() for item in known]
        text = "\n".join(f"{item.id:<12} {item.name}" for item in known)
        return text, {"matches": [], "more": 0, "libraries": rows}
    library = str(args.get("library") or "").casefold() or None
    query = str(args.get("query") or "").strip()
    if not query and library is None:
        raise ArgumentError("name a query, a library, or ask for the libraries")
    whole = not query
    limit = int(args.get("limit") or (0 if whole else 20))
    hits = library_classes(library) if whole and library else find(query, library)
    patterns = [] if whole else find_patterns(query, library)
    shown = hits if limit == 0 else hits[:limit]
    matches = [{"import": hit.import_line, "title": hit.title} for hit in [*shown, *patterns]]
    if not hits and not patterns:
        if library and library not in {item.id for item in libraries()} | {"frames", "patterns"}:
            raise ArgumentError(f"no library {library!r}; libraries: true lists them")
        text = f"no node or frame class matches {query!r}" + (f" in {library}" if library else "")
        return text, {"matches": [], "more": 0}
    lines = [f"{hit.import_line}  # {hit.title}" for hit in [*shown, *patterns]]
    more = max(0, len(hits) - len(shown))
    if more:
        lines.append(f"... {more} more; narrow the query or name a library")
    return "\n".join(lines), {"matches": matches, "more": more}


def _examples(_args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    from ..cli.user.new import examples

    shipped = examples()
    width = max(map(len, shipped), default=0)
    lines = [f"{name:<{width}}  {summary}" for name, (_, summary) in shipped.items()]
    data = [
        {"name": name, "summary": summary, "uri": f"infragram://examples/{name}.py"}
        for name, (_, summary) in shipped.items()
    ]
    return "\n".join(lines), {"examples": data}


def _write_source(args: dict[str, Any]) -> str:
    """compose_source: the diagram file's text, written where compose reads it."""
    from .workdir import remember, resolve, untouched

    target = Path(args.get("spec") or "diagram.py")
    if target.suffix != ".py":
        raise ArgumentError("spec is a .py file name")
    resolved = resolve(target)
    if resolved.is_dir():
        raise ArgumentError(f"{resolved} is a folder; spec names the .py file to write")
    text = str(args["source"])
    replaced = ""
    if resolved.is_file():
        if resolved.read_text(encoding="utf-8", errors="replace") == text:
            # nothing written: a file someone else wrote stays theirs, so
            # sending its text never makes it the server's to replace
            return f"{resolved} unchanged"
        if untouched(resolved):
            replaced = ", replacing what this server wrote there"
        elif not args.get("force"):
            raise ArgumentError(
                f"{resolved} exists and this server did not write it, or it was edited since; "
                "pass force: true only if the user asked to replace it, or choose another spec"
            )
        else:
            replaced = ", replacing the file there (force)"
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(text, encoding="utf-8", newline="\n")
    remember([resolved])
    return f"wrote {resolved} ({len(text.encode('utf-8'))} bytes{replaced})"


def _object(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required}


def _new_target(args: dict[str, Any]) -> list[str]:
    """The file new_diagram writes, named as the command names it."""
    from ..cli.user.new import _document

    if args.get("template"):
        return [str(_document(Path(args.get("path") or str(args["template"]))))]
    if not args.get("example"):
        return []
    target = Path(args.get("path") or f"{Path(str(args['example'])).stem}.py")
    return [str(target if target.suffix == ".py" else target.with_suffix(".py"))]


def _recipe_target(args: dict[str, Any]) -> list[str]:
    out = Path(str(args["svg"]))
    return [str(out if out.suffix.lower() == ".svg" else out.with_suffix(".svg"))]


_SOURCE = "a document, a diagram file, or a page or picture carrying one"

TOOLS: tuple[Tool, ...] = (
    Tool(
        name="compose",
        title="Compose a diagram file",
        description="Run a Python diagram file (with Diagram(...), frames as with-blocks) and "
        "export its diagram: an editable HTML page, an SVG and a PNG; draw.io and a Terraform "
        "skeleton on request.",
        properties={"spec": _string("the diagram file (.py)"), **_EXPORT},
        required=("spec",),
        destructive=True,
        argv=lambda a: ["compose", a["spec"], *_export_options(a)],
    ),
    Tool(
        name="compose_source",
        title="Compose diagram code",
        description="Write a diagram file from its text, then compose it (for a host without "
        "file tools). Send a fixed version to the same spec: a file this server wrote is "
        "replaced; any other needs force.",
        properties={
            "source": _string("the diagram file's Python text"),
            "spec": _string("the file to write (default diagram.py)"),
            **_EXPORT,
        },
        required=("source",),
        destructive=True,
        prepare=_write_source,
        argv=lambda a: ["compose", a.get("spec") or "diagram.py", *_export_options(a)],
    ),
    Tool(
        name="export_project",
        title="Export a document",
        description="Export a .infragram.json document, or a picture carrying one, to HTML, SVG "
        "and PNG; draw.io and Terraform on request.",
        properties={"document": _string("the .infragram.json document, or a picture"), **_EXPORT},
        required=("document",),
        destructive=True,
        argv=lambda a: ["export:project", a["document"], *_export_options(a)],
    ),
    Tool(
        name="check",
        title="Check documents and pages",
        description="Check .infragram.json documents and exported HTML, SVG and PNG: structure, "
        "real components, and an SVG's picture.",
        properties={"paths": _strings("the files to check")},
        required=("paths",),
        read_only=True,
        argv=lambda a: ["check", *map(str, a["paths"]), "--json"],
    ),
    Tool(
        name="verify_render",
        title="Verify a render",
        description="Render a diagram several times, prove the passes identical, and check the "
        "picture in both looks. With output_dir it writes the rendered SVGs there.",
        properties={
            "sources": _strings("exported pages or .infragram.json documents"),
            "passes": _count("renders to compare (default 3)"),
            "display": _string("looks to check", enum=["project", "card", "icon", "both"]),
            "output_dir": _string("write the rendered SVGs here, replacing any there"),
        },
        required=("sources",),
        destructive=True,
        argv=lambda a: [
            "verify:render",
            *map(str, a["sources"]),
            *_optional("--passes", a.get("passes")),
            *_optional("--display", a.get("display")),
            *_optional("--output-dir", a.get("output_dir")),
        ],
    ),
    Tool(
        name="check_policy",
        title="Check a diagram's policy",
        description="Check a diagram against the policy rules (a database in a public subnet, "
        "the internet reaching a database or private subnet, SSH, RDP or all ports open), and a "
        "Terraform folder with Checkov or Trivy when installed.",
        properties={
            "sources": _strings("documents, diagram files, pages, or Terraform folders"),
            "scanner": _string(
                "for a folder (default auto)", enum=["auto", "checkov", "trivy", "none"]
            ),
            "strict": _flag("fail when anything is found"),
        },
        required=("sources",),
        read_only=True,
        json_result=True,
        output=_JSON_OUTPUT,
        argv=lambda a: [
            "check:policy",
            *map(str, a["sources"]),
            "--json",
            *_optional("--scanner", a.get("scanner")),
            *(["--strict"] if a.get("strict") else []),
        ],
    ),
    Tool(
        name="check_terraform",
        title="Check a diagram's Terraform",
        description="Show a diagram's Terraform works without deploying it: fmt, init and "
        "validate offline, then a plan against mocked providers; no cloud is called. Writes each "
        "plan as <output_dir>/<folder>.plan.txt, replacing it. Needs the Terraform CLI.",
        properties={
            "sources": _strings("documents, diagram files, pages or Terraform folders"),
            "style": _string(
                "for a diagram: which skeleton", enum=["both", "resources", "modules"]
            ),
            "output_dir": _string("where the plans go (default dist)"),
            "var_files": _strings(".tfvars files"),
            "variables": _strings("NAME=VALUE pairs, as terraform plan -var takes them"),
            "keep": _string("keep the checked copies in this new or empty folder"),
        },
        required=("sources",),
        destructive=True,
        argv=lambda a: [
            "check:terraform",
            *map(str, a["sources"]),
            *_optional("--style", a.get("style")),
            *_optional("--output-dir", a.get("output_dir")),
            *_repeat("--var-file", a.get("var_files")),
            *_repeat("--var", a.get("variables")),
            *_optional("--keep", a.get("keep")),
        ],
    ),
    Tool(
        name="diff",
        title="Draw what changed",
        description="What changed between two versions of a diagram (each a document, diagram "
        "file or picture carrying one): elements and wires added, changed and removed, reported "
        "and drawn on the second with Terraform plan marks.",
        properties={
            "before": _string("the earlier version"),
            "after": _string("the later version"),
            "report_only": _flag("report what changed; draw nothing"),
            "comment": _string("also write the report as Markdown for a pull request"),
            **_EXPORT,
        },
        required=("before", "after"),
        destructive=True,
        json_result=True,
        output=_JSON_OUTPUT,
        argv=lambda a: [
            "diff",
            a["before"],
            a["after"],
            "--json",
            *(["--report-only"] if a.get("report_only") else []),
            *_optional("--comment", a.get("comment")),
            *_export_options(a),
        ],
    ),
    Tool(
        name="views",
        title="List a diagram's views",
        description="What view can draw: the views a diagram declares, with their rules, and "
        "every frame by level with the components it holds.",
        properties={"source": _string(_SOURCE)},
        required=("source",),
        read_only=True,
        json_result=True,
        output=_JSON_OUTPUT,
        argv=lambda a: ["views", a["source"], "--json"],
    ),
    Tool(
        name="export_set",
        title="Export a set of diagrams",
        description="Export every diagram in a folder (*.py and *.infragram.json): one folder "
        "each with a copy of its source, every file checked, and a README that rebuilds the set.",
        properties={
            "folder": _string("the folder holding the diagrams"),
            "passes": {
                "type": "integer",
                "minimum": 0,
                "description": "renders compared per page (default 3; 0 skips)",
            },
            "jobs": _count("diagrams drawn at once (default 1)"),
            **_export("view", "title", "verify", "preview"),
        },
        required=("folder",),
        destructive=True,
        argv=lambda a: [
            "export:set",
            a["folder"],
            *_optional("--passes", a.get("passes")),
            *_optional("--jobs", a.get("jobs")),
            # a set checks every file itself, and has no --title or --view
            *_export_options({**a, "verify": False, "title": None, "view": None}),
        ],
    ),
    Tool(
        name="costs",
        title="Add up what a diagram costs",
        description="What a diagram costs: the total, each frame's and each priced component's, "
        "from the prices it carries, the cloud's prices or an Infracost breakdown.",
        properties={
            "source": _string(_SOURCE),
            "prices": _PRICES,
            "infracost": _INFRACOST,
            "csv": _string("also write the rollup as CSV to this file"),
            "force": _FORCE,
        },
        required=("source",),
        destructive=True,
        json_result=True,
        output=_JSON_OUTPUT,
        argv=lambda a: [
            "costs",
            a["source"],
            "--json",
            *_price_flags(a.get("prices")),
            *_optional("--infracost", a.get("infracost")),
            *_optional("--csv", a.get("csv")),
            *(["--force"] if a.get("force") else []),
        ],
    ),
    Tool(
        name="import_terraform",
        title="Draw existing Terraform",
        description="Draw a Terraform configuration folder, plan (terraform show -json) or "
        "state: an editable diagram file, a report of every resource, and the export. A plan's "
        "changes are marked; corrections in <diagram>.overrides.toml apply on every import.",
        properties={
            "source": _string("a configuration folder, a plan or state JSON, or terraform.tfstate"),
            "var_files": _strings(".tfvars files"),
            "variables": _strings("NAME=VALUE pairs, as terraform plan -var takes them"),
            "comment": _string("also write the plan's changes as Markdown to this file"),
            **_IMPORT,
            **_export("title"),
        },
        required=("source",),
        destructive=True,
        argv=lambda a: [
            "import:terraform",
            a["source"],
            *_repeat("--var-file", a.get("var_files")),
            *_repeat("--var", a.get("variables")),
            *_optional("--comment", a.get("comment")),
            *_import_options(a),
        ],
    ),
    Tool(
        name="import_diagram",
        title="Draw another tool's diagram",
        description="Draw a draw.io, Mermaid, PlantUML, Excalidraw or Visio file, or a Markdown "
        "page's diagram blocks: a diagram file per diagram, a report of each shape, and the "
        "export.",
        properties={
            "source": _string("the file to read"),
            "format": _string(
                "default: told by its name, then its contents",
                enum=["drawio", "mermaid", "plantuml", "excalidraw", "visio", "markdown"],
            ),
            "pages": _strings("only these diagrams, by title or 1-based number"),
            "list_only": _flag("list the diagrams the file holds and stop"),
            **_IMPORT,
            **_export("title"),
        },
        required=("source",),
        destructive=True,
        argv=lambda a: [
            "import:diagram",
            a["source"],
            *_optional("--format", a.get("format")),
            *_repeat("--page", a.get("pages")),
            *(["--list"] if a.get("list_only") else []),
            *_import_options(a),
        ],
    ),
    Tool(
        name="discover",
        title="Draw a live cloud account",
        description="Draw a live Azure estate or a Kubernetes cluster, read-only through az or "
        "kubectl as the user is signed in: a diagram file, a report, and the export.",
        properties={
            "cloud": _string("the cloud to read", enum=["azure", "kubernetes"]),
            "subscription": _string("the Azure subscription"),
            "resource_groups": _strings("Azure resource groups"),
            "source": _string(
                "Azure: az list calls (cli, default) or one Resource Graph query",
                enum=["cli", "resource-graph"],
            ),
            "context": _string("the kubeconfig context"),
            "namespaces": _strings("Kubernetes namespaces (default: all)"),
            "include_system": _flag("Kubernetes: also kube-system and the other system ones"),
            **_IMPORT,
            **_export("title"),
        },
        required=("cloud",),
        destructive=True,
        idempotent=False,
        open_world=True,
        argv=lambda a: [
            f"discover:{a['cloud']}",
            *_optional("--subscription", a.get("subscription")),
            *_repeat("--resource-group", a.get("resource_groups")),
            *_optional("--source", a.get("source")),
            *_optional("--context", a.get("context")),
            *_repeat("--namespace", a.get("namespaces")),
            *(["--include-system"] if a.get("include_system") else []),
            *_import_options(a),
        ],
    ),
    Tool(
        name="export_azure",
        title="Draw Azure inventory or a saved snapshot",
        description="Read Azure Resource Graph through the signed-in az session, across selected "
        "subscriptions, and draw it by network or by resource group (grouping). Save a raw "
        "snapshot to replay offline; unknown resource types keep a generic icon and are reported.",
        properties={
            "subscriptions": _strings("subscription names or ids (default: the current one)"),
            "all_subscriptions": _flag("every enabled subscription the az session can see"),
            "management_groups": _strings("every enabled subscription under these groups"),
            "resource_groups": _strings("resource-group name patterns, * and ? wildcards"),
            "exclude_types": _strings("ARM resource-type patterns to leave out"),
            "from_snapshot": _string("read this saved snapshot instead of calling Azure"),
            "snapshot_out": _string("also save the raw snapshot to this JSON file"),
            "grouping": _string(
                "by network, by resource group, or both (two diagrams)",
                enum=["network", "groups", "both"],
            ),
            "view": _string(
                "deprecated: the old name of grouping", enum=["network", "groups", "both"]
            ),
            "everything": _flag("include plumbing and resource groups managed by services"),
            "references": _flag("also wire resources to resources their properties reference"),
            "slug": _string("the output file name, without an extension"),
            **{key: value for key, value in _export("view", "size").items() if key != "export"},
            "export": {
                **_EXPORT["export"],
                "description": "rarely needed: scale (PNG, default 3); background (paper, "
                "transparent or a hex colour); verify (check what is written); title (in place "
                "of the drawing's)",
                "properties": {
                    key: _RARE[key] for key in ("scale", "background", "verify", "title")
                },
            },
        },
        destructive=True,
        idempotent=False,
        open_world=True,
        argv=lambda a: [
            "export:azure",
            *_repeat("--subscription", a.get("subscriptions")),
            *(["--all-subscriptions"] if a.get("all_subscriptions") else []),
            *_repeat("--management-group", a.get("management_groups")),
            *_repeat("--resource-group", a.get("resource_groups")),
            *_repeat("--exclude-type", a.get("exclude_types")),
            *_optional("--from-snapshot", a.get("from_snapshot")),
            *_optional("--snapshot-out", a.get("snapshot_out")),
            *_optional("--grouping", a.get("grouping") or a.get("view")),
            *(["--all"] if a.get("everything") else []),
            *(["--references"] if a.get("references") else []),
            *_optional("--slug", a.get("slug")),
            *[
                part
                for key, flag in (
                    ("formats", "--formats"),
                    ("output_dir", "--output-dir"),
                    ("display", "--display"),
                    ("theme", "--theme"),
                    ("scale", "--scale"),
                    ("background", "--background"),
                    ("title", "--title"),
                )
                for part in _optional(flag, a.get(key))
            ],
            *(["--no-title"] if a.get("no_title") else []),
            *(["--verify"] if a.get("verify", True) else []),
            *(["--force"] if a.get("force") else []),
        ],
    ),
    Tool(
        name="new_diagram",
        title="Start a diagram file",
        description="Copy a shipped example (list_examples) as a Python diagram file to edit and "
        "compose, or a template (list_templates) as a .infragram.json document, with its own "
        "title and slug.",
        properties={
            "example": _string("the example to start from"),
            "template": _string("or the template, in place of an example"),
            "path": _string(
                "the file to write (default <example>.py or <template>.infragram.json)"
            ),
            "title": _string("the diagram's title"),
            "force": _FORCE,
        },
        destructive=True,
        targets=_new_target,
        argv=lambda a: [
            "new",
            *(["--template", a["template"]] if a.get("template") else [a.get("example") or ""]),
            *([a["path"]] if a.get("path") else []),
            *_optional("--title", a.get("title")),
            *(["--force"] if a.get("force") else []),
        ],
    ),
    Tool(
        name="layout_save",
        title="Keep the editor's layout",
        description="Keep what the user moved in the editor: read what the editor saved and "
        "write <diagram>.layout.json beside the diagram file (replacing it), which compose then "
        "draws from. The diagram file is never touched.",
        properties={
            "saved": _string("what the editor saved: a .infragram.json, the page, or a picture"),
            "spec": _string("the diagram file the layout belongs to"),
        },
        required=("saved", "spec"),
        destructive=True,
        argv=lambda a: ["layout:save", a["saved"], "--for", a["spec"]],
    ),
    Tool(
        name="list_templates",
        title="List the templates",
        description="List the shipped .infragram.json templates: file, title, kind, libraries "
        "and size; each is also a resource.",
        properties={},
        read_only=True,
        answer=_templates,
        output=_object(
            {
                "folder": {"type": "string"},
                "templates": {"type": "array", "items": {"type": "object"}},
            },
            ["folder", "templates"],
        ),
    ),
    Tool(
        name="list_examples",
        title="List the examples",
        description="List the shipped example diagram files new_diagram copies, with what each "
        "draws; each is also a resource.",
        properties={},
        read_only=True,
        answer=_examples,
        output=_object({"examples": {"type": "array", "items": {"type": "object"}}}, ["examples"]),
    ),
    Tool(
        name="find_components",
        title="Find node classes",
        description="Find the node and frame classes a diagram file imports by name, service, "
        "icon or common names ('s3', 'aks', 'load balancer', 'vpc'): import lines, best first.",
        properties={
            "query": _string("words to match, all of them; leave out to list a whole library"),
            "library": _string("only this library: azure, kubernetes, databricks, frames..."),
            "libraries": _flag("list the libraries and how many classes each has"),
            "limit": _count("the most to list (default 20 for a query, all for a library)"),
        },
        read_only=True,
        answer=_find,
        output=_object(
            {
                "matches": {
                    "type": "array",
                    "items": _object(
                        {"import": {"type": "string"}, "title": {"type": "string"}},
                        ["import", "title"],
                    ),
                },
                "more": {"type": "integer"},
                "libraries": {"type": "array", "items": {"type": "object"}},
            },
            ["matches", "more"],
        ),
    ),
    Tool(
        name="recipes",
        title="List the 3D recipes",
        description="The 3D items drawn by spec (Iso(..., recipe=...)): each recipe's knobs and "
        "defaults, the families and badge glyphs; with a name, that recipe and an Iso(...) line.",
        properties={"name": _string("one recipe (default: all)")},
        read_only=True,
        json_result=True,
        output=_JSON_OUTPUT,
        argv=lambda a: ["recipes", *([a["name"]] if a.get("name") else []), "--json"],
    ),
    Tool(
        name="draw_recipe",
        title="Draw one 3D item",
        description="Render one 3D recipe to an SVG, to see it before placing it (needs Chromium).",
        properties={
            "name": _string("the recipe"),
            "svg": _string("the SVG to write"),
            "set": _strings("knob values as knob=value, e.g. units=3"),
            "family": _string("the family, which picks the colour"),
            "colour": _string("a colour in place of the family's"),
            "glyph": _string("the badge: a glyph name, or path data"),
            "no_badge": _flag("draw no badge"),
            "force": _FORCE,
        },
        required=("name", "svg"),
        destructive=True,
        targets=_recipe_target,
        argv=lambda a: [
            "recipes",
            a["name"],
            "--svg",
            a["svg"],
            *[part for value in a.get("set") or [] for part in ("--set", str(value))],
            *_optional("--family", a.get("family")),
            *_optional("--colour", a.get("colour")),
            *_optional("--glyph", a.get("glyph")),
            *(["--no-badge"] if a.get("no_badge") else []),
            *(["--force"] if a.get("force") else []),
        ],
    ),
    Tool(
        name="docs",
        title="Read a reference document",
        description="The skill's reference documents (compose, frames, export, providers/azure...): "
        "the list, or one in full.",
        properties={"name": _string("the document: compose, export, providers/azure ...")},
        read_only=True,
        argv=lambda a: ["docs", *([a["name"]] if a.get("name") else [])],
    ),
)
_BY_NAME = {tool.name: tool for tool in TOOLS}
