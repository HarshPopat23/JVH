"use strict";
(() => {
  let closed = [];
  addEventListener("beforeprint", () => {
    closed = Array.from(document.querySelectorAll("details:not([open])"));
    closed.forEach((element) => {
      element.open = true;
    });
  });
  addEventListener("afterprint", () => {
    closed.forEach((element) => {
      element.open = false;
    });
    closed = [];
  });
})();
