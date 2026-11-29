"""Header view: the document bar (title, theme, downloads) and the toolbar.

Styles: header.css.

Every control here is one of the ``md-*`` components. The hooks are this
edition's own -- ``data-theme-choice``, ``data-download-*``,
``data-editor-action`` -- so the runtime that drove the old chrome drives
this one unchanged.
"""

from __future__ import annotations

from html import escape

from ..branding import mascot_uri
from ..components import icon_button, segmented
from ..icons import icon

#: The Terraform items of the download menu, one a style the page carries,
#: in the order they are offered: style, label, and what the folder holds.
TERRAFORM_ITEMS = (
    ("resources", "Terraform", "The diagram's Terraform skeleton, as plain resources"),
    (
        "modules",
        "Terraform, registry modules",
        "The diagram's Terraform skeleton, calling the public registry's modules where one fits",
    ),
)

#: The workspace palettes, in the order they are offered. Darker is the dark
#: theme on neutral near-black surfaces rather than blue-tinted ones.
THEMES = (("light", "Light"), ("dark", "Dark"), ("darker", "Darker"))


def theme_menu() -> str:
    """The palette: a menu of the workspace themes, the page's own checked.

    A toggle can only name the other one. Three themes need a list, so each
    row carries a swatch of the surface and accent it would bring.
    """

    items = "".join(
        f'<button type="button" class="md-list-item theme-choice" role="menuitemradio" data-theme-choice="{value}" '
        f'aria-checked="{str(value == "light").lower()}">'
        f'<span class="theme-swatch theme-swatch--{value}" aria-hidden="true"></span>'
        f'<span class="md-list-item__text"><span class="md-list-item__headline">{label}</span></span></button>'
        for value, label in THEMES
    )
    return f"""<details class="md-menu-anchor theme-menu" data-theme-menu>
              <summary class="md-icon-button md-icon-button--sm" data-theme-toggle aria-label="Theme: Light" title="Theme: Light">{icon("palette")}</summary>
              <div class="md-menu" role="menu" aria-label="Theme">
                <span class="md-menu__header">Theme</span>
                {items}
              </div>
            </details>"""


#: The picture options the download menu offers, each spelled as the command
#: line spells it (cli/user/options.py) so a page and an export mean the same
#: thing: ``--theme``, ``--display`` and ``--size``. The defaults are the
#: command line's too: light, the document's own look, fit.
EXPORT_THEME_CHOICES = (("light", "Light"), ("dark", "Dark"))
EXPORT_DISPLAY_CHOICES = (("icon", "Icons"), ("card", "Cards"))
EXPORT_SIZE_CHOICES = (
    ("fit", "Fit"),
    ("slide-16x9", "Slide 16:9"),
    ("print-a4-landscape", "A4 landscape"),
    ("doc-inline", "Doc page"),
)
#: The PNG scales on offer; 2x is the page's default.
PNG_SCALES = (1, 2, 3, 4)


def _size_options() -> str:
    """The Size choices, each carrying its canvas (exports/presets.py), so the
    page frames a picture on the same canvas ``--size`` does."""
    from ....exports.presets import SIZE_PRESETS

    options = []
    for value, label in EXPORT_SIZE_CHOICES:
        preset = SIZE_PRESETS[value]
        canvas = (
            f' data-width="{preset.width}" data-height="{preset.height}"'
            f' data-margin="{preset.margin}"'
            if preset.width and preset.height
            else ""
        )
        selected = " selected" if value == "fit" else ""
        options.append(f'<option value="{value}"{canvas}{selected}>{escape(label)}</option>')
    return "".join(options)


def download_menu(terraform: tuple[str, ...] = ()) -> str:
    """Download: one bordered menu button in the header, not loose ones.

    The menu opens on the picture options -- scale, theme, display, size,
    title, legend -- and below them the files, grouped: the picture (PNG,
    SVG, draw.io), the source (the template and the page) and, when the page
    carries any, the Terraform. ``terraform`` names the Terraform styles the
    page carries (editor/terraform_payload.py, for a diagram the Terraform
    export writes for): each is an item that downloads its folder as a .zip.
    A page that carries none offers none. Nothing in it is blue: the button
    only opens the menu, and a row downloads its file when chosen.
    """

    def item(attrs: str, label: str, detail: str, leading: str, description: str) -> str:
        return (
            f'<button type="button" class="md-list-item download-format" data-download-action {attrs}>'
            f'<span class="md-list-item__leading">{leading}</span>'
            f'<span class="md-list-item__text"><span class="md-list-item__headline">{label}</span>'
            f'<span class="md-list-item__supporting">{description}</span></span>'
            f'<span class="md-list-item__trailing">{detail}</span></button>'
        )

    def group(name: str, items: str, attrs: str = "") -> str:
        key = name.lower()
        return (
            f'<div role="group" aria-labelledby="download-group-{key}"{attrs}>'
            f'<span class="md-menu__header" id="download-group-{key}">{name}</span>{items}</div>'
        )

    terraform_items = "".join(
        item(
            f'data-download-terraform="{style}" title="{escape(what, quote=True)}"',
            escape(label),
            ".zip",
            icon("terraform"),
            "Infrastructure code",
        )
        for style, label, what in TERRAFORM_ITEMS
        if style in terraform
    )
    if terraform_items:
        terraform_items = group("Infrastructure", terraform_items, " data-download-infrastructure")
    scale = segmented(
        "download-scale",
        tuple(
            (
                f"{value}×",
                f'data-png-scale-choice="{value}" aria-label="{value}× scale"',
                f"PNG at {value}×",
                value == 2,
            )
            for value in PNG_SCALES
        ),
    )
    theme = segmented(
        "download-theme",
        tuple(
            (label, f'data-export-theme-choice="{value}"', f"{label} picture", value == "light")
            for value, label in EXPORT_THEME_CHOICES
        ),
    )
    # which look is pressed is the document's own, which the page knows
    display = segmented(
        "download-display",
        tuple(
            (
                label,
                f'data-export-display-choice="{value}"',
                f"Components as {label.lower()}",
                False,
            )
            for value, label in EXPORT_DISPLAY_CHOICES
        ),
    )
    close = icon_button(
        "close", "Close", attrs="data-download-close", classes="download-panel__close"
    )
    picture = group(
        "Picture",
        item("data-download-png", "PNG image", ".png", icon("image"), "For slides and documents")
        + item("data-download-svg", "SVG vector", ".svg", icon("vector"), "Sharp at any zoom")
        + item(
            "data-download-drawio", "draw.io file", ".drawio", icon("diagram"), "Edit it in draw.io"
        ),
    )
    source = group(
        "Source",
        item(
            "data-download-template",
            "Template",
            ".infragram.json",
            icon("file-code"),
            "Reuse this project",
        )
        + item(
            "data-download-html", "Editor page", ".html", icon("browser"), "Open and edit offline"
        ),
    )
    return f"""<details class="md-menu-anchor download-menu" data-download-menu>
              <summary class="md-button md-button--outlined" aria-label="Download" aria-haspopup="dialog">{icon("download")}<span class="download-menu__label">Download</span>{icon("expand", extra_class="md-expand-icon")}</summary>
              <div class="md-menu download-panel" role="dialog" aria-labelledby="download-panel-title">
                <div class="download-panel__heading"><strong id="download-panel-title">Download</strong>{close}</div>
                <div class="download-panel__body">
                  <div class="download-options" role="group" aria-label="Picture options">
                    <div class="download-option download-option--stacked"><div class="download-option__label"><span id="download-scale">Scale</span><span class="download-option__value" data-png-scale-label>2×</span></div>{scale}</div>
                    <div class="download-option"><span id="download-theme">Theme</span>{theme}</div>
                    <div class="download-option"><span id="download-display">Display</span>{display}</div>
                    <label class="download-option"><span>Size</span><select class="md-field__input" data-export-size>{_size_options()}</select></label>
                    <p class="download-option__note" data-export-size-note hidden></p>
                    <label class="download-check"><input type="checkbox" class="md-checkbox" data-legend-setting="titleBlock"><span>Include title</span></label>
                    <label class="download-check"><input type="checkbox" class="md-checkbox" data-legend-setting="exportLegend"><span>Include legend</span></label>
                    <p class="download-option__hint">Size applies to PNG and SVG, scale to PNG.</p>
                  </div>
                  <div class="download-files">{picture}{source}{terraform_items}</div>
                </div>
              </div>
            </details>"""


def toolbar() -> str:
    """The diagram controls: edit, zoom, grid."""
    return f"""        <div class="editor-toolbar" role="toolbar" aria-label="Diagram controls">
          <div class="toolbar-group" role="group" aria-label="Edit graph">
            {icon_button("library", "Components", attrs='data-editor-action="library" title="Components: tap one to add it"')}
            {icon_button("help", "Keyboard shortcuts", attrs='data-editor-action="shortcuts" title="Keyboard shortcuts (?)"')}
            {icon_button("undo", "Undo", attrs='data-editor-action="undo"')}
            {icon_button("redo", "Redo", attrs='data-editor-action="redo"')}
            {icon_button("delete", "Delete selection", attrs='data-editor-action="delete"')}
          </div>
          <div class="toolbar-group" role="group" aria-label="Zoom canvas">
            {icon_button("zoom-out", "Zoom out", attrs='data-editor-action="zoom-out"')}
            <button type="button" class="md-button md-button--text zoom-value" data-editor-action="zoom-reset" data-zoom-value title="Reset zoom to 100%" aria-label="Reset zoom to 100%">100%</button>
            {icon_button("zoom-in", "Zoom in", attrs='data-editor-action="zoom-in"')}
            {icon_button("fit", "Fit diagram to window", attrs='data-editor-action="zoom-fit"')}
          </div>
          <div class="toolbar-group" role="group" aria-label="Layout">
            {icon_button("tidy", "Tidy layout", attrs='data-editor-action="tidy-layout" title="Tidy layout: put every component, frame and pinned wire back where the layout placed it"')}
          </div>
          {icon_button("grid", "Grid", toggle=True, attrs='data-editor-action="toggle-grid" aria-pressed="false"')}
        </div>"""


def header(
    title: str,
    architecture_label: str,
    component_count: int,
    *,
    terraform: tuple[str, ...] = (),
) -> str:
    """The document bar and the diagram toolbar.

    Notes belong in companion documentation, outside the drawing. ``terraform`` is what
    :func:`download_menu` offers of the diagram's Terraform.
    """
    return f"""      <header class="editor-header" data-editor-header>
        <div class="document-bar">
          <div class="document-copy">
            <strong data-document-title title="{escape(title, quote=True)}">{escape(title)}</strong>
            <small>{escape(architecture_label)} architecture</small>
          </div>
          <div class="document-actions">
            <span class="sr-only" data-search-status aria-live="polite">{component_count} components</span>
            <span class="local-state" data-local-state aria-live="polite"></span>
            {download_menu(terraform)}
            {theme_menu()}
            <img class="app-mascot" src="{mascot_uri(64)}" width="40" height="40" alt="Infragram Azure pangolin mascot" title="Infragram Azure">
          </div>
          <div class="document-views" role="group" aria-label="View">
            <button type="button" class="md-button md-button--outlined view-toggle" data-comments-toggle aria-pressed="false" aria-haspopup="dialog" title="Comments on this diagram: read them, add yours, download them">{icon("comment")}<span class="document-action-label">Comments</span><span class="comments-count" data-comments-count></span></button>
            <button type="button" class="md-button md-button--outlined view-toggle" data-inventory-toggle aria-pressed="false" title="The inventory: every resource as a table, beside or under the map">{icon("table")}<span class="document-action-label">Inventory</span></button>
            <button type="button" class="md-button md-button--outlined view-toggle" data-edit-mode aria-pressed="true" title="Editing tools: the component library and the inspector">{icon("edit")}<span class="document-action-label">Edit</span></button>
          </div>
        </div>
{toolbar()}
      </header>"""


__all__ = [
    "EXPORT_DISPLAY_CHOICES",
    "EXPORT_SIZE_CHOICES",
    "EXPORT_THEME_CHOICES",
    "PNG_SCALES",
    "TERRAFORM_ITEMS",
    "download_menu",
    "header",
    "theme_menu",
    "toolbar",
]
