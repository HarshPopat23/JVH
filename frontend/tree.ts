import type { Data, Card, Ref } from "./types";

// Strong components distinguish a recursive edge from an ordinary shared target.
// Only applied children and reference destinations participate in cycles.
function components(data: Data) {
  const edges = data.nodes.map((n) => [
    ...n.groups
      .filter(
        ([key]) =>
          !["$defs", "definitions", "$referenced", "contentSchema"].includes(
            key,
          ),
      )
      .flatMap((g) => g[2]),
    ...n.refs.flatMap((r) =>
      r.initial === null ? [] : [r.initial, ...r.choices.map((c) => c[1])],
    ),
  ]);
  const reverse: number[][] = edges.map(() => []);
  edges.forEach((list, i) => list.forEach((k) => reverse[k].push(i)));
  const seen = new Set<number>(),
    order: number[] = [],
    ids: number[] = [];
  for (let i = 0; i < edges.length; i++) {
    if (seen.has(i)) continue;
    const stack = [i];
    while (stack.length) {
      const v = stack.pop()!;
      if (v < 0) {
        order.push(~v);
        continue;
      }
      if (seen.has(v)) continue;
      seen.add(v);
      stack.push(~v);
      for (const to of edges[v]) if (!seen.has(to)) stack.push(to);
    }
  }
  for (const start of order.reverse()) {
    if (ids[start] !== undefined) continue;
    const stack = [start];
    ids[start] = start;
    while (stack.length) {
      for (const v of reverse[stack.pop()!])
        if (ids[v] === undefined) {
          ids[v] = start;
          stack.push(v);
        }
    }
  }
  return ids;
}

export function tree(data: Data) {
  const comp = components(data);
  const cards: Card[] = data.nodes.map((n, i) => ({
    node: i,
    label: n.name || '""',
    subtitle: n.kind + (n.required === true ? " · required" : ""),
    children: [],
    parent: -1,
    edge: "structure",
    tone: n.kind,
    rows: [
      ...(n.description
        ? [["description", n.description] as [string, string]]
        : []),
      ...n.refs.map((r): [string, string] => [r.key, r.literal]),
      ...n.notes.map((v): [string, string] => [v[0], v[2]]),
      ...n.groups.map((g): [string, string] => [
        g[0],
        g[2].map((id) => data.nodes[id].name).join(", "),
      ]),
    ],
  }));
  const append = (parent: number, card: Card) => {
    const id = cards.push(card) - 1;
    cards[parent].children.push(id);
    return id;
  };
  function attach(parent: number, kids: number[], label: string) {
    if (kids.length > 24) {
      const size = Math.max(16, Math.ceil(kids.length / 16));
      for (let i = 0; i < kids.length; i += size) {
        const part = kids.slice(i, i + size);
        const id = append(parent, {
          parent,
          node: cards[parent].node,
          children: [],
          edge: "structure",
          label: label + " " + (i + 1) + "–" + (i + part.length),
          subtitle: cards[part[0]].label + " …",
          group: true,
        });
        attach(id, part, label);
      }
    } else
      for (const id of kids) {
        cards[parent].children.push(id);
        cards[id].parent = parent;
      }
  }
  data.nodes.forEach((n, i) => {
    for (const [key, , kids] of n.groups) {
      const cluster = kids.length > 8 || ["$defs", "definitions"].includes(key);
      const parent = cluster
        ? append(i, {
            parent: i,
            node: i,
            label: key,
            subtitle: kids.length + " schemas",
            edge: "structure",
            children: [],
            group: true,
          })
        : i;
      attach(parent, kids, key);
    }
    for (const r of n.refs) {
      if (r.initial === null) continue;
      const cyclic = comp[i] === comp[r.initial];
      const edge = cyclic
        ? "cycle"
        : r.key === "$ref"
          ? "reference"
          : "dynamic";
      append(i, {
        node: r.initial,
        parent: i,
        link: true,
        children: [],
        edge,
        label: data.nodes[r.initial].name,
        subtitle:
          (cyclic ? "↻ Cycle · " : "↗ ") +
          r.key +
          (r.dynamic ? " initial" : ""),
      });
    }
  });
  return cards;
}

export function routeCards(data: Data, site: number, ref: Ref, choice: number) {
  const cards: Card[] = [];
  const add = (node: number, subtitle: string, edge: string) => {
    const id = cards.length;
    if (id) cards[id - 1].children.push(id);
    cards.push({
      node,
      label: data.nodes[node].name,
      subtitle,
      edge,
      parent: id - 1,
      children: [],
    });
  };
  const [number, target] = ref.choices[choice];
  const hops = [];
  for (let r = number; r; r = data.routes[r - 1][0])
    hops.push(data.routes[r - 1]);
  for (const [prev, from, key, to] of hops.reverse()) {
    if (from !== null && cards[cards.length - 1]?.node !== from)
      add(from, "Reference site", "structure");
    add(
      to,
      prev ? key : "Entry",
      ["$dynamicRef", "$recursiveRef"].includes(key)
        ? "dynamic"
        : key === "$ref"
          ? "reference"
          : "structure",
    );
  }
  if (cards[cards.length - 1].node !== site)
    add(site, "Dynamic site", "structure");
  add(
    target,
    "Selected target",
    cards.some((c) => c.node === target) ? "cycle" : "dynamic",
  );
  return cards;
}
