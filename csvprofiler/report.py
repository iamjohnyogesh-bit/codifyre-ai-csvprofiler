"""Self-contained HTML dashboard for an analysis result.

No CDN, no build step: the whole report is one file you can email or open
offline. Dark theme by default with a light toggle that is remembered in
localStorage.
"""

from __future__ import annotations

import datetime as _dt
import html
from typing import Iterable, List, Optional

from . import __version__
from .core import Analysis
from .issues import grade_color
from .profile import ColumnProfile


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


_CSS = """
:root {
  --bg: #0d1117;
  --panel: #161b22;
  --panel-2: #1c2129;
  --border: #30363d;
  --text: #e6edf3;
  --muted: #8b949e;
  --accent: #2f81f7;
  --accent-soft: rgba(47,129,247,0.14);
  --high: #f85149;
  --medium: #d29922;
  --low: #58a6ff;
  --ok: #3fb950;
  --shadow: 0 1px 0 rgba(255,255,255,0.03);
}
body.light {
  --bg: #f6f8fa;
  --panel: #ffffff;
  --panel-2: #f0f3f6;
  --border: #d0d7de;
  --text: #1f2328;
  --muted: #59636e;
  --accent: #0969da;
  --accent-soft: rgba(9,105,218,0.10);
  --high: #cf222e;
  --medium: #9a6700;
  --low: #0969da;
  --ok: #1a7f37;
  --shadow: 0 1px 3px rgba(31,35,40,0.06);
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  font-size: 15px;
  line-height: 1.5;
  transition: background 120ms ease, color 120ms ease;
}
.wrap { max-width: 1180px; margin: 0 auto; padding: 0 20px 56px; }
.topbar {
  display: flex; align-items: center; gap: 14px;
  padding: 18px 0 16px; border-bottom: 1px solid var(--border); margin-bottom: 26px;
}
.brand { display: flex; align-items: center; gap: 10px; }
.logo {
  width: 32px; height: 32px; border-radius: 8px;
  background: linear-gradient(135deg, #2f81f7, #1f6feb 55%, #8250df);
  color: #fff; font-weight: 700; font-size: 15px;
  display: flex; align-items: center; justify-content: center;
}
.brand-name { font-weight: 650; letter-spacing: 0.2px; }
.brand-sub { color: var(--muted); font-size: 13px; }
.spacer { flex: 1; }
.toggle {
  border: 1px solid var(--border); background: var(--panel); color: var(--text);
  border-radius: 8px; padding: 7px 12px; font-size: 13px; cursor: pointer;
  font-family: inherit;
}
.toggle:hover { border-color: var(--accent); color: var(--accent); }
h1 { font-size: 22px; margin: 0 0 4px; font-weight: 650; }
.sub { color: var(--muted); font-size: 13px; margin: 0; }
.hero {
  display: flex; gap: 22px; align-items: center; flex-wrap: wrap;
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 22px; margin: 18px 0 22px; box-shadow: var(--shadow);
}
.score {
  width: 112px; height: 112px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  flex: 0 0 auto;
}
.score-inner {
  width: 88px; height: 88px; border-radius: 50%; background: var(--panel);
  display: flex; flex-direction: column; align-items: center; justify-content: center;
}
.score-num { font-size: 30px; font-weight: 700; line-height: 1; }
.score-label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.08em; margin-top: 6px; }
.grade { font-size: 13px; color: var(--muted); margin-top: 2px; }
.hero-body { flex: 1 1 260px; min-width: 240px; }
.hero-body h2 { margin: 0 0 8px; font-size: 15px; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; }
.chips { display: flex; gap: 10px; flex-wrap: wrap; }
.chip {
  border: 1px solid var(--border); border-radius: 999px; padding: 6px 12px;
  font-size: 13px; background: var(--panel-2);
}
.chip b { font-weight: 650; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 7px; vertical-align: 1px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 26px; }
.card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; box-shadow: var(--shadow); }
.card .k { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; }
.card .v { font-size: 22px; font-weight: 650; margin-top: 4px; }
.card .n { color: var(--muted); font-size: 12px; }
section { margin-bottom: 30px; }
section > h2 { font-size: 16px; margin: 0 0 12px; font-weight: 650; }
section > h2 span.count { color: var(--muted); font-weight: 400; font-size: 13px; margin-left: 8px; }
.panel { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; box-shadow: var(--shadow); }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
th { background: var(--panel-2); font-weight: 600; font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; white-space: nowrap; }
tbody tr:last-child td { border-bottom: none; }
tbody tr:hover td { background: var(--panel-2); }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
.badge.high { background: rgba(248,81,73,0.16); color: var(--high); }
.badge.medium { background: rgba(210,153,34,0.16); color: var(--medium); }
.badge.low { background: rgba(88,166,255,0.16); color: var(--low); }
.badge.type { background: var(--accent-soft); color: var(--accent); text-transform: none; letter-spacing: 0; }
.issue { display: flex; gap: 12px; padding: 12px 14px; border-bottom: 1px solid var(--border); }
.issue:last-child { border-bottom: none; }
.issue .body { flex: 1; }
.issue .title { font-weight: 600; margin-bottom: 2px; }
.issue .detail { color: var(--muted); font-size: 13px; }
.issue .col { font-size: 12px; color: var(--muted); margin-top: 4px; }
.issue .col .mono { color: var(--text); }
.bar { height: 6px; border-radius: 3px; background: var(--panel-2); overflow: hidden; min-width: 56px; margin-top: 5px; }
.bar > i { display: block; height: 100%; border-radius: 3px; }
.empty-state { padding: 18px; color: var(--muted); }
.scroll { overflow-x: auto; }
td.cell { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
footer { color: var(--muted); font-size: 12.5px; border-top: 1px solid var(--border); padding-top: 16px; margin-top: 8px; }
footer a { color: var(--accent); text-decoration: none; }
.tops { color: var(--muted); font-size: 12.5px; }
"""

_JS = """
(function () {
  var KEY = 'codifyre-csvprofiler-theme';
  var btn = document.getElementById('theme-toggle');
  try {
    if (window.localStorage.getItem(KEY) === 'light') {
      document.body.classList.add('light');
    }
  } catch (e) { /* storage can be blocked; the report still works */ }
  function label() {
    btn.textContent = document.body.classList.contains('light') ? 'Dark mode' : 'Light mode';
  }
  label();
  btn.addEventListener('click', function () {
    var light = document.body.classList.toggle('light');
    try { window.localStorage.setItem(KEY, light ? 'light' : 'dark'); } catch (e) {}
    label();
  });
})();
"""


def _null_bar(column: ColumnProfile) -> str:
    rate = max(0.0, min(1.0, column.null_rate))
    if rate == 0:
        return '<div class="bar"><i style="width:2%;background:var(--ok)"></i></div>'
    color = "var(--high)" if rate >= 0.5 else ("var(--medium)" if rate >= 0.2 else "var(--low)")
    width = max(4.0, rate * 100)
    return f'<div class="bar"><i style="width:{width:.0f}%;background:{color}"></i></div>'


def _detail_cell(column: ColumnProfile) -> str:
    parts: List[str] = []
    if column.kind in ("integer", "float"):
        if column.min_value is not None:
            parts.append(f"range {_esc(column.min_value)} to {_esc(column.max_value)}")
        if column.mean is not None:
            parts.append(f"mean {column.mean:,.4g}")
        if column.median is not None:
            parts.append(f"median {column.median:,.4g}")
        if column.outlier_count:
            parts.append(f"{column.outlier_count} outliers")
    elif column.kind == "date":
        if column.min_value:
            parts.append(f"{_esc(column.min_value)} to {_esc(column.max_value)}")
        if column.date_formats:
            parts.append(_esc(", ".join(column.date_formats)))
    elif column.kind == "empty":
        parts.append("no values")
    else:
        if column.min_length is not None and column.max_length is not None:
            if column.min_length == column.max_length:
                parts.append(f"length {column.min_length}")
            else:
                parts.append(f"length {column.min_length} to {column.max_length}")
        if column.whitespace_cells:
            parts.append(f"{column.whitespace_cells} padded")
    return "; ".join(parts)


def _top_values(column: ColumnProfile) -> str:
    if not column.top_values:
        return '<span class="muted">-</span>'
    items = [
        f'<span class="mono">{_esc(value)}</span> <span class="tops">x{count}</span>'
        for value, count in column.top_values
    ]
    return "<br>".join(items)


def _columns_table(analysis: Analysis) -> str:
    rows = []
    for column in analysis.profile.columns:
        rows.append(
            "<tr>"
            f'<td><span class="mono">{_esc(column.name or "(unnamed)")}</span></td>'
            f'<td><span class="badge type">{_esc(column.kind)}</span></td>'
            f'<td class="num">{column.nulls} <span class="tops">({column.null_rate * 100:.1f}%)</span>{_null_bar(column)}</td>'
            f'<td class="num">{column.distinct}</td>'
            f'<td>{_detail_cell(column)}</td>'
            f"<td>{_top_values(column)}</td>"
            "</tr>"
        )
    if not rows:
        return '<div class="empty-state">No columns found.</div>'
    return (
        '<div class="panel scroll"><table><thead><tr>'
        "<th>Column</th><th>Type</th><th>Empty</th><th>Unique</th><th>Range / length</th><th>Most common</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def _issues_panel(analysis: Analysis) -> str:
    if not analysis.issues:
        return '<div class="panel"><div class="empty-state">No findings. Every check passed.</div></div>'
    items = []
    for issue in analysis.issues:
        column = f'<div class="col">column <span class="mono">{_esc(issue.column)}</span></div>' if issue.column else ""
        items.append(
            '<div class="issue">'
            f'<div><span class="badge {_esc(issue.severity)}">{_esc(issue.severity)}</span></div>'
            '<div class="body">'
            f'<div class="title">{_esc(issue.title)}</div>'
            f'<div class="detail">{_esc(issue.detail)}</div>'
            f"{column}"
            "</div></div>"
        )
    return '<div class="panel">' + "".join(items) + "</div>"


def _sample_table(analysis: Analysis) -> str:
    header = analysis.header
    rows = analysis.sample_rows()
    if not header:
        return '<div class="panel"><div class="empty-state">No header row.</div></div>'
    head = "".join(f"<th>{_esc(name or '(unnamed)')}</th>" for name in header)
    body = []
    for row in rows:
        cells = "".join(f'<td class="cell mono">{_esc(value)}</td>' for value in row)
        body.append(f"<tr>{cells}</tr>")
    if not body:
        return '<div class="panel"><div class="empty-state">No data rows.</div></div>'
    return (
        '<div class="panel scroll"><table><thead><tr>'
        + head
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table></div>"
    )


def build_report(analysis: Analysis, generated_at: Optional[_dt.datetime] = None) -> str:
    """Render the full HTML report for one analysis."""
    profile = analysis.profile
    stamp = generated_at or _dt.datetime.now()
    counts = analysis.severity_counts
    color = grade_color(analysis.health)
    score = analysis.health

    cards = [
        ("Rows", f"{profile.rows:,}", "data rows"),
        ("Columns", f"{profile.column_count:,}", f"{profile.total_cells:,} cells"),
        ("Empty cells", f"{profile.null_rate * 100:.1f}%", f"{profile.null_cells:,} of {profile.total_cells:,}"),
        ("Duplicate rows", f"{profile.duplicate_rows:,}", "exact repeats"),
        ("Ragged rows", f"{profile.ragged_rows:,}", "wrong field count"),
        ("Findings", f"{len(analysis.issues):,}", f"{counts['high']} high / {counts['medium']} medium"),
    ]
    card_html = "".join(
        f'<div class="card"><div class="k">{_esc(title)}</div>'
        f'<div class="v">{_esc(value)}</div><div class="n">{_esc(note)}</div></div>'
        for title, value, note in cards
    )

    title = f"csvprofiler report - {analysis.source}"
    head = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        "<style>" + _CSS + "</style>\n</head>\n<body>\n"
    )

    body = (
        '<div class="wrap">'
        '<div class="topbar">'
        '<div class="brand"><div class="logo">C</div>'
        '<div><div class="brand-name">Codifyre AI</div>'
        '<div class="brand-sub">csvprofiler ' + _esc(__version__) + "</div></div></div>"
        '<div class="spacer"></div>'
        '<button class="toggle" id="theme-toggle" type="button">Light mode</button>'
        "</div>"
        f"<h1>{_esc(analysis.source)}</h1>"
        f'<p class="sub">{profile.rows:,} rows &middot; {profile.column_count:,} columns &middot; '
        f"generated {_esc(stamp.strftime('%Y-%m-%d %H:%M'))}</p>"
        '<div class="hero">'
        f'<div class="score" style="background:conic-gradient({color} {score * 3.6:.1f}deg, var(--panel-2) 0);">'
        '<div class="score-inner">'
        f'<div class="score-num" style="color:{color}">{score}</div>'
        '<div class="score-label">health</div></div></div>'
        '<div class="hero-body"><h2>Data quality</h2>'
        f'<div class="grade" style="margin-bottom:10px">Grade: <b style="color:{color}">{_esc(analysis.grade)}</b> '
        "&middot; the score starts at 100 and loses 10 per high, 5 per medium and 2 per low finding</div>"
        '<div class="chips">'
        f'<div class="chip"><span class="dot" style="background:var(--high)"></span><b>{counts["high"]}</b> high</div>'
        f'<div class="chip"><span class="dot" style="background:var(--medium)"></span><b>{counts["medium"]}</b> medium</div>'
        f'<div class="chip"><span class="dot" style="background:var(--low)"></span><b>{counts["low"]}</b> low</div>'
        f'<div class="chip"><span class="dot" style="background:var(--ok)"></span>encoding <b>{_esc(profile.encoding)}</b></div>'
        "</div></div></div>"
        f'<div class="grid">{card_html}</div>'
        f'<section><h2>Findings<span class="count">{len(analysis.issues)} total</span></h2>{_issues_panel(analysis)}</section>'
        f"<section><h2>Columns<span class=\"count\">{profile.column_count}</span></h2>{_columns_table(analysis)}</section>"
        f'<section><h2>First rows<span class="count">up to {analysis.sample_size}</span></h2>{_sample_table(analysis)}</section>'
        "<footer>Built by Codifyre AI &middot; csvprofiler "
        + _esc(__version__)
        + " &middot; MIT licensed &middot; report is self-contained, safe to email or archive.</footer>"
        "</div>"
    )

    return head + body + "\n<script>" + _JS + "</script>\n</body>\n</html>\n"
