// 1. CSV export for any chart: a button with class "csv-export" and data-graph="<graph id>" downloads the data the
//    chart is drawn from (its visible traces), so each chart doesn't need its own server callback.
// 2. Reduced motion: Plotly's chart transitions are removed for users whose system asks for less motion (the CSS
//    fades and the count-up already respect it).
(function () {
  "use strict";

  // ---- CSV -------------------------------------------------------------------------------------------------------
  function cell(v) {
    if (v === null || v === undefined || (typeof v === "number" && isNaN(v))) return "";
    if (typeof v === "number" && !Number.isInteger(v)) v = Math.round(v * 1e4) / 1e4;  // keeps cents, trims noise
    const s = String(v).replace(/<[^>]+>/g, " ")           // strip <b>/<br> from hover text
      .replace(/^(\d{4}-\d\d-\d\d)[ T]00:00(:00(\.0+)?)?$/, "$1"); // midnight timestamps -> plain dates
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function rowsFor(trace) {
    const name = /^trace \d+$/.test(trace.name || "") ? "" : trace.name || "";  // Plotly's default names
    const list = (a) => (a ? Array.from(a) : []);   // typed arrays (Float64Array) can't map to row objects
    const n = (a) => (a && a.length) || 0;
    switch (trace.type) {
      case "heatmap": {                                    // one row per cell
        const rows = [];
        list(trace.z).forEach((r, i) => list(r).forEach((z, j) =>
          rows.push({ series: name, row: trace.y ? trace.y[i] : i, column: trace.x ? trace.x[j] : j, value: z })));
        return rows;
      }
      case "treemap":
        return list(trace.labels).map((l, i) => ({ label: l, value: trace.values[i] }));
      case "choropleth":                                   // customdata holds the real values (z may be log10)
        return list(trace.locations).map((loc, i) =>
          ({ state: loc, value: trace.customdata ? trace.customdata[i] : trace.z[i] }));
      case "scattergeo":
        return list(trace.lon).map((lon, i) => ({ series: name, lon, lat: trace.lat[i],
          text: Array.isArray(trace.text) ? trace.text[i] : "" }));
      default: {                                           // bar, scatter, funnel: x/y pairs
        const len = Math.max(n(trace.x), n(trace.y));
        const rows = [];
        for (let i = 0; i < len; i++) {
          rows.push({ series: name, x: trace.x ? trace.x[i] : "", y: trace.y ? trace.y[i] : "",
            ...(Array.isArray(trace.text) ? { label: trace.text[i] } : {}) });
        }
        return rows;
      }
    }
  }

  function toCsv(gd) {
    // _fullData, not data: Plotly for Python sends number arrays base64-encoded, and only _fullData holds them
    // decoded. Skip helper layers: background maps, reference lines and other traces drawn without hover.
    const traces = (gd._fullData || []).filter((t) => t.hoverinfo !== "skip" && t.visible === true);
    const rows = traces.flatMap(rowsFor);
    if (!rows.length) return null;
    const cols = [...new Set(rows.flatMap(Object.keys))].filter((c) => rows.some((r) => r[c] !== "" && r[c] !== undefined));
    // Name the x/y columns after the chart's axis titles when it has them (from gd.layout, the figure as sent:
    // Plotly's _fullLayout fills a "Click to enter ... title" placeholder into untitled axes)
    const axisTitle = (ax) => {
      const t = gd.layout && gd.layout[ax] && gd.layout[ax].title;
      return typeof t === "string" ? t : t && t.text;
    };
    const header = cols.map((c) => (c === "x" || c === "y") && axisTitle(c + "axis") ? axisTitle(c + "axis") : c);
    return [header.map(cell).join(","), ...rows.map((r) => cols.map((c) => cell(r[c])).join(","))].join("\n");
  }

  function download(text, filename) {
    const url = URL.createObjectURL(new Blob(["﻿" + text], { type: "text/csv;charset=utf-8" })); // BOM: Excel reads UTF-8
    const a = Object.assign(document.createElement("a"), { href: url, download: filename + ".csv" });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  document.addEventListener("click", function (e) {
    const button = e.target.closest && e.target.closest(".csv-export[data-graph]");
    if (!button) return;
    const gd = document.querySelector("#" + CSS.escape(button.dataset.graph) + " .js-plotly-plot");
    const csv = gd && toCsv(gd);
    if (csv) download(csv, button.dataset.filename || "olist_chart");
  });
  window.olistChartCsv = (graphId) => {                 // used by the tests
    const gd = document.querySelector("#" + CSS.escape(graphId) + " .js-plotly-plot");
    return gd ? toCsv(gd) : null;
  };

  // ---- Reduced motion ----------------------------------------------------------------------------------------------
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  function patchPlotly() {
    const P = window.Plotly;
    if (!P || P._olistNoMotion) return !!P;
    ["react", "newPlot"].forEach(function (fn) {
      const original = P[fn];
      P[fn] = function (gd, data, layout, config) {
        if (reduce && reduce.matches) {
          const fig = data && !Array.isArray(data) ? data : null;   // react(gd, {data, layout}) or (gd, data, layout)
          const lay = fig ? fig.layout : layout;
          if (lay && lay.transition) lay.transition = { duration: 0 };
        }
        return original.apply(this, arguments);
      };
    });
    P._olistNoMotion = true;
    return true;
  }
  if (!patchPlotly()) {                                  // Plotly loads after this file; wait for it
    const timer = setInterval(function () { if (patchPlotly()) clearInterval(timer); }, 50);
    setTimeout(function () { clearInterval(timer); }, 20000);
  }
})();
