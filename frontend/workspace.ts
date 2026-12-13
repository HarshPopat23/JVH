import { tree } from "./tree";
import type { Data } from "./types";

export async function unpack(id: string) {
  const binary = atob(document.getElementById(id)!.textContent!);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const stream = new Blob([bytes])
    .stream()
    .pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).text();
}

export function indexSchema(data: Data) {
  const { nodes } = data;
  const graph = tree(data);
  const all = nodes.map((_, i) => i);
  const dynamic = (id: number) =>
    nodes[id].refs.find((r) =>
      ["$dynamicRef", "$recursiveRef"].includes(r.key),
    );
  const siteIds = all.filter((i) => dynamic(i)?.choices.length);
  const resources = all.filter((i) => !nodes[i].relative);
  const address = (i: number) => nodes[i].uri + "#" + nodes[i].relative;
  const label = (i: number) =>
    nodes[i].uri.split("/").pop() + "#" + nodes[i].relative;
  const search = nodes.map((n) =>
    [
      n.name,
      n.title,
      n.path,
      n.pointer,
      n.kind,
      n.description,
      n.uri,
      ...n.notes.map((v) => v[0]),
      ...n.refs.flatMap((r) => [r.key, r.literal]),
      ...n.groups.map((g) => g[0]),
    ]
      .join(" ")
      .toLowerCase(),
  );
  function parent(id: number) {
    let p = graph[id].parent;
    while (p >= 0 && graph[p].group) p = graph[p].parent;
    return p;
  }
  return {
    ...data,
    graph,
    all,
    siteIds,
    dynamic,
    resources,
    address,
    label,
    search,
    parent,
  };
}
export type Workspace = ReturnType<typeof indexSchema>;
export type Scope = { site: number; choice: number };
export type Mode = "graph" | "scope" | "docs" | "trace";
