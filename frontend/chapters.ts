import { unpack, type Workspace } from "./workspace";

// Only the active group of cards lives in the iframe. Search uses the same
// complete index as the graph and can jump straight to an unloaded group.
export function setupChapters(frame: HTMLIFrameElement, model: Workspace) {
  const doc = frame.contentDocument!;
  const win = frame.contentWindow!;
  const chapter = doc.getElementById("chapter")!;
  const size = Number(chapter.dataset.size);
  const { nodes, search, all } = model;
  const ids = new Map(nodes.map((n, i) => [n.id, i]));
  const tree = doc.getElementById("tree")!;
  const input = doc.querySelector<HTMLInputElement>("#search")!;
  const outline = doc.querySelector<HTMLDetailsElement>(".outline")!;
  const matches = doc.getElementById("matches")!;
  doc.getElementById("searchbox")!.hidden = false;
  const small = win.matchMedia("(max-width: 750px)");
  outline.open = !small.matches;
  small.addEventListener("change", () => {
    outline.open = !small.matches;
  });
  let results = all;
  function list(start: number) {
    tree.replaceChildren();
    function more(text: string, at: number) {
      const button = doc.createElement("button");
      button.textContent = text;
      button.onclick = () => {
        list(at);
        tree.scrollIntoView();
      };
      tree.append(button);
    }
    if (start > 0) more("Previous results", start - size);
    for (const i of results.slice(start, start + size)) {
      const n = nodes[i];
      const link = doc.createElement("a");
      link.href = "#" + n.id;
      link.className = n.pointer ? "field" : "file";
      link.title = n.path;
      link.textContent = n.name || '""';
      if (win.location.hash === link.hash)
        link.setAttribute("aria-current", "location");
      tree.append(link);
    }
    if (start + size < results.length) more("Next results", start + size);
  }
  list(0);
  input.oninput = () => {
    const q = input.value.trim().toLowerCase();
    results = q ? all.filter((i) => search[i].includes(q)) : all;
    matches.textContent = q
      ? results.length + (results.length === 1 ? " match" : " matches")
      : "";
    outline.open = true;
    list(0);
  };
  doc.addEventListener("keydown", (event) => {
    if (
      event.key === "/" &&
      event.target !== input &&
      !event.metaKey &&
      !event.ctrlKey &&
      !event.altKey
    ) {
      event.preventDefault();
      input.focus();
    } else if (event.target === input && event.key === "Enter") {
      tree.querySelector("a")?.click();
    } else if (event.target === input && event.key === "Escape") {
      input.value = "";
      input.dispatchEvent(new Event("input"));
    }
  });
  for (const pre of doc.querySelectorAll<HTMLElement>("pre[data-source]")) {
    const details = pre.closest("details")!;
    details.ontoggle = async () => {
      if (!details.open || pre.textContent) return;
      pre.textContent = await unpack(pre.dataset.source!);
    };
  }
  let current = -1,
    revision = 0;
  async function reveal() {
    const request = ++revision;
    const target = win.location.hash.slice(1) || "overview";
    const index = ids.get(target);
    const next =
      index === undefined ? Math.max(0, current) : Math.floor(index / size);
    if (next !== current) {
      const html = await unpack("cards-" + next);
      if (request !== revision) return;
      // Only JVH's autoescaped card template is markup. Raw JSON uses textContent.
      chapter.innerHTML = html;
      current = next;
    }
    const element = doc.getElementById(target);
    if (!element) return;
    if (index !== undefined) {
      const at = results === all ? index : results.indexOf(index);
      if (at >= 0) list(Math.floor(at / size) * size);
    }
    for (let el: HTMLElement | null = element; el; el = el.parentElement)
      if (el.tagName === "DETAILS") (el as HTMLDetailsElement).open = true;
    element.scrollIntoView({ block: "start" });
    (element.querySelector<HTMLElement>(":scope > summary") || element).focus({
      preventScroll: true,
    });
  }
  win.addEventListener("hashchange", reveal);
  return reveal;
}
