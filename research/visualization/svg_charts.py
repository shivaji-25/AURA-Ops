from __future__ import annotations

import html
from pathlib import Path

# Okabe-Ito colorblind-safe academic palette
PALETTE = [
    "#0072B2",  # Blue
    "#D55E00",  # Vermilion
    "#009E73",  # Bluish green
    "#E69F00",  # Orange
    "#CC79A7",  # Reddish purple
    "#56B4E9",  # Sky blue
    "#64748B",  # Slate
]


def _esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def _header(w: int, h: int, title: str, subtitle: str, pad_l: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'style="background:#ffffff;font-family:Inter,Segoe UI,Arial,sans-serif">',
        f'<text x="{pad_l}" y="28" fill="#0f172a" font-size="15" font-weight="700">{_esc(title)}</text>',
        f'<text x="{pad_l}" y="46" fill="#475569" font-size="10.5">{_esc(subtitle)}</text>',
    ]


def write_bar_chart_svg(
    path: Path,
    *,
    title: str,
    subtitle: str,
    y_label: str,
    labels: list[str],
    values: list[float],
    error_bars: list[tuple[float, float]] | None = None,
    color: str = "#0072B2",
    max_val: float | None = None,
    value_fmt: str = "{:.3f}",
) -> None:
    w, h = 780, 400
    pad_l, pad_r, pad_t, pad_b = 72, 28, 66, 98
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    hi_candidates = list(values) + [0.001]
    if error_bars:
        hi_candidates.extend(hi for _, hi in error_bars)
    vmax = max_val if max_val is not None else max(hi_candidates) * 1.18
    step = cw / max(len(labels), 1)
    bar_w = max(18.0, min(58.0, step * 0.62))

    lines = _header(w, h, title, subtitle, pad_l)
    lines.append(f'<text x="18" y="{pad_t + ch / 2:.1f}" fill="#334155" font-size="11" text-anchor="middle" transform="rotate(-90 18 {pad_t + ch / 2:.1f})">{_esc(y_label)}</text>')
    for i in range(5):
        y = pad_t + ch - (ch * i / 4)
        v = vmax * i / 4
        lines.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + cw}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        lines.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" fill="#475569" font-size="10" text-anchor="end">{v:.2f}</text>')
    lines.append(f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{pad_l + cw}" y2="{pad_t + ch}" stroke="#334155" stroke-width="1.2"/>')

    for i, (lbl, val) in enumerate(zip(labels, values)):
        cx = pad_l + step * i + step / 2
        v_clamp = max(0.0, val)
        bh = (v_clamp / vmax) * ch if vmax > 0 else 0.0
        y = pad_t + ch - bh
        lines.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{color}"/>')
        if error_bars and i < len(error_bars):
            lo, hi = error_bars[i]
            ylo = pad_t + ch - (max(0.0, lo) / vmax) * ch
            yhi = pad_t + ch - (max(0.0, hi) / vmax) * ch
            lines.append(f'<line x1="{cx:.1f}" y1="{yhi:.1f}" x2="{cx:.1f}" y2="{ylo:.1f}" stroke="#0f172a" stroke-width="1.2"/>')
            lines.append(f'<line x1="{cx - 4:.1f}" y1="{yhi:.1f}" x2="{cx + 4:.1f}" y2="{yhi:.1f}" stroke="#0f172a" stroke-width="1.2"/>')
            lines.append(f'<line x1="{cx - 4:.1f}" y1="{ylo:.1f}" x2="{cx + 4:.1f}" y2="{ylo:.1f}" stroke="#0f172a" stroke-width="1.2"/>')
        lbl_y = min(y - 6, pad_t + ch - (error_bars[i][1] / vmax * ch) - 6) if (error_bars and i < len(error_bars)) else y - 6
        lines.append(f'<text x="{cx:.1f}" y="{max(pad_t + 10, lbl_y):.1f}" fill="#0f172a" font-size="9.5" font-weight="600" text-anchor="middle">{value_fmt.format(val)}</text>')
        lines.append(f'<text x="{cx:.1f}" y="{pad_t + ch + 16:.1f}" fill="#334155" font-size="9.5" text-anchor="end" transform="rotate(-24 {cx:.1f} {pad_t + ch + 16:.1f})">{_esc(lbl)}</text>')

    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_grouped_bar_svg(
    path: Path,
    *,
    title: str,
    subtitle: str,
    y_label: str,
    categories: list[str],
    series: dict[str, list[float]],
    max_val: float | None = None,
) -> None:
    w, h = 800, 420
    pad_l, pad_r, pad_t, pad_b = 72, 28, 86, 98
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    all_vals = [v for vals in series.values() for v in vals] + [0.001]
    vmax = max_val if max_val is not None else max(all_vals) * 1.18
    n_cat = max(len(categories), 1)
    n_ser = max(len(series), 1)
    step = cw / n_cat
    group_w = step * 0.72
    bar_w = max(8.0, group_w / n_ser - 2.0)

    lines = _header(w, h, title, subtitle, pad_l)
    # Legend
    lx = pad_l
    for idx, sname in enumerate(series.keys()):
        col = PALETTE[idx % len(PALETTE)]
        lines.append(f'<rect x="{lx}" y="58" width="12" height="10" fill="{col}" rx="1"/>')
        lines.append(f'<text x="{lx + 16}" y="67" fill="#334155" font-size="10">{_esc(sname)}</text>')
        lx += 16 + len(sname) * 6.5 + 18

    lines.append(f'<text x="18" y="{pad_t + ch / 2:.1f}" fill="#334155" font-size="11" text-anchor="middle" transform="rotate(-90 18 {pad_t + ch / 2:.1f})">{_esc(y_label)}</text>')
    for i in range(5):
        y = pad_t + ch - (ch * i / 4)
        v = vmax * i / 4
        lines.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + cw}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        lines.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" fill="#475569" font-size="10" text-anchor="end">{v:.2f}</text>')
    lines.append(f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{pad_l + cw}" y2="{pad_t + ch}" stroke="#334155" stroke-width="1.2"/>')

    for ci, cat in enumerate(categories):
        gx = pad_l + ci * step + (step - group_w) / 2
        for si, (sname, vals) in enumerate(series.items()):
            col = PALETTE[si % len(PALETTE)]
            val = max(0.0, vals[ci]) if ci < len(vals) else 0.0
            bh = (val / vmax) * ch if vmax > 0 else 0.0
            bx = gx + si * (bar_w + 2.0)
            by = pad_t + ch - bh
            lines.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{col}" rx="1"/>')
        cx = pad_l + ci * step + step / 2
        lines.append(f'<text x="{cx:.1f}" y="{pad_t + ch + 16:.1f}" fill="#334155" font-size="9.5" text-anchor="end" transform="rotate(-22 {cx:.1f} {pad_t + ch + 16:.1f})">{_esc(cat)}</text>')

    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_line_chart_svg(
    path: Path,
    *,
    title: str,
    subtitle: str,
    x_label: str,
    y_label: str,
    x_labels: list[str],
    series: dict[str, list[float]],
    max_val: float | None = None,
) -> None:
    w, h = 780, 400
    pad_l, pad_r, pad_t, pad_b = 72, 28, 86, 62
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    all_vals = [v for vals in series.values() for v in vals] + [0.001]
    vmax = max_val if max_val is not None else max(all_vals) * 1.15
    n_x = max(len(x_labels) - 1, 1)

    lines = _header(w, h, title, subtitle, pad_l)
    lx = pad_l
    for idx, sname in enumerate(series.keys()):
        col = PALETTE[idx % len(PALETTE)]
        lines.append(f'<line x1="{lx}" y1="63" x2="{lx + 18}" y2="63" stroke="{col}" stroke-width="2.5"/>')
        lines.append(f'<text x="{lx + 22}" y="67" fill="#334155" font-size="10">{_esc(sname)}</text>')
        lx += 22 + len(sname) * 6.5 + 16

    for i in range(5):
        y = pad_t + ch - (ch * i / 4)
        lines.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + cw}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        lines.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" fill="#475569" font-size="10" text-anchor="end">{vmax * i / 4:.2f}</text>')
    lines.append(f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{pad_l + cw}" y2="{pad_t + ch}" stroke="#334155" stroke-width="1.2"/>')
    lines.append(f'<text x="{pad_l + cw / 2:.1f}" y="{h - 14}" fill="#334155" font-size="11" text-anchor="middle">{_esc(x_label)}</text>')
    lines.append(f'<text x="18" y="{pad_t + ch / 2:.1f}" fill="#334155" font-size="11" text-anchor="middle" transform="rotate(-90 18 {pad_t + ch / 2:.1f})">{_esc(y_label)}</text>')

    for xi, xl in enumerate(x_labels):
        x = pad_l + (cw * xi / n_x)
        lines.append(f'<text x="{x:.1f}" y="{pad_t + ch + 18}" fill="#334155" font-size="10" text-anchor="middle">{_esc(xl)}</text>')

    for si, (sname, vals) in enumerate(series.items()):
        col = PALETTE[si % len(PALETTE)]
        pts = [(pad_l + cw * i / n_x, pad_t + ch - (max(0.0, v) / vmax) * ch) for i, v in enumerate(vals)]
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        lines.append(f'<polyline fill="none" stroke="{col}" stroke-width="2.2" points="{poly}"/>')
        for x, y in pts:
            lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{col}"/>')

    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_scatter_svg(
    path: Path,
    *,
    title: str,
    subtitle: str,
    x_label: str,
    y_label: str,
    points: list[tuple[str, float, float]],
) -> None:
    w, h = 760, 400
    pad_l, pad_r, pad_t, pad_b = 72, 40, 68, 62
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    xmax = max([x for _, x, _ in points] + [0.1]) * 1.18
    ymax = max([y for _, _, y in points] + [0.1]) * 1.18

    lines = _header(w, h, title, subtitle, pad_l)
    for i in range(5):
        y = pad_t + ch - ch * i / 4
        x = pad_l + cw * i / 4
        lines.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + cw}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        lines.append(f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{pad_t + ch}" stroke="#f1f5f9"/>')
        lines.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" fill="#475569" font-size="10" text-anchor="end">{ymax * i / 4:.2f}</text>')
        lines.append(f'<text x="{x:.1f}" y="{pad_t + ch + 16}" fill="#475569" font-size="10" text-anchor="middle">{xmax * i / 4:.2f}</text>')
    lines.append(f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{pad_l + cw}" y2="{pad_t + ch}" stroke="#334155" stroke-width="1.2"/>')
    lines.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + ch}" stroke="#334155" stroke-width="1.2"/>')
    lines.append(f'<text x="{pad_l + cw / 2:.1f}" y="{h - 14}" fill="#334155" font-size="11" text-anchor="middle">{_esc(x_label)}</text>')
    lines.append(f'<text x="18" y="{pad_t + ch / 2:.1f}" fill="#334155" font-size="11" text-anchor="middle" transform="rotate(-90 18 {pad_t + ch / 2:.1f})">{_esc(y_label)}</text>')

    for idx, (lbl, xv, yv) in enumerate(points):
        col = PALETTE[idx % len(PALETTE)]
        cx = pad_l + (max(0.0, xv) / xmax) * cw
        cy = pad_t + ch - (max(0.0, yv) / ymax) * ch
        lines.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{col}" fill-opacity="0.88" stroke="#0f172a" stroke-width="0.8"/>')
        lines.append(f'<text x="{cx + 8:.1f}" y="{cy + 3:.1f}" fill="#0f172a" font-size="9.5">{_esc(lbl)}</text>')

    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_confusion_matrix_svg(
    path: Path,
    *,
    title: str,
    subtitle: str,
    matrices: list[tuple[str, int, int, int, int]],
) -> None:
    """Render side-by-side 2x2 confusion matrix heatmaps (TP, FN, FP, TN)."""
    n = max(len(matrices), 1)
    cell_w = 138
    gap = 18
    pad_l = 28
    w = max(760, pad_l * 2 + n * cell_w + (n - 1) * gap)
    h = 250
    lines = _header(w, h, title, subtitle, pad_l)

    for i, (name, tp, fp, fn, tn) in enumerate(matrices):
        x0 = pad_l + i * (cell_w + gap)
        y0 = 86
        tot = max(tp + fp + fn + tn, 1)
        lines.append(f'<text x="{x0 + cell_w / 2:.1f}" y="{y0 - 12}" fill="#0f172a" font-size="10.5" font-weight="700" text-anchor="middle">{_esc(name)}</text>')
        cells = [(0, 0, "TP", tp), (1, 0, "FN", fn), (0, 1, "FP", fp), (1, 1, "TN", tn)]
        cw, ch = 64, 56
        for cx_i, cy_i, tag, val in cells:
            ratio = val / tot
            alpha = 0.12 + 0.72 * ratio
            fill = "#009E73" if tag in ("TP", "TN") else "#D55E00"
            bx = x0 + cx_i * (cw + 4)
            by = y0 + cy_i * (ch + 4)
            lines.append(f'<rect x="{bx}" y="{by}" width="{cw}" height="{ch}" rx="3" fill="{fill}" fill-opacity="{alpha:.2f}" stroke="#cbd5e1"/>')
            lines.append(f'<text x="{bx + cw / 2}" y="{by + 23}" fill="#0f172a" font-size="10" font-weight="700" text-anchor="middle">{tag}</text>')
            lines.append(f'<text x="{bx + cw / 2}" y="{by + 41}" fill="#0f172a" font-size="13" font-weight="700" text-anchor="middle">{val}</text>')
        lines.append(f'<text x="{x0 + cell_w / 2:.1f}" y="{y0 + 132}" fill="#64748b" font-size="9" text-anchor="middle">n={tp + fp + fn + tn}</text>')

    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")
