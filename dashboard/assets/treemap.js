// Treemaps in this app pick a segment; they don't drill down. Plotly zooms into a clicked tile unless a
// 'plotly_treemapclick' handler returns false, which Dash can't set from Python, so it's done here. Returning false
// also stops Plotly's normal click event, so the click is passed to Dash by hand (set_props -> clickData).
(function () {
  function attach(gd) {
    if (gd._noTreemapZoom || typeof gd.on !== "function") return;
    gd._noTreemapZoom = true;
    gd.on("plotly_treemapclick", function (ev) {
      const graph = gd.parentElement && gd.parentElement.closest("[id]");
      const point = ev && ev.points && ev.points[0];
      if (graph && point && window.dash_clientside && window.dash_clientside.set_props) {
        window.dash_clientside.set_props(graph.id, {
          clickData: { points: [{ label: point.label, value: point.value }], ts: Date.now() },
        });
      }
      return false;
    });
  }
  new MutationObserver(function () {
    document.querySelectorAll(".js-plotly-plot").forEach(attach);
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
