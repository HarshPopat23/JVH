import { W, H, type Box, type LayoutRequest } from "./types";

// Cache subtree heights across expansions. Only changed branches and their
// ancestors need remeasurement. A reference is a leaf, even on a cycle.
let tree: number[][] = [],
  parents: number[] = [];
let heights = new Map<number, number>(),
  open = new Set<number>();
self.onmessage = ({ data }: MessageEvent<LayoutRequest>) => {
  if (data.tree) {
    tree = data.tree;
    parents = [];
    heights.clear();
    open.clear();
    tree.forEach((kids, i) => kids.forEach((k) => (parents[k] = i)));
  }
  const next = new Set(data.open);
  const dirty = new Set<number>();
  for (const id of new Set([...open, ...next])) {
    if (open.has(id) === next.has(id)) continue;
    for (let i = id; i !== undefined && !dirty.has(i); i = parents[i]) {
      dirty.add(i);
      heights.delete(i);
    }
  }
  open = next;
  // Measure in postorder without recursing through long reference paths.
  const measure = [data.root],
    order: number[] = [];
  while (measure.length) {
    const id = measure.pop()!;
    if (heights.has(id)) continue;
    order.push(id);
    if (open.has(id)) for (const child of tree[id]) measure.push(child);
  }
  for (const id of order.reverse()) {
    const h = open.has(id)
      ? tree[id].reduce((sum, c) => sum + heights.get(c)!, 0)
      : 0;
    heights.set(id, h || H + 21);
  }
  const height = (i: number) => heights.get(i)!;
  const boxes: Box[] = [];
  // Iterative placement also handles long linear scope paths.
  const pending = [{ id: data.root, x: 0, y: 0, parent: -1 }];
  while (pending.length) {
    const b = pending.pop()!;
    const index = boxes.length;
    boxes.push({ ...b, y: b.y + (height(b.id) - H) / 2 });
    if (!open.has(b.id)) continue;
    let bottom = b.y + height(b.id);
    for (let j = tree[b.id].length - 1; j >= 0; j--) {
      const id = tree[b.id][j];
      bottom -= height(id);
      pending.push({ id, x: b.x + W + 62, y: bottom, parent: index });
    }
  }
  self.postMessage({ boxes, focus: data.focus, revision: data.revision });
};
