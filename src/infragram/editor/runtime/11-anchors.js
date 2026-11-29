// @module 11-anchors: where wires touch cards and glyphs and arrowhead trimming
  const toSvgPoint = (clientX, clientY) => {
    const matrix = diagram.getScreenCTM();
    if (!matrix) return {x: state.canvas.width / 2, y: state.canvas.height / 2};
    const point = new DOMPoint(clientX, clientY).matrixTransform(matrix.inverse());
    return {x: point.x, y: point.y};
  };

  const inferredSides = (source, target, edge) => {
    const dx = (target.x + target.width / 2) - (source.x + source.width / 2);
    const dy = (target.y + target.height / 2) - (source.y + source.height / 2);
    // Facing sides closer than two stubs leave the arrowhead no straight
    // run; when the other pair of sides has that room, the wire uses them
    // (builders/render.py _inferred_sides).
    const room = 2 * METRICS.router.stub;
    const across = Math.max(target.x - (source.x + source.width), source.x - (target.x + target.width));
    const down = Math.max(target.y - (source.y + source.height), source.y - (target.y + target.height));
    let level = Math.abs(dx) >= Math.abs(dy);
    if (level && across < room && room <= down) level = false;
    else if (!level && down < room && room <= across) level = true;
    let sourcePort;
    let targetPort;
    if (level) {
      sourcePort = dx >= 0 ? 'right' : 'left';
      targetPort = dx >= 0 ? 'left' : 'right';
    } else {
      sourcePort = dy >= 0 ? 'bottom' : 'top';
      targetPort = dy >= 0 ? 'top' : 'bottom';
    }
    return {
      sourcePort: edge.sourcePort === 'auto' ? sourcePort : edge.sourcePort,
      targetPort: edge.targetPort === 'auto' ? targetPort : edge.targetPort,
    };
  };

  // Where a wire touches a node. A card is its box. An icon-only
  // node is a glyph with a caption beneath inside a wider invisible box, and
  // a wire that met that box would start in empty air beside the glyph; so
  // its left, right and top anchors sit on the glyph's own edges and its
  // bottom anchor sits beneath the caption. Same numbers as the node markup.
  const anchorBox = node => {
    if (node.displayMode !== 'icon') {
      return {x: node.x, y: node.y, width: node.width, height: node.height, bottom: node.y + node.height};
    }
    const square = glyphSquare(node);
    // Most artwork keeps air inside its square -- the globe primitive leaves
    // 9 px a side -- so the box is drawn in to where the ink starts, and a
    // wire touches the mark instead of the white around it. node.ink is
    // [left, right, top, bottom] as fractions, from the shipped table.
    const ink = Array.isArray(node.ink) ? node.ink.map(v => (Number(v) || 0) * square.size) : [0, 0, 0, 0];
    return {
      x: square.x + ink[0],
      y: square.y + ink[2],
      width: Math.max(4, square.size - ink[0] - ink[1]),
      height: Math.max(4, square.size - ink[2] - ink[3]),
      bottom: node.y + node.height,
    };
  };

  // The square a bare glyph's artwork is drawn in, as the node drawing
  // places it.
  const glyphSquare = node => {
    const captioned = node.height >= ICON_NODE.captionMinHeight;
    const size = Math.min(ICON_NODE.glyph, node.width - 8, (captioned ? node.height - 34 : node.height) - 8);
    return {x: node.x + (node.width - size) / 2, y: node.y + (captioned ? ICON_NODE.glyphTop : (node.height - size) / 2), size};
  };

  // Where the ink begins along each side, from the shipped table
  // (catalog/ink.py): 33 characters a side from its start to its end, the
  // depth in 64ths of the glyph square ('A' is 0, '/' is 63, '.' no ink),
  // sides joined by '|' as left, right, top, bottom. Lines between are
  // interpolated; a line with no ink borrows the shallower of its nearest
  // measured neighbours; nothing is seated past the square's middle.
  const INK_LEVELS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const INK_SIDES = ['left', 'right', 'top', 'bottom'];
  const inkDepth = (code, side, along) => {
    const parts = typeof code === 'string' ? code.split('|') : [];
    if (parts.length !== INK_SIDES.length || !INK_SIDES.includes(side)) return null;
    const line = parts[INK_SIDES.indexOf(side)];
    const count = line.length;
    if (count < 2) return null;
    const level = index => {
      // Ink that begins past the middle of the square is no seat either.
      if (index < 0 || index >= count || line[index] === '.') return null;
      const found = INK_LEVELS.indexOf(line[index]);
      return found < 0 || found / 64 > 0.5 ? null : found / 64;
    };
    const position = Math.min(1, Math.max(0, along)) * (count - 1);
    const low = Math.floor(position);
    const high = Math.min(low + 1, count - 1);
    const a = level(low);
    const b = level(high);
    let depth = null;
    // Lines more than a step apart are an edge of the mark, not a slope, so
    // the nearer line's depth is the drawn one.
    if (a !== null && b !== null) depth = Math.abs(a - b) > 3 / 64 ? (position - low < 0.5 ? a : b) : a + (b - a) * (position - low);
    else if (a !== null || b !== null) depth = a !== null ? a : b;
    else {
      for (let step = 1; step <= 3 && depth === null; step += 1) {
        const near = [level(low - step), level(high + step)].filter(value => value !== null);
        if (near.length) depth = Math.min(...near);
      }
      if (depth === null) return null;
    }
    return Math.min(depth, 0.5);
  };

  // `along`, or the nearest measured line to it whose ink begins short of the
  // square's middle: a link that falls on a gap in a mark has no drawing on its
  // own line to touch, so it moves along the side to the drawing nearest it.
  const inkedAlong = (code, side, along) => {
    const parts = typeof code === 'string' ? code.split('|') : [];
    if (parts.length !== INK_SIDES.length || !INK_SIDES.includes(side)) return along;
    const line = parts[INK_SIDES.indexOf(side)];
    const count = line.length;
    if (count < 2) return along;
    const depthAt = index => {
      const found = line[index] === '.' ? -1 : INK_LEVELS.indexOf(line[index]);
      return found >= 0 && found / 64 <= 0.5 ? found / 64 : null;
    };
    const inked = index => depthAt(index) !== null;
    const position = Math.min(1, Math.max(0, along)) * (count - 1);
    const low = Math.floor(position);
    const high = Math.min(low + 1, count - 1);
    if (inked(low) && inked(high)) {
      // Between two lines a step apart the point sits on the nearer line
      // itself, so its seat is that line's own edge (mirrors catalog/ink.py).
      if (Math.abs(depthAt(low) - depthAt(high)) > 3 / 64) return (position - low < 0.5 ? low : high) / (count - 1);
      return along;
    }
    let nearest = -1;
    for (let index = 0; index < count; index += 1) {
      if (inked(index) && (nearest < 0 || Math.abs(index - position) < Math.abs(nearest - position))) nearest = index;
    }
    return nearest < 0 ? along : nearest / (count - 1);
  };

  // Where the table puts a side's connection point by hand (a person's body,
  // not the neck the rule would pick), as a fraction along it, or null.
  // Mirrors catalog/ink.py ports.
  const setPort = (node, side) => {
    const along = node && node.inkPorts ? node.inkPorts[side] : undefined;
    return typeof along === 'number' && Number.isFinite(along) ? along : null;
  };

  // A point that falls on a gap in the mark slides along its side to the
  // nearest line the drawing reaches, so there is ink on its line to seat on.
  // A port the table sets by hand stays where it was set.
  const onInk = (node, side, point) => {
    if (!seatable(node) || side === 'bottom' || setPort(node, side) !== null) return point;
    const square = glyphSquare(node);
    const vertical = side === 'left' || side === 'right';
    const along = (vertical ? point.y - square.y : point.x - square.x) / square.size;
    const slid = inkedAlong(node.inkEdges, side, along);
    if (slid === along) return point;
    return vertical ? {x: point.x, y: square.y + slid * square.size} : {x: square.x + slid * square.size, y: point.y};
  };

  // The middle of the stretch of a side the device's drawing reaches -- from
  // the first to the last line whose first ink is the device -- as a
  // fraction along the side, or null. Mirrors catalog/ink.py usable_middle.
  const inkMiddle = (code, side) => {
    const parts = typeof code === 'string' ? code.split('|') : [];
    if (parts.length !== INK_SIDES.length || !INK_SIDES.includes(side)) return null;
    const line = parts[INK_SIDES.indexOf(side)];
    let first = -1;
    let last = -1;
    for (let index = 0; index < line.length; index += 1) {
      const found = line[index] === '.' ? -1 : INK_LEVELS.indexOf(line[index]);
      if (found >= 0 && found <= 64 * 0.5) {
        if (first < 0) first = index;
        last = index;
      }
    }
    // On a measured line (a half rounds to the later line), as catalog/ink.py does.
    return first < 0 || line.length < 2 ? null : Math.floor((first + last + 1) / 2) / (line.length - 1);
  };

  // The stretch of a side the device's drawing reaches -- from the first to
  // the last line whose first ink is the device -- as fractions along the
  // side, or null. Mirrors catalog/ink.py usable_span.
  const inkSpan = (code, side) => {
    const parts = typeof code === 'string' ? code.split('|') : [];
    if (parts.length !== INK_SIDES.length || !INK_SIDES.includes(side)) return null;
    const line = parts[INK_SIDES.indexOf(side)];
    let first = -1;
    let last = -1;
    for (let index = 0; index < line.length; index += 1) {
      const found = line[index] === '.' ? -1 : INK_LEVELS.indexOf(line[index]);
      if (found >= 0 && found <= 64 * 0.5) {
        if (first < 0) first = index;
        last = index;
      }
    }
    return first < 0 || line.length < 2 ? null : [first / (line.length - 1), last / (line.length - 1)];
  };

  // A side's one connection point sits at the middle of the stretch of that
  // side the device's drawing reaches, so a link meets the middle of a
  // router's body, not the middle of its body and wifi arcs together.
  const centred = (node, side, point) => {
    if (!seatable(node) || side === 'bottom') return point;
    const along = setPort(node, side) ?? inkMiddle(node.inkEdges, side);
    if (along === null) return point;
    const square = glyphSquare(node);
    return side === 'top' ? {x: square.x + along * square.size, y: point.y}
      : {x: point.x, y: square.y + along * square.size};
  };

  // A turned or mirrored glyph no longer matches its measured edges, so it
  // keeps its box anchors.
  const seatable = node => Boolean(node) && node.displayMode === 'icon' && typeof node.inkEdges === 'string'
    && node.inkEdges !== '' && !node.flipX && !node.flipY && !Number(node.angle);

  // Where a wire ending at `point` on a bare glyph's box touches the drawing:
  // pushed straight in along its own line to where the ink begins.
  // The box is the ink's outermost extent, so on a round or uneven
  // mark a point on it can sit in air; seated, it sits on the mark.
  // A card, the caption's underside and artwork with no edges keep the point.
  const seat = (node, side, point) => {
    if (!seatable(node) || side === 'bottom') return point;
    const square = glyphSquare(node);
    if (side === 'left' || side === 'right') {
      const depth = inkDepth(node.inkEdges, side, (point.y - square.y) / square.size);
      if (depth === null) return point;
      const x = side === 'left' ? Math.max(point.x, square.x + depth * square.size)
        : Math.min(point.x, square.x + square.size - depth * square.size);
      return {x, y: point.y};
    }
    const depth = inkDepth(node.inkEdges, 'top', (point.x - square.x) / square.size);
    return depth === null ? point : {x: point.x, y: Math.max(point.y, square.y + depth * square.size)};
  };

  // A route's corners with both ends seated on their glyphs. Routing runs
  // between points on the boxes, so the search is untouched; each end then
  // moves along the wire's own first or last segment.
  const seatEnds = (item, ends, corners) => {
    if (corners.length < 2) return corners;
    const seated = corners.slice();
    seated[0] = seat(item.source, ends.sourcePort, seated[0]);
    seated[seated.length - 1] = seat(item.target, ends.targetPort, seated[seated.length - 1]);
    return seated;
  };

  // What a node's own wire may not cross: a card's box; for an icon-only
  // node the glyph and the caption band beneath it, leaving the air beside
  // the glyph free for the wire to leave and arrive through.
  const ownBoxes = node => {
    if (node.displayMode !== 'icon') return [inflated(node, 0)];
    const box = anchorBox(node);
    const glyphBox = {left: box.x, top: box.y, right: box.x + box.width, bottom: box.y + box.height};
    const captionTop = box.y + box.height + 4;
    if (captionTop >= node.y + node.height - 1) return [glyphBox];
    return [glyphBox, {left: node.x, top: captionTop, right: node.x + node.width, bottom: node.y + node.height}];
  };

  const portPoint = (node, side, index = 0, count = 1) => {
    const ratio = (index + 1) / (count + 1);
    const box = anchorBox(node);
    if (side === 'bottom') return {x: box.x + box.width * ratio, y: box.bottom};
    const point = side === 'top' ? {x: box.x + box.width * ratio, y: box.y}
      : {x: side === 'left' ? box.x : box.x + box.width, y: box.y + box.height * ratio};
    return onInk(node, side, centred(node, side, point));
  };

  const edgeWaypoints = edge => (Array.isArray(edge?.waypoints) ? edge.waypoints : [])
    .filter(point => Number.isFinite(point?.x) && Number.isFinite(point?.y));

  // The points a wire is shaped by: where it leaves, every bend, where it
  // arrives. Bends are absolute canvas points, as the document stores them.
  const edgeControlPoints = item => [
    item.sourceSeat || item.sourcePoint,
    ...edgeWaypoints(item.edge),
    item.targetSeat || item.targetPoint,
  ];

  // Which stretch of the wire a point is nearest, so a new bend joins the
  // route in the right place instead of at the end of the list.
  const nearestEdgeStretch = (points, at) => {
    let best = 0;
    let bestGap = Infinity;
    points.slice(1).forEach((point, index) => {
      const from = points[index];
      const run = Math.hypot(point.x - from.x, point.y - from.y) || 1;
      const along = Math.max(0, Math.min(1,
        ((at.x - from.x) * (point.x - from.x) + (at.y - from.y) * (point.y - from.y)) / (run * run)));
      const gap = Math.hypot(from.x + (point.x - from.x) * along - at.x,
        from.y + (point.y - from.y) * along - at.y);
      if (gap < bestGap) {
        bestGap = gap;
        best = index;
      }
    });
    return best;
  };

  // A frame a wire was aimed at (`a >> Edge() >> group`), as one end of the
  // wire: a card-like stand-in the size of the frame's box, so the wire is
  // routed to its border and arrives straight in there. Only while the card
  // at the wire's other end stands outside the frame; inside it, the wire
  // keeps to the card it is seated on (render.py _ends, _frame_node).
  const frameEnd = (id, other) => {
    const boundary = id ? boundaryById(id) : null;
    if (!boundary || !boundaryIsVisible(boundary) || !other || holds(boundary, other)) return null;
    return {
      id: `frame:${boundary.id}`, frameId: boundary.id, displayMode: 'card',
      x: boundary.x, y: boundary.y, width: boundary.width, height: boundary.height,
    };
  };

  // The stretch of a side its points may spread along, [start, end] along
  // the side (render.py _side_span): a card's side less half a gap at either
  // corner; a bare glyph's, the lines its drawing reaches on that side, else
  // its ink box; beneath a glyph's caption, the ink box's width.
  const sideSpan = (node, side) => {
    const vertical = side === 'left' || side === 'right';
    if (node.displayMode !== 'icon') {
      const inset = ROUTE.portGap / 2;
      let low = vertical ? node.y + inset : node.x + inset;
      let high = vertical ? node.y + node.height - inset : node.x + node.width - inset;
      const boundary = node.frameId ? boundaryById(node.frameId) : null;
      // a frame's border is met clear of its title and corner badges
      if (boundary) {
        [boundaryLabelBox(boundary), boundaryBadgeBox(boundary)].filter(Boolean).forEach(box => {
          const left = box.x;
          const right = box.x + box.width;
          const bottom = box.y + box.height;
          if (right <= left) return;
          if (side === 'left' && left <= node.x) low = Math.max(low, bottom + inset);
          else if (side === 'right' && right >= node.x + node.width) low = Math.max(low, bottom + inset);
          else if (side === 'top') {
            if (left <= node.x) low = Math.max(low, right + inset);
            else high = Math.min(high, left - inset);
          }
        });
      }
      return [low, high];
    }
    const box = anchorBox(node);
    if (side !== 'bottom' && seatable(node)) {
      const span = inkSpan(node.inkEdges, side);
      if (span) {
        const square = glyphSquare(node);
        const origin = vertical ? square.y : square.x;
        return [origin + span[0] * square.size, origin + span[1] * square.size];
      }
    }
    return vertical ? [box.y, box.y + box.height] : [box.x, box.x + box.width];
  };

  // Where every wire leaves and arrives, for the sides each uses now
  // (render.py _port_plan). A side with one wire meets it at its one point.
  // Two or more wires on one side of one card, glyph or frame each take
  // their own point, ROUTE.portGap apart about that point and within the
  // side's usable stretch, closer when it is short: two wires that left one
  // point read as one wire that forks, two that arrived at one as one that
  // merges. They are ordered by where their other ends stand, so they do not
  // cross: on a left or right side the wire from higher up takes the higher
  // point, on a top or bottom side the one from further left the left point.
  // Facing points within ROUTE.straighten of one line are then put on one
  // line, moving an end that is alone on its side, within its side's stretch.
  const fanPorts = items => {
    const middles = items.map(item => [portPoint(item.source, item.sourcePort), portPoint(item.target, item.targetPort)]);
    // A frame's border is met where the other end's line crosses it, the
    // nearest point of the side to that end, within the side's stretch; a
    // card's or a glyph's at the side's one point.
    const base = items.map((item, index) => {
      const pair = middles[index].slice();
      [[0, item.source, item.sourcePort], [1, item.target, item.targetPort]].forEach(([which, node, side]) => {
        if (!node.frameId) return;
        const other = middles[index][1 - which];
        const at = pair[which];
        const [low, high] = sideSpan(node, side);
        pair[which] = side === 'left' || side === 'right'
          ? {x: at.x, y: Math.min(Math.max(other.y, low), high)}
          : {x: Math.min(Math.max(other.x, low), high), y: at.y};
      });
      return pair;
    });
    const points = base.map(pair => pair.slice());
    const groups = new Map();
    const join = (node, side, member) => {
      const key = `${node.id}\u0000${side}`;
      if (!groups.has(key)) groups.set(key, {node, side, members: []});
      groups.get(key).members.push(member);
    };
    items.forEach((item, index) => {
      join(item.source, item.sourcePort, [index, 0]);
      join(item.target, item.targetPort, [index, 1]);
    });
    groups.forEach(({node, side, members}) => {
      if (members.length < 2) return;
      const vertical = side === 'left' || side === 'right';
      const key = ([index, end]) => {
        const other = base[index][1 - end];
        return vertical ? other.y : other.x;
      };
      const ordered = members.slice().sort((a, b) => key(a) - key(b) || a[0] - b[0] || a[1] - b[1]);
      const at = base[members[0][0]][members[0][1]];
      // on a frame, about the middle of the points the wires would meet
      const centre = node.frameId
        ? members.reduce((sum, [index, end]) => sum + (vertical ? base[index][end].y : base[index][end].x), 0) / members.length
        : (vertical ? at.y : at.x);
      const [low, high] = sideSpan(node, side);
      const count = ordered.length;
      const step = Math.min(ROUTE.portGap, Math.max(0, high - low) / count);
      const first = centre - step * (count - 1) / 2;
      const last = first + step * (count - 1);
      let shift = 0;
      if (first < low) shift = low - first;
      else if (last > high) shift = high - last;
      ordered.forEach(([index, end], j) => {
        const along = first + step * j + shift;
        points[index][end] = onInk(node, side, vertical ? {x: at.x, y: along} : {x: along, y: at.y});
      });
    });
    items.forEach((item, index) => {
      let [start, end] = points[index];
      const aloneOut = groups.get(`${item.source.id}\u0000${item.sourcePort}`).members.length === 1;
      const aloneIn = groups.get(`${item.target.id}\u0000${item.targetPort}`).members.length === 1;
      const vertical = ['top', 'bottom'].includes(item.sourcePort) && ['top', 'bottom'].includes(item.targetPort);
      const horizontal = ['left', 'right'].includes(item.sourcePort) && ['left', 'right'].includes(item.targetPort);
      // an end moves only along its own side's usable stretch, so a wire
      // straightened off a jog still meets its card or its drawing
      const within = (node, side, value) => {
        const [low, high] = sideSpan(node, side);
        return value >= low && value <= high;
      };
      if (vertical && Math.abs(start.x - end.x) <= ROUTE.straighten) {
        if (aloneIn && within(item.target, item.targetPort, start.x)) end = {...end, x: start.x};
        else if (aloneOut && within(item.source, item.sourcePort, end.x)) start = {...start, x: end.x};
      } else if (horizontal && Math.abs(start.y - end.y) <= ROUTE.straighten) {
        if (aloneIn && within(item.target, item.targetPort, start.y)) end = {...end, y: start.y};
        else if (aloneOut && within(item.source, item.sourcePort, end.y)) start = {...start, y: end.y};
      }
      item.sourcePoint = start;
      item.targetPoint = end;
    });
    return items;
  };

  const edgeGeometry = () => {
    const resolved = state.edges.map(edge => {
      const card = nodeById(edge.source);
      const other = nodeById(edge.target);
      if (!card || !other || !nodeIsVisible(card) || !nodeIsVisible(other)) return null;
      // An end aimed at a frame meets the frame's border (frameEnd).
      const source = frameEnd(edge.sourceFrame, other) || card;
      const target = frameEnd(edge.targetFrame, card) || other;
      return {edge, source, target, ...inferredSides(source, target, edge)};
    }).filter(Boolean);
    // Wires that share a side of a node each take their own point on it,
    // and facing points a few pixels off one line are put on it (fanPorts);
    // the static renderer plans the same points (render.py _port_plan).
    return fanPorts(resolved);
  };

  // Straight wire an arrowhead needs under it, from the spec: the head and a
  // little more, so a bend never runs into the head. A corner next to a
  // headed end gives up its rounding before it gives up the shaft.
  const HEAD_SHAFT = Number(ARROWHEADS.shaft);

  // The wire stops a hair short of a head's tip (the spec's tip_clear), so
  // the stroke never pokes out of the point where the head is thinner than
  // the line; the marker's refX puts the tip back exactly on the anchor.
  const trimHeads = (points, heads) => {
    const clear = Number(ARROWHEADS.tip_clear) || 0;
    const pulled = points.slice();
    const pullBack = (from, toward) => {
      const length = Math.hypot(toward.x - from.x, toward.y - from.y);
      if (length <= clear + 1) return from;
      return {x: from.x + ((toward.x - from.x) / length) * clear, y: from.y + ((toward.y - from.y) / length) * clear};
    };
    if (pulled.length >= 2 && heads.end) pulled[pulled.length - 1] = pullBack(pulled[pulled.length - 1], pulled[pulled.length - 2]);
    if (pulled.length >= 2 && heads.start) pulled[0] = pullBack(pulled[0], pulled[1]);
    return pulled;
  };

  const roundedPath = (points, heads = {start: false, end: true}, maxRadius = cornerRadius()) => {
    const clean = trimHeads(points.filter((point, index) => index === 0
      || point.x !== points[index - 1].x || point.y !== points[index - 1].y), heads);
    if (clean.length < 2) return '';
    let path = `M${clean[0].x},${clean[0].y}`;
    for (let index = 1; index < clean.length - 1; index += 1) {
      const previous = clean[index - 1];
      const current = clean[index];
      const next = clean[index + 1];
      const beforeLength = Math.hypot(current.x - previous.x, current.y - previous.y);
      const afterLength = Math.hypot(next.x - current.x, next.y - current.y);
      let radius = Math.min(maxRadius, beforeLength / 2, afterLength / 2);
      if (heads.end && index === clean.length - 2) radius = Math.min(radius, Math.max(0, afterLength - HEAD_SHAFT));
      if (heads.start && index === 1) radius = Math.min(radius, Math.max(0, beforeLength - HEAD_SHAFT));
      if (radius <= 0) {
        path += ` L${current.x},${current.y}`;
        continue;
      }
      const before = {
        x: current.x - ((current.x - previous.x) / beforeLength) * radius,
        y: current.y - ((current.y - previous.y) / beforeLength) * radius,
      };
      const after = {
        x: current.x + ((next.x - current.x) / afterLength) * radius,
        y: current.y + ((next.y - current.y) / afterLength) * radius,
      };
      path += ` L${before.x},${before.y} Q${current.x},${current.y} ${after.x},${after.y}`;
    }
    const last = clean[clean.length - 1];
    return `${path} L${last.x},${last.y}`;
  };

