import { W, H, type Box, type Card, type LayoutRequest } from "./types";
import { surface, type Rectangle } from "./surface";

export function board(onPick: (id: number) => void) {
  const host = document.querySelector<HTMLElement>("#board")!,
    layer = document.querySelector<HTMLElement>("#cards")!;
  const canvas = document.querySelector<HTMLCanvasElement>("#gpu")!,
    arrows = document.querySelector<HTMLCanvasElement>("#arrows")!;
  const ctx = arrows.getContext("2d")!,
    drawCards = surface(canvas, ctx);
  const map = document.querySelector<HTMLCanvasElement>("#map")!,
    mini = map.getContext("2d")!;
  const zoomButton = document.querySelector<HTMLButtonElement>("#zoom")!;
  const workerURL = URL.createObjectURL(
    new Blob([document.getElementById("worker")!.textContent!], {
      type: "text/javascript",
    }),
  );
  let worker: Worker | null = null;
  let cards: Card[] = [],
    boxes: Box[] = [],
    revision = 0,
    root = 0,
    active = 0,
    opened = new Set<number>(),
    matches = new Set<number>();
  let x = 0,
    y = 0,
    z = 1,
    width = 1,
    height = 1,
    bw = 1,
    bh = 1,
    scale = 1,
    mx = 0,
    my = 0,
    frame = 0;
  let hovered = -1;
  const elements = new Map<number, HTMLDivElement>();
  const paint = () => {
    if (!frame) frame = requestAnimationFrame(draw);
  };
  const color = (name: string) =>
    getComputedStyle(host)
      .getPropertyValue("--" + name)
      .trim();
  function tone(card: Card) {
    const kind = card.tone || "";
    const name = /false/.test(kind)
      ? "false"
      : /true/.test(kind)
        ? "boolean"
        : /object/.test(kind)
          ? "object"
          : /array/.test(kind)
            ? "array"
            : /integer|number/.test(kind)
              ? "number"
              : /string/.test(kind)
                ? "string-node"
                : /boolean/.test(kind)
                  ? "boolean"
                  : "neutral";
    return color(name);
  }
  let fitted = false;
  function fit() {
    fitted = true;
    z = Math.max(0.005, Math.min(1.1, (width - 54) / bw, (height - 150) / bh));
    x = (width - bw * z) / 2;
    y = (height - bh * z) / 2 - 12;
    paint();
  }
  function center(id: number) {
    const b = boxes.find((v) => v.id === id);
    if (!b) return;
    fitted = false;
    z = Math.max(0.85, z);
    x = width / 2 - (b.x + W / 2) * z;
    y = height / 2 - (b.y + H / 2) * z;
    paint();
  }
  function zoom(value: number, cx = width / 2, cy = height / 2) {
    fitted = false;
    const next = Math.min(2, Math.max(0.005, value));
    x = cx + ((x - cx) * next) / z;
    y = cy + ((y - cy) * next) / z;
    z = next;
    paint();
  }
  function toggle(id: number) {
    if (!cards[id].children.length) return;
    if (opened.has(id)) opened.delete(id);
    else opened.add(id);
    layout(id);
  }
  function layout(focus: number, init = false) {
    if (init) {
      worker?.terminate();
      worker = new Worker(workerURL);
      worker.onmessage = ({ data }) => {
        if (data.revision !== revision) return;
        width = host.clientWidth || width;
        height = host.clientHeight || height;
        boxes = data.boxes;
        bw = bh = 1;
        for (const b of boxes) {
          bw = Math.max(bw, b.x + W);
          bh = Math.max(bh, b.y + H);
        }
        if (data.focus === -1) fit();
        else center(data.focus);
        host.dataset.ready = "true";
      };
    }
    const request: LayoutRequest = {
      root,
      open: [...opened],
      focus,
      revision: ++revision,
    };
    if (init) request.tree = cards.map((c) => c.children);
    worker!.postMessage(request);
  }
  function cardElement(id: number) {
    const card = cards[id],
      el = document.createElement("div");
    el.className = "card";
    el.dataset.edge = card.edge;
    el.dataset.tone = card.tone || "group";
    el.onpointerenter = () => {
      hovered = id;
      paint();
    };
    el.onpointerleave = () => {
      hovered = -1;
      paint();
    };
    el.style.width = W + "px";
    el.style.height = H + "px";
    const button = document.createElement("button");
    button.className = "primary";
    button.title = card.label + " · " + card.subtitle;
    const title = document.createElement("b"),
      detail = document.createElement("small");
    title.textContent = card.label;
    detail.textContent = card.subtitle;
    button.append(title, detail);
    for (const [key, value] of (card.rows || []).slice(0, 4)) {
      const row = document.createElement("span");
      row.className = "keyword-row";
      const label = document.createElement("span");
      label.className = "keyword-name";
      label.textContent = key + ": ";
      const content = document.createElement("span");
      content.textContent = value;
      row.title = key + ": " + value;
      row.append(label, content);
      button.append(row);
    }
    if ((card.rows?.length || 0) > 4) {
      const rest = document.createElement("span");
      rest.className = "more-rows";
      rest.textContent =
        "+" + (card.rows!.length - 4) + " details · click to inspect";
      button.append(rest);
    }
    button.onclick = () => (card.group ? toggle(id) : onPick(id));
    el.append(button);
    if (card.children.length) {
      const more = document.createElement("button");
      more.className = "toggle";
      more.onclick = () => toggle(id);
      el.append(more);
    }
    layer.append(el);
    elements.set(id, el);
    return el;
  }
  function draw() {
    frame = 0;
    const colors: Record<string, string> = {
      structure: color("line"),
      reference: color("accent"),
      dynamic: color("teal"),
      cycle: color("cycle"),
    };
    const panel = color("panel"),
      wash = color("wash"),
      accent = colors.reference;
    ctx.clearRect(0, 0, width, height);
    mini.clearRect(0, 0, 320, 196);
    scale = Math.min(300 / bw, 174 / bh);
    mx = (320 - bw * scale) / 2;
    my = (196 - bh * scale) / 2;
    const visible = new Set<number>(),
      rects: Rectangle[] = [];
    for (const b of boxes) {
      const card = cards[b.id],
        sx = x + b.x * z,
        sy = y + b.y * z;
      const selected = active === b.id,
        matched = matches.has(card.node) && !card.group;
      mini.fillStyle = selected || matched ? accent : colors[card.edge];
      mini.fillRect(
        mx + b.x * scale,
        my + b.y * scale,
        Math.max(2, W * scale),
        Math.max(2, H * scale),
      );
      if (b.parent >= 0) {
        const p = boxes[b.parent],
          ax = x + (p.x + W) * z,
          ay = y + (p.y + H / 2) * z,
          by = sy + (H * z) / 2;
        if (
          ax < width &&
          sx > 0 &&
          Math.max(ay, by) > 0 &&
          Math.min(ay, by) < height
        ) {
          const hot = hovered === b.id || hovered === p.id || selected;
          ctx.strokeStyle = ctx.fillStyle =
            hot && card.edge === "structure" ? accent : colors[card.edge];
          ctx.lineWidth = hot || card.edge !== "structure" ? 2 : 1.3;
          ctx.setLineDash(card.edge === "cycle" ? [5, 4] : []);
          const mid = (ax + sx) / 2;
          ctx.beginPath();
          ctx.moveTo(ax, ay);
          ctx.lineTo(mid, ay);
          ctx.lineTo(mid, by);
          ctx.lineTo(sx, by);
          ctx.stroke();
          const tip = Math.min(8, 10 * z);
          ctx.beginPath();
          ctx.moveTo(sx, by);
          ctx.lineTo(sx - tip, by - tip / 2);
          ctx.lineTo(sx - tip, by + tip / 2);
          ctx.fill();
        }
      }
      if (sx + W * z < 0 || sx > width || sy + H * z < 0 || sy > height)
        continue;
      rects.push({
        x: sx,
        y: sy,
        stroke: selected || matched ? accent : tone(card),
        fill: selected || matched ? wash : panel,
        stripe: selected ? accent : tone(card),
      });
      if (z < 0.3) continue;
      visible.add(b.id);
      const el = elements.get(b.id) || cardElement(b.id);
      el.style.transform =
        "translate(" + sx + "px," + sy + "px) scale(" + z + ")";
      const toggle = el.querySelector("button.toggle");
      if (toggle) {
        const open = opened.has(b.id);
        if (toggle.getAttribute("aria-expanded") === String(open)) continue;
        toggle.textContent = open ? "−" : "+";
        toggle.setAttribute("aria-expanded", String(open));
        toggle.setAttribute(
          "aria-label",
          (open ? "Collapse " : "Expand ") + card.label,
        );
      }
    }
    for (const [id, el] of elements)
      if (!visible.has(id)) {
        el.remove();
        elements.delete(id);
      }
    drawCards(rects, z);
    mini.strokeStyle = accent;
    mini.lineWidth = 3;
    const left = Math.max(2, mx - (x * scale) / z),
      top = Math.max(2, my - (y * scale) / z);
    mini.strokeRect(
      left,
      top,
      Math.min(318, mx + ((width - x) * scale) / z) - left,
      Math.min(194, my + ((height - y) * scale) / z) - top,
    );
    zoomButton.textContent = Math.round(z * 100) + "%";
  }
  const resize = new ResizeObserver(() => {
    if (!host.clientWidth || !host.clientHeight) return;
    if (width > 1) {
      x += (host.clientWidth - width) / 2;
      y += (host.clientHeight - height) / 2;
    }
    width = host.clientWidth;
    height = host.clientHeight;
    const dpr = Math.min(2, devicePixelRatio);
    for (const c of [canvas, arrows]) {
      c.width = width * dpr;
      c.height = height * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (fitted) fit();
    paint();
  });
  resize.observe(host);
  host.onwheel = (e) => {
    e.preventDefault();
    const r = host.getBoundingClientRect();
    zoom(
      z * Math.exp(-e.deltaY * 0.0015),
      e.clientX - r.left,
      e.clientY - r.top,
    );
  };
  let drag: number[] | undefined;
  host.onpointerdown = (e) => {
    if ((e.target as Element).closest("button,#map,#tools")) return;
    host.setPointerCapture(e.pointerId);
    drag = [e.clientX - x, e.clientY - y];
  };
  host.onpointermove = (e) => {
    if (drag) {
      fitted = false;
      x = e.clientX - drag[0];
      y = e.clientY - drag[1];
      paint();
    }
  };
  host.onlostpointercapture = () => {
    drag = undefined;
  };
  host.onclick = (e) => {
    if (z >= 0.3 || e.target !== host) return;
    const b = boxes.find(
      (b) =>
        Math.abs((e.offsetX - x) / z - b.x - W / 2) < W / 2 &&
        Math.abs((e.offsetY - y) / z - b.y - H / 2) < H / 2,
    );
    if (b) center(b.id);
  };
  host.onkeydown = (e) => {
    if (e.key === "+" || e.key === "=") zoom(z * 1.2);
    if (e.key === "-") zoom(z / 1.2);
    if (e.key.startsWith("Arrow")) {
      e.preventDefault();
      fitted = false;
      x += e.key === "ArrowLeft" ? 60 : e.key === "ArrowRight" ? -60 : 0;
      y += e.key === "ArrowUp" ? 60 : e.key === "ArrowDown" ? -60 : 0;
      paint();
    }
  };
  map.onclick = (e) => {
    fitted = false;
    x = width / 2 - (((e.offsetX * 320) / map.clientWidth - mx) * z) / scale;
    y = height / 2 - (((e.offsetY * 196) / map.clientHeight - my) * z) / scale;
    paint();
  };
  document.getElementById("fit")!.onclick = fit;
  document.getElementById("plus")!.onclick = () => zoom(z * 1.25);
  document.getElementById("minus")!.onclick = () => zoom(z / 1.25);
  zoomButton.onclick = () => zoom(1);
  // Composite both backing canvases and the visible DOM labels at native
  // resolution. Avoid allocating a bitmap the size of the entire schema.
  function exportPNG() {
    cancelAnimationFrame(frame);
    draw();
    const out = document.createElement("canvas");
    out.width = canvas.width;
    out.height = canvas.height;
    const c = out.getContext("2d")!;
    c.fillStyle = color("bg");
    c.fillRect(0, 0, out.width, out.height);
    c.drawImage(arrows, 0, 0);
    c.drawImage(canvas, 0, 0);
    const bounds = host.getBoundingClientRect();
    c.scale(out.width / width, out.height / height);
    for (const el of elements.values()) {
      for (const node of el.querySelectorAll<HTMLElement>(
        "b,small,.toggle,.keyword-row,.more-rows",
      )) {
        const r = node.getBoundingClientRect(),
          style = getComputedStyle(node);
        c.font =
          style.fontWeight +
          " " +
          parseFloat(style.fontSize) * z +
          "px " +
          style.fontFamily;
        c.fillStyle = style.color;
        c.textBaseline = "middle";
        let text = node.textContent!;
        if (
          node.scrollWidth > node.clientWidth &&
          c.measureText(text).width > r.width
        ) {
          let lo = 0,
            hi = text.length;
          while (hi - lo > 1) {
            const mid = (lo + hi) >> 1;
            if (c.measureText(text.slice(0, mid) + "…").width <= r.width)
              lo = mid;
            else hi = mid;
          }
          text = text.slice(0, lo) + "…";
        }
        c.fillText(
          text,
          r.left -
            bounds.left +
            (node.classList.contains("toggle")
              ? (r.width - c.measureText(text).width) / 2
              : 0),
          r.top - bounds.top + r.height / 2,
        );
      }
    }
    out.toBlob((blob) => {
      if (!blob) return;
      const a = document.createElement("a");
      a.download = "jvh-graph.png";
      a.href = URL.createObjectURL(blob);
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    });
  }
  return {
    exportPNG,
    destroy() {
      cancelAnimationFrame(frame);
      resize.disconnect();
      worker?.terminate();
      URL.revokeObjectURL(workerURL);
    },
    paint,
    fit,
    select(id: number) {
      active = id;
      paint();
    },
    show(list: Card[], start: number, open: Set<number>, focus = -1) {
      hovered = -1;
      elements.clear();
      layer.replaceChildren();
      boxes = [];
      cards = list;
      root = start;
      opened = open;
      active = focus < 0 ? root : focus;
      host.dataset.ready = "false";
      layout(focus, true);
    },
    highlight(set: Set<number>) {
      matches = set;
      paint();
    },
    reveal(id: number) {
      active = id;
      for (let p = cards[id].parent; p >= 0; p = cards[p].parent) opened.add(p);
      if (cards[id].children.length) opened.add(id);
      layout(id);
    },
  };
}
