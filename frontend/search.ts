(() => {
  const input = document.getElementById("search") as HTMLInputElement;
  const outline = document.querySelector<HTMLDetailsElement>(".outline")!;
  const entries = Array.from(
    document.querySelectorAll<HTMLAnchorElement>("#tree a"),
  );
  const links = new Map(
    Array.from(document.querySelectorAll<HTMLAnchorElement>("nav a"), (a) => [
      a.hash,
      a,
    ]),
  );
  let active: HTMLAnchorElement | undefined;
  const matches = document.getElementById("matches")!;
  document.getElementById("searchbox")!.hidden = false;
  const small = matchMedia("(max-width: 750px)");
  outline.open = !small.matches;
  small.addEventListener("change", () => {
    outline.open = !small.matches;
  });

  function reveal() {
    const hash = location.hash || "#overview";
    active?.removeAttribute("aria-current");
    active = links.get(hash);
    active?.setAttribute("aria-current", "location");
    const target = document.getElementById(hash.slice(1));
    if (!target || !location.hash) return;
    for (let el: HTMLElement | null = target; el; el = el.parentElement) {
      if (el.tagName === "DETAILS") (el as HTMLDetailsElement).open = true;
    }
    target.scrollIntoView({ block: "start" });
    (target.querySelector<HTMLElement>(":scope > summary") || target).focus({
      preventScroll: true,
    });
  }
  addEventListener("hashchange", reveal);
  document.addEventListener("click", (event) => {
    const a = (event.target as Element).closest("a");
    if (a && a.hash === location.hash) requestAnimationFrame(reveal);
  });
  reveal();

  const searchText = entries.map((a) =>
    (a.textContent + " " + a.dataset.text).toLowerCase(),
  );
  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    let count = 0;
    for (const [i, a] of entries.entries()) {
      const match = searchText[i].includes(q);
      if (a.hidden === match) a.hidden = !match;
      if (match) count++;
    }
    matches.textContent = q
      ? count + (count === 1 ? " match" : " matches")
      : "";
    outline.open = true;
  });
  document.addEventListener("keydown", (e) => {
    if (
      e.key === "/" &&
      e.target !== input &&
      !e.metaKey &&
      !e.ctrlKey &&
      !e.altKey
    ) {
      e.preventDefault();
      input.focus();
    } else if (e.target === input && e.key === "Enter") {
      entries.find((a) => !a.hidden)?.click();
    } else if (e.target === input && e.key === "Escape") {
      input.value = "";
      input.dispatchEvent(new Event("input"));
    }
  });
})();
