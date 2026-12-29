"""Render the WP14 report figures from the verified output tables (SVG, no external assets)."""

import argparse
from html import escape
from pathlib import Path

import pandas as pd

NAMES = {
    "impulse": "Kursimpuls",
    "return": "63 Schlusskurse",
    "min_days": "Mindestens 10 Tage",
    "max_days": "Höchstens 40 Tage",
    "depth": "Tiefe bis 25 %",
    "lows": "Geordnete Tiefs",
    "tightening": "Verengung",
    "rising": "Steigende SMA",
    "contact": "SMA-Kontakt",
    "volume": "Volumenrückgang",
}
INK, BLUE, ORANGE, GRID = "#192f47", "#006e77", "#b34c16", "#d9e3eb"


def label(x, y, text, size=15, color=INK, anchor="start", bold=False):
    return (
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{color}" '
        f'font-weight="{650 if bold else 400}">{escape(str(text))}</text>'
    )


def line(x, y, end_x, end_y, color=GRID, width=1):
    return f'<path d="M{x} {y} L{end_x} {end_y}" stroke="{color}" stroke-width="{width}"/>'


def write(path, content, title):
    with path.open("x", encoding="utf-8") as file:
        file.write(
            '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="580" viewBox="0 0 1000 580" '
            'font-family="Segoe UI,Arial,sans-serif">\n'
            f'<title>{escape(title)}</title>\n<rect width="1000" height="580" fill="#ffffff"/>\n'
            + "\n".join(content)
            + "\n</svg>\n"
        )


def intervals(data, path):
    title = "Zusatznutzen je Kontrollchance in Plan-R"
    items = [
        label(24, 38, title, 23, bold=True),
        label(24, 67, "Gleiche Ausbruchsschwelle · 20er-Tagesblöcke · simultane 95-%-Intervalle über 23 Vergleiche"),
    ]
    for col, (name, color) in enumerate([("Einzeln zur Kontrolle", BLUE), ("Innerhalb von WP9", ORANGE)]):
        center = 375 + col * 400
        items.append(label(center, 104, name, 18, color, "middle", True))
        for tick in range(-2, 3):
            x = center + tick * 82
            items.extend(
                [
                    line(x, 135, x, 524, GRID if tick else INK),
                    label(x, 128, f"{tick / 5:.1f}".replace(".", ","), 13, INK, "middle"),
                ]
            )
        for i, (key, text) in enumerate(NAMES.items()):
            row = data.loc[("without_" if col else "only_") + key]
            y = 156 + i * 39
            if not col:
                items.append(label(24, y + 5, text))
            x = center + row.delta * 410
            items.append(line(center + row.lower * 410, y, center + row.upper * 410, y, color, 2))
            items.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{color}"/>')
            items.append(label(x, y - 8, f"{row.delta:+.3f}".replace(".", ","), 12, color, "middle", True))
    items.append(
        label(24, 559, "Links von null kostete der Filter Ertrag. Rechts von null verbesserte er das Ergebnis.")
    )
    write(path, items, title)


def equity(data, path):
    title = "LEAN-Kontowert nach Kosten · Veränderung in Prozent"
    items = [label(24, 38, title, 23, bold=True)]
    names = {
        "control": ("20-Tage-Hoch", BLUE),
        "wp9": ("WP9 + 20-Tage-Hoch", ORANGE),
        "opening": ("WP9 + Eröffnungshoch", "#5950a3"),
    }
    for i, (name, color) in enumerate(names.values()):
        x = 24 + i * 300
        items.extend([line(x, 67, x + 30, 67, color, 3), label(x + 40, 72, name, 16)])
    for i, (period, quarter) in enumerate(data.groupby("period")):
        x = 70 + (i % 2) * 480
        top = 126 + (i // 2) * 218
        items.append(label(x, top - 12, period, 17, bold=True))
        for tick in range(-8, 9, 4):
            y = top + 80 - tick * 10
            items.extend([label(x - 8, y + 5, tick, 13, INK, "end"), line(x, y, x + 410, y, GRID if tick else INK)])
        for variant, (_, color) in names.items():
            values = [0, *((quarter[quarter.variant == variant].equity / 100_000 - 1) * 100)]
            if max(map(abs, values)) > 8:
                raise ValueError(f"{period} exceeds chart scale")
            points = " ".join(
                f"{x + 410 * j / (len(values) - 1):.2f},{top + 80 - value * 10:.2f}" for j, value in enumerate(values)
            )
            items.append(f'<polyline points="{points}" stroke="{color}" stroke-width="2.5" fill="none"/>')
        items.extend(
            [label(x, top + 180, quarter.day.min(), 13), label(x + 410, top + 180, quarter.day.max(), 13, INK, "end")]
        )
    items.append(
        label(24, 559, "Jedes Quartal startet mit 100.000 USD. Die Titelmenge variiert zwischen den Quartalen.")
    )
    write(path, items, title)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    intervals(pd.read_csv(args.tables / "A-bootstrap20.csv", index_col="variant"), args.output / "WP14-Filter.svg")
    equity(pd.read_csv(args.tables / "B-equity.csv"), args.output / "WP14-Konten.svg")
