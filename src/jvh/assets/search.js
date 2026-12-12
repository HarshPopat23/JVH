(() => {
  const input = document.getElementById("search");
  const outline = document.querySelector(".outline");
  const entries = Array.from(document.querySelectorAll("#tree a"));
  const links = document.querySelectorAll("nav a");
  const matches = document.getElementById("matches");
  document.getElementById("searchbox").hidden = false;
  const small = matchMedia("(max-width: 750px)");
  outline.open = !small.matches;
  small.addEventListener("change", () => {
    outline.open = !small.matches;
  });

  function reveal() {
    const hash = location.hash || "#overview";
    for (const a of links) {
      if (a.hash === hash) a.setAttribute("aria-current", "location");
      else a.removeAttribute("aria-current");
    }
    const target = document.getElementById(hash.slice(1));
    if (!target || !location.hash) return;
    for (let el = target; el; el = el.parentElement) {
      if (el.tagName === "DETAILS") el.open = true;
    }
    target.scrollIntoView({ block: "start" });
    (target.querySelector(":scope > summary") || target).focus({
      preventScroll: true,
    });
  }
  addEventListener("hashchange", reveal);
  document.addEventListener("click", (event) => {
    const a = event.target.closest("a");
    if (a && a.hash === location.hash) requestAnimationFrame(reveal);
  });
  reveal();

  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    let count = 0;
    for (const a of entries) {
      a.hidden = !(a.textContent + " " + a.dataset.text)
        .toLowerCase()
        .includes(q);
      if (!a.hidden) count++;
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
