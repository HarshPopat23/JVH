"use strict";
(() => {
  const entries = JSON.parse(document.getElementById("site-data").textContent);
  const input = document.getElementById("site-query");
  const results = document.getElementById("site-results");
  const count = document.getElementById("site-count");
  document.getElementById("site-search").hidden = false;
  input.addEventListener("input", () => {
    results.replaceChildren();
    const query = input.value.trim().toLowerCase();
    const matches = query
      ? entries.filter((e) =>
          (e.title + " " + e.text).toLowerCase().includes(query),
        )
      : [];
    count.textContent = query
      ? `${matches.length} matches (showing up to 100)`
      : "";
    for (const entry of matches.slice(0, 100)) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = entry.url;
      link.textContent = entry.title + " · " + entry.text;
      item.append(link);
      results.append(item);
    }
  });
})();
