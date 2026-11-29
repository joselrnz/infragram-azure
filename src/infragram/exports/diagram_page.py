"""A sequence, class or schema diagram as one offline page to look at.

The page is the editor's chrome kept to what a drawing that is not edited
here needs: the title and kind in a top bar; zoom out, the zoom level (which
fits the drawing again), zoom in; and a Download menu with every file the
diagram exports (SVG, PNG drawn in the page at twice the size, Mermaid,
draw.io, the JSON document). The drawing pans by dragging and zooms with the
wheel, ``+``, ``-`` and ``0`` (fit). Everything rides in the one file: the
SVG inline, the other downloads as JSON in a script block. The drawing is
the renderer's own, so it is the light picture whatever the page; the chrome
uses the editor's light tokens beside it.
"""

from __future__ import annotations

import json
from html import escape

__all__ = ["render_diagram_page"]

#: What each download is called in the menu, its file name suffix and type.
_DOWNLOADS = {
    "svg": ("SVG picture", ".svg", "image/svg+xml"),
    "png": ("PNG picture, 2x", ".png", "image/png"),
    "mermaid": ("Mermaid source", ".mmd", "text/plain"),
    "drawio": ("draw.io file", ".drawio", "application/xml"),
    "json": ("Document", ".json", "application/json"),
}

_STYLE = """
:root{--surface:#FFFFFF;--canvas:#E5E7EB;--on-surface:#1D1F20;--on-surface-variant:#676C6F;
--outline:#CFD2D3;--outline-variant:#E4E6E7;--hover:rgba(29,31,32,.08);--focus:#006399;
--radius:6px;--radius-menu:8px;--h:28px;--shadow-menu:0 4px 16px rgba(16,24,40,.10),0 1px 3px rgba(16,24,40,.08);
--face:'Inter','Segoe UI',system-ui,sans-serif;color-scheme:light}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--canvas);color:var(--on-surface);font:400 13px/20px var(--face)}
header{position:fixed;inset:0 0 auto 0;height:48px;display:flex;align-items:center;gap:12px;
padding:0 12px 0 16px;background:var(--surface);border-bottom:1px solid var(--outline-variant);z-index:2}
h1{margin:0;font:500 14px/20px var(--face);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.kind{color:var(--on-surface-variant);white-space:nowrap}
.spacer{flex:1}
.group{display:flex;gap:4px;align-items:center}
button{height:var(--h);min-width:var(--h);padding:0 10px;border:1px solid var(--outline);border-radius:var(--radius);
background:var(--surface);color:var(--on-surface);font:500 13px/20px var(--face);cursor:pointer}
button:hover{background-color:var(--hover)}
button:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
button.level{min-width:56px;font-variant-numeric:tabular-nums}
.menu-wrap{position:relative}
[role=menu]{position:absolute;right:0;top:calc(100% + 4px);min-width:240px;padding:4px;margin:0;list-style:none;
background:var(--surface);border:1px solid var(--outline-variant);border-radius:var(--radius-menu);box-shadow:var(--shadow-menu)}
[role=menu] button{display:flex;width:100%;justify-content:space-between;gap:16px;border:0;border-radius:4px;
padding:0 8px;height:32px;font-weight:400;text-align:left}
[role=menu] .ext{color:var(--on-surface-variant);white-space:nowrap}
[role=menu] button{white-space:nowrap}
main{position:fixed;inset:48px 0 0 0;overflow:hidden;cursor:grab;touch-action:none}
main.dragging{cursor:grabbing}
#sheet{position:absolute;left:0;top:0;transform-origin:0 0;background:#FFFFFF;
border:1px solid var(--outline);line-height:0}
#sheet svg{display:block}
@media (max-width:560px){.kind{display:none}header{gap:8px;padding:0 8px 0 12px}}
"""

_SCRIPT = """
(() => {
  const files = JSON.parse(document.getElementById('downloads').textContent);
  const main = document.querySelector('main'), sheet = document.getElementById('sheet');
  const svg = sheet.querySelector('svg'), level = document.getElementById('level');
  const box0 = svg.getBoundingClientRect(), view = svg.viewBox && svg.viewBox.baseVal;
  const width = (view && view.width) || box0.width || 1;
  const height = (view && view.height) || box0.height || 1;
  svg.setAttribute('width', width); svg.setAttribute('height', height);
  let scale = 1, x = 0, y = 0;
  const draw = () => {
    sheet.style.transform = `translate(${x}px,${y}px) scale(${scale})`;
    level.textContent = `${Math.round(scale * 100)}%`;
  };
  const fit = () => {
    const box = main.getBoundingClientRect(), pad = 24;
    const room = Math.min((box.width - 2 * pad) / width, (box.height - 2 * pad) / height);
    scale = Math.min(2, Math.max(0.1, room));  // the zoom buttons' own floor and a sane ceiling
    x = (box.width - width * scale) / 2; y = Math.max(pad, (box.height - height * scale) / 2);
    draw();
  };
  const zoom = (factor, cx, cy) => {
    const box = main.getBoundingClientRect();
    cx = cx ?? box.width / 2; cy = cy ?? box.height / 2;
    const next = Math.min(8, Math.max(0.1, scale * factor));
    x = cx - (cx - x) * next / scale; y = cy - (cy - y) * next / scale; scale = next; draw();
  };
  document.getElementById('zoom-in').onclick = () => zoom(1.25);
  document.getElementById('zoom-out').onclick = () => zoom(0.8);
  level.onclick = fit;
  main.addEventListener('wheel', event => {
    event.preventDefault();
    const box = main.getBoundingClientRect();
    zoom(Math.exp(-event.deltaY / 400), event.clientX - box.left, event.clientY - box.top);
  }, {passive: false});
  let drag = null;
  main.addEventListener('pointerdown', event => {
    drag = {px: event.clientX, py: event.clientY, x, y}; main.setPointerCapture(event.pointerId);
    main.classList.add('dragging');
  });
  main.addEventListener('pointermove', event => {
    if (!drag) return;
    x = drag.x + event.clientX - drag.px; y = drag.y + event.clientY - drag.py; draw();
  });
  const stop = () => { drag = null; main.classList.remove('dragging'); };
  main.addEventListener('pointerup', stop); main.addEventListener('pointercancel', stop);
  addEventListener('keydown', event => {
    if (event.target.closest && event.target.closest('[role=menu]')) return;
    if (event.key === '+' || event.key === '=') zoom(1.25);
    else if (event.key === '-') zoom(0.8);
    else if (event.key === '0') fit();
  });
  addEventListener('resize', fit);

  const opener = document.getElementById('download'), menu = document.getElementById('download-menu');
  const items = [...menu.querySelectorAll('button')];
  const close = () => { menu.hidden = true; opener.setAttribute('aria-expanded', 'false'); };
  const open = () => { menu.hidden = false; opener.setAttribute('aria-expanded', 'true'); items[0].focus(); };
  opener.onclick = () => (menu.hidden ? open() : close());
  menu.addEventListener('keydown', event => {
    const at = items.indexOf(document.activeElement);
    if (event.key === 'Escape') { close(); opener.focus(); }
    else if (event.key === 'ArrowDown') { event.preventDefault(); items[(at + 1) % items.length].focus(); }
    else if (event.key === 'ArrowUp') { event.preventDefault(); items[(at - 1 + items.length) % items.length].focus(); }
  });
  addEventListener('pointerdown', event => {
    if (!menu.hidden && !event.target.closest('.menu-wrap')) close();
  });
  const save = (blob, name) => {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob); link.download = name;
    document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  const picture = () => new XMLSerializer().serializeToString(svg);
  items.forEach(item => item.onclick = () => {
    const kind = item.dataset.kind, file = files[kind];
    close();
    if (kind === 'svg') return save(new Blob([picture()], {type: file.type}), file.name);
    if (kind === 'png') {
      const image = new Image();
      // twice the size, short of the 16.7 million pixels some browsers allow a canvas
      const factor = Math.min(2, Math.sqrt(16000000 / (width * height)));
      image.onload = () => {
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(width * factor); canvas.height = Math.round(height * factor);
        const context = canvas.getContext('2d');
        context.fillStyle = '#FFFFFF'; context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(blob => blob ? save(blob, file.name)
          : console.error('the PNG is too large for this browser; download the SVG'), 'image/png');
      };
      image.onerror = () => console.error('the drawing could not be drawn as a PNG');
      image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(picture());
      return;
    }
    save(new Blob([file.text], {type: file.type}), file.name);
  });
  fit();
})();
"""


def _script_json(value: object) -> str:
    """JSON safe inside a script element: every ``<`` written as ``\\u003c``, so
    neither ``</script>`` nor ``<!--<script>`` can end or swallow the block."""
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def render_diagram_page(
    *, slug: str, title: str, kind: str, svg: str, texts: dict[str, str], json_suffix: str = ".json"
) -> str:
    """The page: ``svg`` the drawing, ``kind`` what it is ("Sequence
    diagram"), ``texts`` the other downloads by format (``mermaid``,
    ``drawio``, ``json``); SVG and PNG are made from the drawing itself. The
    document downloads as ``<slug><json_suffix>``, the name the command line
    gives it (``.sequence.json``)."""
    downloads: dict[str, dict[str, str]] = {}
    for key, (_, suffix, mime) in _DOWNLOADS.items():
        if key in ("svg", "png") or key in texts:
            name = f"{slug}{json_suffix if key == 'json' else suffix}"
            downloads[key] = {"name": name, "type": mime, "text": texts.get(key, "")}
    items = "".join(
        f'<li role="none"><button role="menuitem" data-kind="{key}">{escape(label)}'
        f'<span class="ext">{escape(json_suffix if key == "json" else suffix)}</span></button></li>'
        for key, (label, suffix, _) in _DOWNLOADS.items()
        if key in downloads
    )
    drawing = svg.split("?>", 1)[-1].strip() if svg.lstrip().startswith("<?xml") else svg.strip()
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(title)}</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n"
        f'<header><h1>{escape(title)}</h1><span class="kind">{escape(kind)}</span>'
        '<span class="spacer"></span>'
        '<div class="group" role="group" aria-label="Zoom">'
        '<button id="zoom-out" type="button" aria-label="Zoom out">&#8722;</button>'
        '<button id="level" class="level" type="button" title="Fit the drawing (0)" '
        'aria-label="Fit the drawing">100%</button>'
        '<button id="zoom-in" type="button" aria-label="Zoom in">+</button></div>'
        '<div class="menu-wrap"><button id="download" type="button" aria-haspopup="menu" '
        'aria-expanded="false" aria-controls="download-menu">Download</button>'
        f'<ul id="download-menu" role="menu" aria-label="Download" hidden>{items}</ul></div>'
        "</header>\n"
        f'<main aria-label="{escape(title, quote=True)}"><div id="sheet">{drawing}</div></main>\n'
        f'<script type="application/json" id="downloads">{_script_json(downloads)}</script>\n'
        f"<script>{_SCRIPT}</script>\n</body>\n</html>\n"
    )
