# Design rules

For everything guests see outside Telegram text: the report page and the Sunday chart picture.
Most guests open the page on a phone, from Telegram, to answer one question: *what do flights cost for my dates?*

## Where things live

| What | Where |
|---|---|
| Colours, CSS, HTML components | `design.py` |
| Numbers, page order, page script | `report.py` |
| Dates, times, money and bag wording | helpers in `notify.py` (shared with Telegram messages) |

## Rules

1. **Colours only in `design.py`.** Use a token (`var(--accent)`, `design.color("text")`). Every token has a light and a dark value.
2. **Text is `text` or `text-2`.** Nothing paler. Both pass 4.5:1 contrast in both modes.
3. **Colour follows the airline**, by its place in `config.yaml`. Always show the name beside the colour. Wine (`accent`) is for selection and links, never for an airline.
4. **Four text sizes:** 1.75 / 1.25 / 1 / .875 rem. Nothing smaller. Serif for page and section titles only.
5. **Spacing:** 4, 8, 16, 24, 40 px (10 px only to pad links to a 44 px tap area). Separate things with space or one thin line, not boxes and shadows.
6. **Everything fits 360 px wide.** No sideways scrolling: that is how the Singapore Airlines column went missing on phones.
7. **Tap targets are at least 44 px high**, work by keyboard and show a focus ring.
8. **Never present an old price as current.** Use `report.fare()`; it sets `stale`. Say "last seen 14 Dec".
9. **Missing data gets a sentence** saying what is missing. Never a blank or a guess.
10. **Motion only answers a tap**, and stops when the phone asks for reduced motion.

## Components

| Component | Use it for |
|---|---|
| `airline_name` | Any mention of an airline next to data |
| `date_row` | One set of dates in the picker |
| `fare_panel` | One airline's fare for the chosen dates |
| `price_cell` | A fare in the table |

To add an airline or dates, edit `config.yaml`; the page follows. To add a component, put its function and its
CSS block in `design.py` under the same name.

## Libraries

The page is one static file written by Python, with no React and no build step. Keep it that way.

| Library | Decision |
|---|---|
| Chart.js | Kept: price history |
| NumberFlow | **Used**: prices roll when the dates change, so guests see which way they moved. Saved in `vendor/`, no network needed |
| Motion | Not needed: one colour transition, done in CSS |
| Bézier Easing | Not needed: CSS has `cubic-bezier()` |
| dnd kit | Nothing to drag |
| Animate UI, Magic UI, affectUI, React Bits | React only, and mostly decoration |
| Liquid Glass React | React only; its README says Safari and Firefox show the effect only partly, and text on glass is harder to read |

## Checking a change

```bash
python -m unittest discover -s tests       # contrast, stray colours, sizes, stale prices
python main.py --dry-run --digest          # prints the folder holding a test report.html
```
Open that page at 360 px wide, in light and dark. Don't commit `docs/report.html`: the daily run rebuilds it.
