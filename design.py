"""Shared look of everything guests see outside Telegram text: the report page and the weekly chart picture.

Rules for using this are in DESIGN.md; tests/test_design.py enforces the checkable ones.
Colours are written here and nowhere else.
"""
from __future__ import annotations

from html import escape as h

# name: (light, dark)
TOKENS = {
    "surface":    ("#ffffff", "#1c1215"),   # page and chart background
    "text":       ("#2a1118", "#f6ebee"),
    "text-2":     ("#65494f", "#cdb6bc"),   # secondary text; the quietest text allowed
    "line":       ("#e6d9dc", "#46323a"),   # rules, chart grid
    "idle":       ("#f0e4e7", "#38262c"),   # unselected bars, wedding-day column
    "accent":     ("#6d1530", "#f0a6b8"),   # links, selected dates, focus ring
    "on-accent":  ("#ffffff", "#2a0a14"),
    "band":       ("#6d1530", "#3d0d1c"),   # page header
    "on-band":    ("#ffffff", "#f6ebee"),
}

# Validated for colour-blind separation. Colour follows the airline's place in config.yaml, never its price rank.
AIRLINE_COLORS = [("#2a78d6", "#3987e5"), ("#eb6834", "#d95926"), ("#1baf7a", "#199e70"), ("#eda100", "#c98500")]

LIGHT, DARK = 0, 1


def color(name: str, mode: int = LIGHT) -> str:
    return TOKENS[name][mode]


def airline_color(cfg: dict, airline: str, mode: int = LIGHT) -> str:
    return AIRLINE_COLORS[list(cfg["airlines"]).index(airline)][mode]


def _vars(cfg: dict, mode: int) -> str:
    pairs = [(n, v[mode]) for n, v in TOKENS.items()]
    pairs += [(f"air-{c}", airline_color(cfg, c, mode)) for c in cfg["airlines"]]
    return " ".join(f"--{n}: {v};" for n, v in pairs) + f" color-scheme: {'dark' if mode else 'light'};"


def css_tokens(cfg: dict) -> str:
    return (f":root {{ {_vars(cfg, LIGHT)} }}\n"
            f"@media (prefers-color-scheme: dark) {{ :root:not([data-theme=\"light\"]) {{ {_vars(cfg, DARK)} }} }}\n"
            f":root[data-theme=\"dark\"] {{ {_vars(cfg, DARK)} }}")


# ---- components: each returns HTML; its CSS is the block of the same name in COMPONENT_CSS ----

def airline_name(cfg: dict, airline: str, short: bool = False) -> str:
    """Airline with its colour key. The name is always written out; colour is never the only cue."""
    name = (cfg["short_names"] if short else cfg["airlines"]).get(airline, airline)
    return f'<span class="airline"><i style="background:var(--air-{h(airline)})"></i>{h(name)}</span>'


def price_cell(f: dict | None, extra: str = "") -> str:
    """Table cell for one fare from report.fare(). Old fares read 'last seen', never 'checked'."""
    if not f or f["price"] is None:
        return '<td class="old">No price yet</td>'
    note = f'{"last seen" if f["stale"] else "checked"} {f["day"]}'
    lines = "".join(f"<small>{h(x)}</small>" for x in (extra, note) if x)
    return f'<td{" class=old" if f["stale"] else ""}><b>S${f["price"]:,.0f}</b>{lines}</td>'


def date_row(trip: dict, first: bool) -> str:
    """One choice in the date picker: a bar across the days of the stay, with its cheapest fare."""
    price = f'S${trip["best"]:,.0f}' if trip["best"] is not None else "–"
    spoken = f'{trip["title"]}, ' + (f"cheapest {price}" if trip["best"] is not None else "no current price")
    return (f'<input type="radio" name="trip" id="t-{h(trip["id"])}" value="{h(trip["id"])}" aria-label="{h(spoken)}"'
            f'{" checked" if first else ""}>'
            f'<label class="stay" for="t-{h(trip["id"])}"><span class="bar" style="grid-column:{trip["from"]}/{trip["to"]}">'
            f'{h(trip["short"])}</span><span class="best">{price}</span></label>')


def fare_panel(cfg: dict, airline: str, f: dict) -> str:
    """Current fare for the chosen dates. The page script refills the data-f slots, using the same dict."""
    def slot(tag: str, name: str) -> str:
        return f'<{tag} data-f="{name}"{"" if f[name] else " hidden"}>{h(f[name] or "")}</{tag}>'
    shown = f["price"] is not None and not f["stale"]
    price = f'S${f["price"]:,.0f}' if shown else ""
    return (f'<article class="fare" data-airline="{h(airline)}"><h3>{airline_name(cfg, airline)}</h3>'
            f'<p class="price"><number-flow{"" if shown else " hidden"}>{price}</number-flow>{slot("span", "no_price")}</p>'
            f'{slot("p", "note")}<dl><dt>Out</dt><dd data-f="out">{h(f["out"])}</dd>'
            f'<dt>Back</dt><dd data-f="back">{h(f["back"])}</dd></dl>{slot("p", "after_work")}'
            f'<p>{h(f["bag"])}</p><a data-f="url" href="{h(f["url"])}">Check on Google Flights</a></article>')


# Type: 1.75 title, 1.25 section, 1 body, .875 small (rem). Space: 4 8 16 24 40 (px). Radius: 6px bars only.
COMPONENT_CSS = """
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--surface); color: var(--text);
  font: 1rem/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.wrap { max-width: 760px; margin: 0 auto; padding: 0 16px; }
h1, h2 { font-family: ui-serif, "New York", "Noto Serif", Georgia, serif; font-weight: 600; line-height: 1.2;
  text-wrap: balance; }
h1 { font-size: 1.75rem; margin: 0 0 8px; }
h2 { font-size: 1.25rem; margin: 40px 0 8px; }
h3 { font-size: 1rem; margin: 0; }
p { margin: 0 0 8px; }
small, .small { font-size: .875rem; color: var(--text-2); }
a { color: var(--accent); text-underline-offset: 3px; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

/* header band */
.band { background: var(--band); color: var(--on-band); padding: 24px 0; }
.band p { margin: 0; }

/* airline_name */
.airline { white-space: nowrap; }
.airline i { display: inline-block; width: 14px; height: 4px; border-radius: 2px; margin-right: 8px; vertical-align: middle; }

/* date_row */
.dates { border: 0; margin: 0 0 8px; padding: 0; position: relative; }
.dates input { position: absolute; opacity: 0; pointer-events: none; }
.days, .stay { display: grid; grid-template-columns: repeat(var(--days), 1fr) 4.25rem; align-items: center; }
.days { font-size: .875rem; line-height: 1.25; text-align: center; color: var(--text-2); }
.days > span { padding: 4px 0; }
.days .wedding { background: var(--accent); color: var(--on-accent); border-radius: 6px; font-weight: 600; }
.stay { min-height: 44px; cursor: pointer; border-top: 1px solid var(--line); }
.bar { grid-row: 1; background: var(--idle); border-radius: 6px; padding: 4px; font-size: .875rem; text-align: center;
  white-space: nowrap; transition: background-color .15s, color .15s; }
.best { grid-column: -2 / -1; grid-row: 1; text-align: right; font-variant-numeric: tabular-nums; }
.stay:hover .bar { box-shadow: inset 0 0 0 2px var(--accent); }
input:checked + .stay .bar { background: var(--accent); color: var(--on-accent); }
input:checked + .stay .best { font-weight: 700; }
input:focus-visible + .stay { outline: 3px solid var(--accent); outline-offset: -2px; border-radius: 6px; }

/* fare_panel */
.fares { display: grid; gap: 0 40px; }
.fare { padding: 16px 0; border-top: 1px solid var(--line); }
.fare p { font-size: .875rem; color: var(--text-2); }
.fare .price { font-size: 1.75rem; line-height: 1.3; font-weight: 700; color: var(--text); margin: 0;
  font-variant-numeric: tabular-nums; }
.fare .price span { font-size: 1.25rem; font-weight: 600; }
.fare dl { display: grid; grid-template-columns: 3rem 1fr; margin: 8px 0; }
.fare dt { color: var(--text-2); }
.fare dd { margin: 0; }
.fare a { display: inline-block; padding: 10px 0; }
@media (min-width: 640px) { .fares { grid-template-columns: 1fr 1fr; } }

/* chart */
.chart { position: relative; height: 280px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 8px 0 0; padding: 0; list-style: none; font-size: .875rem; }
.tri { display: inline-block; border: 6px solid transparent; border-top: 0; border-bottom: 10px solid var(--text-2); margin-right: 8px; }

/* price table */
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; padding: 8px 8px 8px 0; border-bottom: 1px solid var(--line); vertical-align: top; }
thead th { font-size: .875rem; }
tbody th { font-weight: 400; font-size: .875rem; white-space: nowrap; }
td small { display: block; }
td b { font-weight: 600; font-variant-numeric: tabular-nums; }
.old, .old b { color: var(--text-2); font-weight: 400; }
footer { margin: 24px 0 40px; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
"""
