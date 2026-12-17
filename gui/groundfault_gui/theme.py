# groundfault_gui/theme.py
"""
Colours, light and dark appearance -- the look of the ground family.

The colours, the page layout and the dark rules are those of
``groundinsight_gui`` (``theme.py`` and the page CSS of ``app.py``); keep
them in step, so that the packages look alike. The page is written in light
colours. In the dark appearance the rules of :data:`DARK_CSS` replace them
in one place, so a widget never asks which appearance is on. NiceGUI
switches its own widgets and the tables; the Plotly figures are switched by
:data:`PAGE_JS`, because they draw on an SVG of their own that the page's CSS
does not reach -- the server does not know the appearance when it follows the
system.
"""

from typing import Dict, Optional

__all__ = ["ACCENT", "DARK_CSS", "PAGE_CSS", "PAGE_JS", "THEMES", "THEME_ICONS"]

#: The accent colour of the family (buttons, active tab, links).
ACCENT = "#2a78d6"

#: The appearances: the choice and the value of ``ui.dark_mode`` (``None``
#: follows the system).
THEMES: Dict[str, Optional[bool]] = {"auto": None, "light": False, "dark": True}

#: Icon of each appearance on its button in the toolbar.
THEME_ICONS = {"auto": "brightness_auto", "light": "light_mode", "dark": "dark_mode"}

#: The page is as high as the window: toolbar and tabs stay where they are,
#: the open tab takes the rest and scrolls on its own.
PAGE_CSS = """
body { background: #f6f6f4; }
.nicegui-content { height: 100vh; padding: 8px; gap: 8px; flex-wrap: nowrap; }
.gf-toolbar { flex: none; }
.gf-toolbar .q-btn { flex: none; }
.gf-tabs { flex: none; }
.gf-panels { flex: 1 1 0; min-height: 0; }
.gf-panels .q-tab-panel { padding: 8px; }
.gf-panels .q-tab-panel > * { flex-shrink: 0; }
.gf-num { font-variant-numeric: tabular-nums; }
.gf-plain { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px;
            white-space: pre-wrap; }
.gf-step-title { font-weight: 600; }
.gf-plot { width: 100%; }
.gf-figure { max-width: 60rem; background: #ffffff; border-radius: 4px; }
.gf-literal input, .gf-literal textarea { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
                                          font-size: 13px; }
.gf-group { border: 1px solid #e3e5e8; border-radius: 6px; }
.gf-group > .q-expansion-item__container > .q-item { font-weight: 500; min-height: 40px; }
.gf-box { border: 1px solid #e3e5e8; border-radius: 6px; padding: 8px 12px; margin: 4px 0; }
.gf-row { flex-wrap: wrap; }
.gf-cell { flex: 1 1 9rem; min-width: 8rem; }
.gf-steps .q-checkbox { align-items: flex-start; }
.gf-steps .q-checkbox__label { white-space: normal; padding-top: 9px; }
"""

#: Colours of the dark appearance: for the classes the page uses (as in groundinsight-gui).
DARK_CSS = """
.body--dark { --q-primary: #6aa9f0 !important; background: #14171a; color: #e3e8ee; }
/* NiceGUI writes the utility classes as "!important" in a cascade layer. Among important rules the
   first layer wins, so only a rule in a layer before theirs replaces them. */
@layer base {
.body--dark .q-btn.bg-primary, .body--dark .bg-primary.text-white { color: #10151b !important; }
.body--dark .bg-white { background: #1e2227 !important; }
.body--dark .bg-amber-50 { background: #3a2c12 !important; }
.body--dark .bg-amber-100 { background: #4a3410 !important; }
.body--dark .bg-blue-50 { background: #16283d !important; }
.body--dark .bg-green-50 { background: #13301f !important; }
.body--dark .bg-red-50 { background: #3d1715 !important; }
.body--dark .text-gray-500 { color: #9aa3ad !important; }
.body--dark .text-gray-600 { color: #aab3bd !important; }
.body--dark .text-gray-700 { color: #c3cad2 !important; }
.body--dark .text-gray-800, .body--dark .text-gray-900 { color: #e8edf2 !important; }
.body--dark .text-grey-8 { color: #b8c0c9 !important; }
.body--dark .text-amber-600, .body--dark .text-amber-700, .body--dark .text-amber-800,
.body--dark .text-amber-900 { color: #f2b84b !important; }
.body--dark .text-green-800 { color: #7bd6a0 !important; }
.body--dark .text-blue-800 { color: #8cc0f5 !important; }
.body--dark .text-red-800, .body--dark .text-negative { color: #ff9088 !important; }
.body--dark .border, .body--dark .border-t { border-color: #3a414a !important; }
.body--dark .gf-group, .body--dark .gf-box { border-color: #3a414a; }
}
"""

#: Light and dark colours of a figure: text, grid and axis lines.
_FIGURE_COLOURS = {
    "light": {"font": "#2a3f5f", "grid": "#ebedf0", "line": "#c8ccd2"},
    "dark": {"font": "#e3e8ee", "grid": "#2c333b", "line": "#4a535e"},
}

#: Switches the Plotly figures with the appearance of the page.
PAGE_JS = """
<script>
(() => {
  const COLOURS = %s;
  function plots() {
    const dark = document.body.classList.contains("body--dark");
    const c = COLOURS[dark ? "dark" : "light"];
    for (const element of document.querySelectorAll(".js-plotly-plot")) {
      if (element.gfDark === dark || !element.layout || !window.Plotly) continue;
      element.gfDark = dark;
      const update = {"paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)", "font.color": c.font,
                      "legend.bgcolor": "rgba(0,0,0,0)"};
      for (const key of Object.keys(element.layout)) {
        if (/^[xy]axis\\d*$/.test(key)) {
          update[key + ".gridcolor"] = c.grid;
          update[key + ".linecolor"] = c.line;
          update[key + ".zerolinecolor"] = c.line;
        }
      }
      window.Plotly.relayout(element, update);
    }
  }
  // A figure in a tab that is not shown has no size: NiceGUI resizes it all the same, and Plotly reports
  // that as an error. Such a figure is left alone; it is resized when its tab is shown again.
  function guard() {
    const P = window.Plotly;
    if (!P || P.Plots.gfGuarded) return;
    const resize = P.Plots.resize;
    P.Plots.resize = (gd) => {
      const element = typeof gd === "string" ? document.getElementById(gd) : gd;
      if (element && element.offsetParent === null) return Promise.resolve(element);
      return resize(gd);
    };
    P.Plots.gfGuarded = true;
  }
  let waiting = false;
  function schedule() {
    if (waiting) return;
    waiting = true;
    requestAnimationFrame(() => { waiting = false; guard(); plots(); });
  }
  window.addEventListener("DOMContentLoaded", () => {
    // A figure is drawn anew when its tab is shown or its step runs again.
    new MutationObserver(schedule).observe(document.body,
      { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    schedule();
  });
})();
</script>
""" % str(_FIGURE_COLOURS).replace("'", '"')
