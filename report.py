"""Static report page (docs/report.html) for GitHub Pages, and the weekly chart picture.

This file gathers the numbers; colours, type and components live in design.py (rules in DESIGN.md).
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import design
import notify
import rules

NUMBER_FLOW = Path(__file__).parent / "vendor" / "number-flow-0.6.2.min.js"


def _series(store, cfg, trip_id: str) -> dict:
    """Daytime return price per airline per day for one date pair, plus alert markers."""
    prices: dict[str, dict[str, float]] = {c: {} for c in cfg["airlines"]}
    for r in store.db.execute("SELECT day, airline, MIN(price) p FROM pair_quotes WHERE trip=? AND option='day'"
                              " GROUP BY day, airline ORDER BY day", (trip_id,)):
        if r["airline"] in prices:
            prices[r["airline"]][r["day"]] = r["p"]
    alerts = [{"day": r["ts"][:10], "airline": r["airline"], "price": r["price"]}
              for r in store.db.execute("SELECT ts, airline, price FROM alerts WHERE kind='deal' AND search_id=?"
                                        " || ':' || airline || ':day' ORDER BY ts", (trip_id,))
              if r["airline"] in prices]
    return {"prices": prices, "alerts": alerts}


def fare(store, cfg, trip: dict, airline: str, now: datetime, option: str = "day") -> dict:
    """Everything the page says about one fare. Used by the panels, the table and the page script."""
    q = store.latest_pair(f"{trip['id']}:{airline}:{option}")
    flights = cfg["options"][airline][option]
    f = {"price": None, "stale": False, "day": "", "note": None, "no_price": "No price yet", "after_work": None,
         "bag": notify.bag_line(cfg, airline).removeprefix("🧳 "), "url": notify.flights_url(cfg, trip, airline)}
    out, back = cfg["flights"][flights["out"]], cfg["flights"][flights["back"]]
    if q:
        checked = datetime.fromisoformat(q["ts"])
        out, back = (q["out_dep"], q["out_arr"]), (q["back_dep"], q["back_arr"])
        f.update(price=q["price"], day=notify.day_month(checked), url=q["url"] or f["url"],
                 stale=rules.is_stale(checked, now, cfg["rules"]), no_price=None)
        f["note"] = f"Per person, return. Checked {f['day']}."
        if f["stale"]:
            f["no_price"] = "No current price"
            f["note"] = f"Last seen at S${q['price']:,.0f} on {f['day']}. No price found since then."
    f["times"] = [notify.t12(x) for x in (*out, *back)]
    f["out"] = f"{notify.dlabel(trip['out'])}, {f['times'][0]} → {f['times'][1]}"
    f["back"] = f"{notify.dlabel(trip['back'])}, {f['times'][2]} → {f['times'][3]}"
    return f


def _trips(store, cfg, now: datetime) -> list[dict]:
    first = date.fromisoformat(min(t["out"] for t in cfg["trips"]))
    column = lambda iso: (date.fromisoformat(iso) - first).days + 1
    trips = []
    for t in cfg["trips"]:
        fares = {c: fare(store, cfg, t, c, now) for c in cfg["airlines"]}
        for c, f in fares.items():
            limit = cfg["options"][c].get("after_work", {}).get("trips")
            if "after_work" in cfg["options"][c] and (not limit or t["id"] in limit):
                aw = f["aw"] = fare(store, cfg, t, c, now, "after_work")
                if aw["price"] is not None and not aw["stale"]:
                    f["after_work"] = f"After work, leaving {aw['times'][0]}: S${aw['price']:,.0f}"
        current = [f["price"] for f in fares.values() if f["price"] is not None and not f["stale"]]
        trips.append({"id": t["id"], "short": f"{notify.dlabel(t['out'])} – {notify.dlabel(t['back'])}",
                      "title": notify.trip_title(t).replace(" · ", ", "), "label": t.get("label", ""),
                      "from": column(t["out"]), "to": column(t["back"]) + 1, "best": min(current, default=None),
                      "fares": fares, **_series(store, cfg, t["id"])})
    return trips


def _days(cfg) -> str:
    d, last = (date.fromisoformat(f(t[k] for t in cfg["trips"])) for f, k in ((min, "out"), (max, "back")))
    cells = []
    while d <= last:
        cls = ' class="wedding"' if d.isoformat() == str(cfg.get("wedding_date")) else ""
        cells.append(f"<span{cls}>{d:%a}<br>{d.day}</span>")
        d += timedelta(days=1)
    return "".join(cells)


def _table(cfg, trips: list[dict]) -> str:
    codes = list(cfg["airlines"])
    row = lambda name, cells: f'<tr><th scope="row">{name}</th>{"".join(cells)}</tr>'
    main = trips[0]
    rows = [row("Flight times", [f'<td><small>Out {t[0]}</small><small>Back {t[2]}</small></td>'
                                 for t in (main["fares"][c]["times"] for c in codes)])]
    for t in trips:
        label = (f'<small>{html.escape(t["label"])}</small><br>' if t["label"] else "") + html.escape(t["short"])
        rows.append(row(label, [design.price_cell(t["fares"][c]) for c in codes]))
    after = [main["fares"][c].get("aw") for c in codes]
    if any(after):
        rows.append(row(f'<small>After work</small><br>{html.escape(main["short"])}',
                        [design.price_cell(a, f"out {a['times'][0]}" if a else "") for a in after]))
    heads = "".join(f'<th scope="col">{design.airline_name(cfg, c, short=True)}</th>' for c in codes)
    return f'<table><thead><tr><th scope="col">Dates</th>{heads}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def chart_png(store, cfg, path: str | Path) -> bool:
    """Weekly-digest chart picture of the core trip. Returns False when there's no data yet."""
    data = _series(store, cfg, cfg["trips"][0]["id"])
    all_days = sorted({d for p in data["prices"].values() for d in p})
    if not all_days:
        return False
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    bg, ink, ink2, grid = (design.color(n) for n in ("surface", "text", "text-2", "line"))
    days = [datetime.fromisoformat(d) for d in all_days]
    few = len(days) < 15
    fig, ax = plt.subplots(figsize=(7.2, 4.8), dpi=150)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    ends = []
    for code, prices in data["prices"].items():
        pts = [(datetime.fromisoformat(d), p) for d, p in prices.items()]
        if not pts:
            continue
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=design.airline_color(cfg, code), lw=2.2,
                marker="o" if few else None, ms=4, label=cfg["airlines"][code])
        name = cfg["short_names"].get(code, code)
        if rules.is_stale(pts[-1][0], days[-1], cfg["rules"]):
            name = f"{notify.day_month(pts[-1][0])}: {name}"      # an old price must not read as today's
        ends.append((pts[-1][1], pts[-1][0], name))
    for al in data["alerts"]:
        ax.plot(datetime.fromisoformat(al["day"]), al["price"], marker="^", ms=8, ls="none",
                color=design.airline_color(cfg, al["airline"]), mec=bg, mew=1.5)
    if data["alerts"]:
        ax.plot([], [], marker="^", ms=8, color=ink2, ls="none", label="Alert sent")

    span = max((days[-1] - days[0]).days, 6)
    ax.set_xlim(days[0] - timedelta(days=0.5), days[-1] + timedelta(days=span * 0.22))
    # Direct labels at the line ends, nudged apart so they never overlap.
    ends.sort()
    lo, hi = ax.get_ylim()
    ys = [e[0] for e in ends]
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + (hi - lo) * 0.055)
    for (price, d, name), y in zip(ends, ys):
        ax.annotate(f"{name} S${price:.0f}", (d, price), xytext=(mdates.date2num(d) + span * 0.03, y),
                    textcoords="data", va="center", fontsize=9.5, color=ink, fontweight="bold")

    ax.set_title(f"{notify.trip_title(cfg['trips'][0])} · return per person", loc="left",
                 fontsize=12, fontweight="bold", color=ink)
    ax.yaxis.set_major_formatter(lambda v, _: f"S${v:.0f}")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, round(span / 6))) if span <= 21
                               else mdates.AutoDateLocator(maxticks=7))
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(grid)
    ax.grid(axis="y", color=grid)
    ax.tick_params(colors=ink2, labelsize=9, length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False, fontsize=9, labelcolor=ink2)
    fig.tight_layout()
    fig.savefig(path, facecolor=bg)
    plt.close(fig)
    return True


def build(store, cfg, path: str | Path, now: datetime) -> None:
    trips = _trips(store, cfg, now)
    main = trips[0]
    parts = {
        "TOKENS": design.css_tokens(cfg), "CSS": design.COMPONENT_CSS,
        "UPDATED": f"{now.day} {now:%b %Y}, {notify.t12(f'{now:%H:%M}')} Singapore time",
        "NDAYS": str(max(t["to"] for t in trips) - 1), "DAYS": _days(cfg),
        "ROWS": "".join(design.date_row(t, t is main) for t in trips),
        "TITLE": html.escape(main["title"]),
        "FARES": "".join(design.fare_panel(cfg, c, main["fares"][c]) for c in cfg["airlines"]),
        "LEGEND": "".join(f"<li>{design.airline_name(cfg, c)}</li>" for c in cfg["airlines"]),
        "TABLE": _table(cfg, trips),
        "NUMBER_FLOW": NUMBER_FLOW.read_text(),
        # "<" is escaped so no text in the data can close the script tag
        "DATA": json.dumps({"names": cfg["airlines"], "trips": {t["id"]: t for t in trips}},
                           ensure_ascii=False).replace("<", "\\u003c"),
    }
    page = TEMPLATE
    for name, value in parts.items():
        page = page.replace(f"__{name}__", value)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(page)


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SIN⇄Bali Fares</title>
<style>
__TOKENS__
__CSS__
</style>
</head>
<body>
<header class="band"><div class="wrap">
  <h1>Singapore ⇄ Bali fares</h1>
  <p>For the wedding at Glamp Nusa on Sat 4 Sep 2027. Direct flights, same airline both ways, return price per person.</p>
</div></header>
<main class="wrap">
  <h2 id="pick">Choose your dates</h2>
  <fieldset class="dates" aria-labelledby="pick" style="--days:__NDAYS__">
    <div class="days" aria-hidden="true">__DAYS__</div>
    __ROWS__
  </fieldset>
  <p class="small">September 2027. The filled day is the wedding. Prices are the cheapest daytime fare for those dates.</p>

  <h2 data-title>__TITLE__</h2>
  <div class="fares">__FARES__</div>
  <p class="sr" role="status"></p>

  <h2>Price history for these dates</h2>
  <div class="chart"><canvas id="chart" role="img" aria-label="Return price per airline over time. The latest prices are in the table below."></canvas></div>
  <ul class="legend">__LEGEND__<li id="alert-key" hidden><i class="tri"></i>Alert sent</li></ul>

  <h2>All dates</h2>
  __TABLE__
  <footer class="small">
    <p>Updated __UPDATED__. The main weekend is checked daily; other Singapore Airlines dates every few days.</p>
  </footer>
</main>
<script>__NUMBER_FLOW__</script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<script>
const DATA = __DATA__;
const $ = (s, el = document) => el.querySelector(s);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const DAY = 864e5, toDay = iso => Date.parse(iso + 'T00:00:00Z') / DAY;
const fmtDay = n => new Date(n * DAY).toLocaleDateString('en-SG', {day: 'numeric', month: 'short', timeZone: 'UTC'});
const money = v => 'S$' + Math.round(v).toLocaleString('en-SG');
let chart;

function setPrice(el, f) {
  const shown = f.price != null && !f.stale;
  el.hidden = !shown;
  if (!shown) return;
  if (!el.update) { el.textContent = money(f.price); return; }
  el.numberPrefix = 'S$';
  el.format = {maximumFractionDigits: 0};
  el.update(f.price);
}

function showFares(trip) {
  $('[data-title]').textContent = trip.title;
  document.querySelectorAll('.fare').forEach(panel => {
    const f = trip.fares[panel.dataset.airline];
    setPrice($('number-flow', panel), f);
    panel.querySelectorAll('[data-f]').forEach(el => {
      const v = f[el.dataset.f];
      if (el.dataset.f === 'url') { el.href = v; return; }
      el.textContent = v || '';
      el.hidden = !v;
    });
  });
}

function showChart(trip) {
  const box = $('.chart');
  if (chart) chart.destroy();
  chart = null;
  $('.empty', box)?.remove();
  const series = Object.entries(trip.prices).filter(([, p]) => Object.keys(p).length);
  const message = typeof Chart === 'undefined' ? "The chart couldn't load. The prices on this page are still right; reload to try again."
    : !series.length ? 'No prices for these dates yet. The chart starts after the first check.' : '';
  $('canvas', box).hidden = !!message;
  $('#alert-key').hidden = !!message || !trip.alerts.length;
  if (message) { box.insertAdjacentHTML('beforeend', '<p class="empty small"></p>'); $('.empty', box).textContent = message; return; }

  const datasets = series.map(([code, p]) => ({
    label: DATA.names[code], data: Object.entries(p).map(([d, y]) => ({x: toDay(d), y})),
    borderColor: css('--air-' + code), backgroundColor: css('--air-' + code),
    borderWidth: 2, pointRadius: Object.keys(p).length < 20 ? 4 : 0, pointHoverRadius: 5, tension: 0, clip: 8,
  }));
  if (trip.alerts.length) datasets.push({
    label: 'Alert sent', type: 'scatter', pointStyle: 'triangle', pointRadius: 8, pointHoverRadius: 8, order: -1,
    pointBorderColor: css('--surface'), pointBorderWidth: 2, pointBackgroundColor: trip.alerts.map(a => css('--air-' + a.airline)),
    data: trip.alerts.map(a => ({x: toDay(a.day), y: a.price})),
  });
  const xs = Object.values(DATA.trips).flatMap(t => Object.values(t.prices).flatMap(p => Object.keys(p).map(toDay)));
  const ink = css('--text-2'), line = css('--line');
  chart = new Chart($('canvas', box), {
    type: 'line', data: {datasets},
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: {mode: 'nearest', axis: 'x', intersect: false},
      plugins: {legend: {display: false}, tooltip: {callbacks: {
        title: items => items.length ? fmtDay(items[0].parsed.x) : '',
        label: i => `${i.dataset.label}: ${money(i.parsed.y)}`}}},
      scales: {
        x: {type: 'linear', min: Math.min(...xs), max: Math.max(...xs), grid: {display: false}, border: {color: line},
            ticks: {color: ink, maxTicksLimit: 5, precision: 0, maxRotation: 0, callback: fmtDay}},
        y: {grid: {color: line}, border: {display: false}, ticks: {color: ink, maxTicksLimit: 6, callback: money}},
      },
    },
  });
}

const chosen = () => DATA.trips[$('input[name=trip]:checked').value];
function show() { const t = chosen(); showFares(t); showChart(t); }
$('.dates').addEventListener('change', () => {
  show();
  const t = chosen();
  $('[role=status]').textContent = t.title + '. ' + Object.entries(t.fares).map(([c, f]) =>
    `${DATA.names[c]}: ${f.price != null && !f.stale ? money(f.price) : f.no_price}`).join('. ');
});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => showChart(chosen()));
show();
</script>
</body>
</html>
"""
