// @module 03-metrics: geometry shared with the Python renderer: icons, arrowheads, frames, the mark
  // Icon display geometry. Mirrors NodeStyle.icon_* in builders/scene.py so a
  // card the renderer sized and one the editor switched agree.
  // A bare glyph next to a 208 px card: 64 px of artwork, a name and a
  // subtitle, in a node that reads at the same weight as the card beside it.
  // The house arrowheads, from the one spec the page carries
  // (assets/catalog/arrowheads.json, written into the page by the editor
  // shell): a head is a fixed size whatever the stroke, its tip sits on the
  // node's edge, and `shaft` is the straight wire kept under it. The static
  // renderer and the checker read the same file, so no number lives here.
  // The numbers the static renderer and this one must agree on. They live in
  // assets/catalog/render-metrics.json and the shell writes them into the
  // page; before that they were typed out in both places and had drifted.
  const METRICS = (() => {
    const tag = document.getElementById('infragram-render-metrics');
    if (!tag) throw new Error('infragram editor: the render metrics are missing from the page');
    return JSON.parse(tag.textContent);
  })();

  // The badge tab: the same numbers builders/frame_style.py reads.
  // A frame's title: its size and weight, and where a frame with no tab (a
  // plain grouping, builders/frame_style.py BARE_KINDS) starts it.
  const FRAME = Object.freeze(METRICS.frame
    ? {tab: METRICS.frame.tab, iconInset: METRICS.frame.icon_inset, labelGap: METRICS.frame.label_gap, baselineDivisor: METRICS.frame.baseline_divisor,
      labelSize: METRICS.frame.label_size, labelWeight: METRICS.frame.label_weight, bareLabelX: METRICS.frame.bare_label_x}
    : {tab: 20, iconInset: 2, labelGap: 5, baselineDivisor: 2.8, labelSize: 13, labelWeight: 600, bareLabelX: 8});
  // Frame lines (the Diagram panel): what every frame's own width is drawn
  // at a multiple of, the numbers builders/scene.py FRAME_LINES reads.
  const FRAME_LINES = Object.freeze({thin: 1, ...(METRICS.frame?.line_scales || {})});
  // The provider mark's band below the drawing, the same numbers the Python
  // layout reserves.
  const MARK = Object.freeze(METRICS.mark
    ? {gap: METRICS.mark.gap, height: METRICS.mark.height}
    : {gap: 16, height: 40});
  // The title and description an export carries above the drawing: the
  // numbers builders/title_block.py reads (render-metrics.json title_block).
  const TITLE_BLOCK = Object.freeze({...METRICS.title_block});
  // A wire's step: its circle in the caption's chip, and the step list.
  const STEP = Object.freeze({
    lead: METRICS.step.lead, radius: METRICS.step.radius, inset: METRICS.step.inset,
    numberSize: METRICS.step.number_size, chip: METRICS.step.chip, listGap: METRICS.step.list_gap,
  });
  const ICON_NODE = Object.freeze({width: METRICS.icon_node.width, height: METRICS.icon_node.height, glyph: METRICS.icon_node.glyph, glyphTop: Number.isFinite(METRICS.icon_node.glyph_top) ? METRICS.icon_node.glyph_top : 4, captionMinHeight: METRICS.icon_node.caption_min_height, maxWidth: METRICS.icon_node.max_width,
    captionGap: METRICS.icon_node.caption_gap, detailSize: METRICS.icon_node.detail_size, detailGap: METRICS.icon_node.detail_gap, detailAdvance: METRICS.icon_node.detail_advance, detailMinHeight: METRICS.icon_node.detail_min_height});
  // How a component that is not serving draws its artwork: the opacity of a
  // standby or an off one (render-metrics.json state); live draws as ever.
  const STATE = Object.freeze({...(METRICS.state || {})});
  const stateOpacity = name => ((name === 'standby' || name === 'off') && Number.isFinite(STATE[name]) ? STATE[name] : 1);
  const statePaint = node => {
    const opacity = stateOpacity(node.attributes?.state);
    return opacity < 1 ? ` data-state="${node.attributes.state}" opacity="${opacity}"` : '';
  };
  // A faint bare glyph stands on a copy of its artwork flooded with the
  // colour of the ground under it, so the grid, a wire or a frame's tint no
  // longer shows through (builders/render.py _state_grounds). One filter per
  // ground colour, kept in the diagram's own defs so an export carries it.
  const STATE_BACKING = 'infragram-state-backing';
  const stateBackingId = ground => `${STATE_BACKING}-${String(ground).replace(/[^0-9a-zA-Z]/g, '').toLowerCase()}`;
  const stateBacking = ground => {
    const id = stateBackingId(ground);
    const defs = diagram.querySelector(':scope > defs');
    if (defs && !defs.querySelector(`#${id}`)) {
      defs.insertAdjacentHTML('beforeend', `<filter id="${id}" color-interpolation-filters="sRGB">`
        + `<feFlood flood-color="${escapeText(ground)}"/><feComposite in2="SourceAlpha" operator="in"/></filter>`);
    }
    return id;
  };
  // a card's height in both renderers (render-metrics.json card.height)
  const CARD_HEIGHT = Number.isFinite(METRICS.card?.height) ? METRICS.card.height : 48;
  // Where a card draws its icon and its two lines: the numbers
  // builders/render.py reads (render-metrics.json card).
  const CARD = Object.freeze({...METRICS.card});
  // An icon node is as wide as its caption needs, within reason, so a name
  // like "Amazon CloudTrail" is read whole rather than as "Amazon CloudTra…".
  // Mirrors Node.resolve() for icon display in builders/scene.py.
  const iconNodeWidth = node => {
    const caption = Math.max(String(node.name || '').length * 12 * 0.58,
      String(node.detail || '').length * ICON_NODE.detailAdvance) + 16;
    return Math.min(ICON_NODE.maxWidth, Math.max(ICON_NODE.width, Math.ceil(caption / 4) * 4));
  };
