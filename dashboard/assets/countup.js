// KPI count-up: any element with class "countup" animates from 0 to its data-value when it appears or changes.
// The server already renders the final text, so this is purely visual; it is skipped for users who prefer
// reduced motion. Formats: brl (compact R$), int, pct (1 decimal), dec2.
(function () {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const DURATION = 900; // ms

  function format(value, fmt) {
    if (fmt === "brl") {
      const abs = Math.abs(value);
      if (abs >= 1e6) return "R$ " + (value / 1e6).toFixed(2) + "M";
      if (abs >= 1e3) return "R$ " + (value / 1e3).toFixed(1) + "k";
      return "R$ " + value.toFixed(0);
    }
    if (fmt === "pct") return value.toFixed(1) + "%";
    if (fmt === "dec2") return value.toFixed(2);
    return Math.round(value).toLocaleString("en-US");
  }

  function animate(el) {
    const target = parseFloat(el.dataset.value);
    if (Number.isNaN(target) || el.dataset.animated === el.dataset.value) return;
    el.dataset.animated = el.dataset.value;
    const finalText = el.textContent; // the server's formatting is the source of truth
    if (reduceMotion) return;
    const start = performance.now();
    function step(now) {
      const t = Math.min((now - start) / DURATION, 1);
      const eased = 1 - Math.pow(1 - t, 3); // ease-out cubic
      el.textContent = t < 1 ? format(target * eased, el.dataset.format) : finalText;
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  // React only to a changed data-value or to new elements. Each animation frame rewrites the number's text, which is
  // also a DOM change; without this filter every frame would set the observer off and search the whole page again.
  const observer = new MutationObserver(function (mutations) {
    const relevant = mutations.some(function (m) {
      return m.type === "attributes" || Array.prototype.some.call(m.addedNodes, function (n) { return n.nodeType === 1; });
    });
    if (relevant) document.querySelectorAll(".countup").forEach(animate);
  });
  function start() {
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-value"] });
    document.querySelectorAll(".countup").forEach(animate);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
