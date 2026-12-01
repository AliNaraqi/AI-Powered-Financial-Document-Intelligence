"""Pure-Python SVG charts for reports/figures. No Mac package installs."""

from __future__ import annotations

from pathlib import Path


def _scale(values: list[float], height: float, pad: float = 20.0) -> list[float]:
    lo = min(values)
    hi = max(values)
    span = (hi - lo) or 1.0
    return [pad + (height - 2 * pad) * (1 - (value - lo) / span) for value in values]


def line_chart_svg(
    labels: list[str],
    series: dict[str, list[float]],
    *,
    title: str,
    y_label: str,
    width: int = 900,
    height: int = 420,
) -> str:
    colors = ["#0f6e56", "#b45309", "#1d4ed8", "#9f1239"]
    left, right, top, bottom = 70, 30, 50, 50
    plot_w = width - left - right
    plot_h = height - top - bottom
    all_vals = [v for values in series.values() for v in values]
    ys = {name: _scale(values, plot_h) for name, values in series.items()}
    xs = [left + i * plot_w / max(len(labels) - 1, 1) for i in range(len(labels))]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="100%" height="100%" fill="#f7f3ea"/>',
        f'<text x="{width/2}" y="28" text-anchor="middle" font-family="Palatino, serif" font-size="22">{title}</text>',
        f'<text x="18" y="{height/2}" transform="rotate(-90 18 {height/2})" text-anchor="middle" font-family="Avenir, sans-serif" font-size="12" fill="#5d6b7c">{y_label}</text>',
    ]
    for i, label in enumerate(labels):
        parts.append(
            f'<text x="{xs[i]}" y="{height-18}" text-anchor="middle" font-family="Avenir, sans-serif" font-size="12" fill="#5d6b7c">{label}</text>'
        )
    for idx, (name, values) in enumerate(series.items()):
        color = colors[idx % len(colors)]
        points = " ".join(f"{xs[i]},{top + ys[name][i]}" for i in range(len(values)))
        parts.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{points}"/>'
        )
        for i, value in enumerate(values):
            parts.append(
                f'<circle cx="{xs[i]}" cy="{top + ys[name][i]}" r="4.5" fill="{color}"/>'
            )
        parts.append(
            f'<text x="{width - right - 8}" y="{top + 18 + idx * 18}" text-anchor="end" font-family="Avenir, sans-serif" font-size="12" fill="{color}">{name}</text>'
        )
    # min/max annotations
    parts.append(
        f'<text x="{left}" y="{top - 8}" font-family="Avenir, sans-serif" font-size="11" fill="#5d6b7c">max {max(all_vals):,.2f}</text>'
    )
    parts.append(
        f'<text x="{left}" y="{height - bottom + 14}" font-family="Avenir, sans-serif" font-size="11" fill="#5d6b7c">min {min(all_vals):,.2f}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def bar_chart_svg(
    labels: list[str],
    series: dict[str, list[float]],
    *,
    title: str,
    y_label: str,
    width: int = 900,
    height: int = 420,
) -> str:
    colors = ["#0f6e56", "#b45309", "#1d4ed8"]
    left, right, top, bottom = 70, 30, 50, 50
    plot_w = width - left - right
    plot_h = height - top - bottom
    all_vals = [v for values in series.values() for v in values]
    lo = min(0.0, min(all_vals))
    hi = max(all_vals)
    span = (hi - lo) or 1.0
    group_w = plot_w / max(len(labels), 1)
    bar_w = group_w / (len(series) + 1)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="100%" height="100%" fill="#f7f3ea"/>',
        f'<text x="{width/2}" y="28" text-anchor="middle" font-family="Palatino, serif" font-size="22">{title}</text>',
        f'<text x="18" y="{height/2}" transform="rotate(-90 18 {height/2})" text-anchor="middle" font-family="Avenir, sans-serif" font-size="12" fill="#5d6b7c">{y_label}</text>',
    ]
    zero_y = top + plot_h * (1 - (0 - lo) / span)
    parts.append(f'<line x1="{left}" y1="{zero_y}" x2="{width-right}" y2="{zero_y}" stroke="#d5cfc3"/>')
    for i, label in enumerate(labels):
        x0 = left + i * group_w
        parts.append(
            f'<text x="{x0 + group_w/2}" y="{height-18}" text-anchor="middle" font-family="Avenir, sans-serif" font-size="12" fill="#5d6b7c">{label}</text>'
        )
        for idx, (name, values) in enumerate(series.items()):
            value = values[i]
            y = top + plot_h * (1 - (value - lo) / span)
            h = abs(zero_y - y)
            y_top = min(y, zero_y)
            x = x0 + (idx + 0.5) * bar_w
            color = colors[idx % len(colors)]
            parts.append(
                f'<rect x="{x}" y="{y_top}" width="{bar_w * 0.85}" height="{h}" fill="{color}" rx="4"/>'
            )
    for idx, name in enumerate(series):
        color = colors[idx % len(colors)]
        parts.append(
            f'<text x="{width - right - 8}" y="{top + 18 + idx * 18}" text-anchor="end" font-family="Avenir, sans-serif" font-size="12" fill="{color}">{name}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def write_svg(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
