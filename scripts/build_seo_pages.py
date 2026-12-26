#!/usr/bin/env python3
"""
NetaWorth Static SEO Page & Sitemap Generator.

Reads netaworth-all-india.json and generates lightweight, zero-JS-required,
crawlable static HTML pages + XML sitemaps for:
  - All 4,857 sitting MPs & MLAs: /rep/<id>/index.html
  - All 36 States & UTs:          /state/<state-slug>/index.html
  - States & UTs directory hub:   /states/index.html
  - robots.txt + chunked sitemap.xml index

Usage:
  python3 scripts/build_seo_pages.py
  python3 scripts/build_seo_pages.py --base-url https://netaworth.in --ga-id G-XXXXXXXXXX --adsense-id ca-pub-XXXXXXXXXXXXXXXX
"""

import argparse
import datetime
import html
import json
import math
import re
import shutil
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def esc(val) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def fmt_inr_compact(val: int | float) -> str:
    sign = "-" if val < 0 else ""
    a = abs(val)
    if a >= 1e7:
        return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sign}₹{a / 1e5:.2f} L"
    if a >= 1e3:
        return f"{sign}₹{a / 1e3:.1f} K"
    return f"{sign}₹{round(a)}"


def fmt_inr_full(val: int | float) -> str:
    sign = "-" if val < 0 else ""
    n = round(abs(val))
    s = str(n)
    if len(s) <= 3:
        return f"{sign}₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while len(rest) > 2:
        parts.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.append(rest)
    parts.reverse()
    return f"{sign}₹{','.join(parts)},{last3}"


def fmt_pct(pct) -> str:
    if pct is None or not math.isfinite(pct):
        return "—"
    return f"{'+' if pct > 0 else ''}{pct:.1f}%"


def build_eci_lookup_url(neta: dict, filing: dict | None = None) -> str:
    parts = ["site:affidavit.eci.gov.in", f'"{neta["name"]}"']
    const = (filing.get("constituency") if filing else None) or neta["constituency"]
    if const:
        parts.append(f'"{const}"')
    if filing and filing.get("year"):
        parts.append(str(filing["year"]))
    return "https://www.google.com/search?q=" + urllib.parse.quote(" ".join(parts))


def compute_stats(neta: dict) -> dict:
    filings = sorted(neta["filings"], key=lambda f: f["year"])
    first = filings[0]
    latest = filings[-1]
    prev = filings[-2] if len(filings) > 1 else None
    first_nw = first["assets"] - first["liabilities"]
    latest_nw = latest["assets"] - latest["liabilities"]
    overall_diff = latest_nw - first_nw
    overall_pct = (overall_diff / abs(first_nw)) * 100.0 if (len(filings) > 1 and first_nw != 0) else None
    span = max(1, latest["year"] - first["year"])
    cagr = (
        ((latest_nw / first_nw) ** (1.0 / span) - 1.0) * 100.0
        if (len(filings) > 1 and first_nw > 0 and latest_nw > 0 and latest["year"] > first["year"])
        else None
    )
    return {
        "sorted": filings,
        "first": first,
        "latest": latest,
        "prev": prev,
        "first_nw": first_nw,
        "latest_nw": latest_nw,
        "overall_diff": overall_diff,
        "overall_pct": overall_pct,
        "cagr": cagr,
    }


def render_static_svg_chart(neta: dict, stats: dict) -> str:
    """Server-rendered crisp SVG net worth trajectory chart (zero JS required)."""
    filings = stats["sorted"]
    if len(filings) < 2:
        return ""
    W, H = 720, 250
    pad_l, pad_r, pad_t, pad_b = 76, 32, 32, 42
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_t - pad_b

    years = [f["year"] for f in filings]
    min_y_yr, max_y_yr = min(years), max(years)
    yr_span = max(1, max_y_yr - min_y_yr)
    vals = [f["assets"] - f["liabilities"] for f in filings]
    min_v = min(0, min(vals))
    max_v = max(vals) * 1.15 or 1
    v_span = (max_v - min_v) or 1

    def x_of(yr):
        return pad_l + ((yr - min_y_yr) / yr_span) * plot_w

    def y_of(v):
        return pad_t + plot_h - ((v - min_v) / v_span) * plot_h

    parts = [
        f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Declared net worth trajectory of {esc(neta["name"])}">'
    ]
    # Horizontal gridlines
    for i in range(5):
        v = min_v + (v_span * i) / 4.0
        y = y_of(v)
        dash = "" if i == 0 else ' stroke-dasharray="3 4"'
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{W - pad_r}" y2="{y:.1f}" stroke="var(--border)" stroke-width="1"{dash} />'
        )
        parts.append(
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" fill="var(--muted)" font-size="11">{esc(fmt_inr_compact(v))}</text>'
        )

    # Milestone dotted line(s) for Became MLA / MP
    milestones = []
    if neta.get("firstMlaYear") and min_y_yr <= neta["firstMlaYear"] <= max_y_yr:
        milestones.append((neta["firstMlaYear"], f'Became MLA ({neta["firstMlaYear"]})'))
    if (
        neta.get("firstMpYear")
        and min_y_yr <= neta["firstMpYear"] <= max_y_yr
        and neta["firstMpYear"] != neta.get("firstMlaYear")
    ):
        milestones.append((neta["firstMpYear"], f'Became MP ({neta["firstMpYear"]})'))
    for idx, (myr, lbl) in enumerate(milestones):
        mx = x_of(myr)
        anchor = "end" if mx > W - 150 else ("start" if mx < pad_l + 110 else "middle")
        dx = -5 if anchor == "end" else (5 if anchor == "start" else 0)
        parts.append(
            f'<line x1="{mx:.1f}" y1="{pad_t - 6}" x2="{mx:.1f}" y2="{pad_t + plot_h}" stroke="var(--warning)" stroke-width="1.5" stroke-dasharray="4 3" />'
        )
        parts.append(
            f'<text x="{mx + dx:.1f}" y="{pad_t - 10 - idx * 13}" text-anchor="{anchor}" fill="var(--warning)" font-size="11" font-weight="600">{esc(lbl)}</text>'
        )

    # Line segments (blue growth, red dip)
    for i in range(1, len(filings)):
        x0, y0 = x_of(filings[i - 1]["year"]), y_of(vals[i - 1])
        x1, y1 = x_of(filings[i]["year"]), y_of(vals[i])
        col = "var(--error)" if vals[i] < vals[i - 1] else "var(--primary)"
        parts.append(
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-width="2.8" stroke-linecap="round" />'
        )

    # Points + labels
    for i, f in enumerate(filings):
        cx, cy = x_of(f["year"]), y_of(vals[i])
        is_dip = i > 0 and vals[i] < vals[i - 1]
        col = "var(--error)" if is_dip else "var(--primary)"
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="var(--card)" stroke="{col}" stroke-width="2.4" />')
        parts.append(
            f'<text x="{cx:.1f}" y="{cy - 10:.1f}" text-anchor="middle" fill="{col}" font-size="11" font-weight="600">{esc(fmt_inr_compact(vals[i]))}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{H - 18}" text-anchor="middle" fill="var(--text)" font-size="11" font-weight="600">{f["year"]}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{H - 4}" text-anchor="middle" fill="var(--muted)" font-size="10">{esc(f["role"])}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def tracking_tags(ga_id: str, adsense_id: str) -> str:
    chunks = []
    if ga_id:
        chunks.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={esc(ga_id)}"></script>\n'
            f'<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}'
            f'gtag("js",new Date());gtag("config","{esc(ga_id)}");</script>'
        )
    if adsense_id:
        chunks.append(
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={esc(adsense_id)}" crossorigin="anonymous"></script>'
        )
    return "\n  ".join(chunks)


def render_rep_page(
    neta: dict,
    peers: list[dict],
    base_url: str,
    state_slug: str,
    extra_head: str,
) -> str:
    stats = compute_stats(neta)
    latest = stats["latest"]
    first = stats["first"]
    filings = stats["sorted"]
    is_multi = len(filings) > 1
    nw_compact = fmt_inr_compact(stats["latest_nw"])
    assets_compact = fmt_inr_compact(latest["assets"])
    liab_compact = fmt_inr_compact(latest["liabilities"]) if latest["liabilities"] > 0 else "Nil"

    canonical = f'{base_url}/rep/{neta["id"]}/'
    title = f'{neta["name"]} Net Worth ({latest["year"]}): {nw_compact} — {neta["constituency"]} {neta["houseLabel"]} | NetaWorth'
    if is_multi and stats["overall_pct"] is not None:
        desc = (
            f'{neta["name"]} ({neta["party"]}), {neta["houseLabel"]} representative for {neta["constituency"]}, '
            f'{neta["state"]}, declared a net worth of {nw_compact} ({assets_compact} assets, {liab_compact} liabilities) '
            f'in {latest["year"]} — {fmt_pct(stats["overall_pct"])} across {len(filings)} ECI Form 26 affidavits ({first["year"]}–{latest["year"]}).'
        )
    else:
        desc = (
            f'{neta["name"]} ({neta["party"]}), {neta["houseLabel"]} representative for {neta["constituency"]}, '
            f'{neta["state"]}, declared a net worth of {nw_compact} ({assets_compact} total assets, {liab_compact} liabilities) '
            f'in the {latest["year"]} ECI Form 26 election affidavit.'
        )

    # Factual narrative paragraph (unique per rep — strong SEO + AdSense editorial value)
    age_phrase = f' aged {neta["age"]},' if neta.get("age") else ""
    edu_phrase = f' with declared educational qualification "{neta["education"]}"' if neta.get("education") and neta["education"] != "Not Given" else ""
    if is_multi:
        direction = "grew" if stats["overall_diff"] >= 0 else "reduced"
        change_sentence = (
            f'Across {len(filings)} digitized ECI affidavits from {first["year"]} to {latest["year"]}, '
            f'declared net worth {direction} by {fmt_inr_compact(abs(stats["overall_diff"]))} '
            f'({fmt_pct(stats["overall_pct"])}) from {fmt_inr_compact(stats["first_nw"])} in {first["year"]} to {nw_compact} in {latest["year"]}.'
        )
    else:
        change_sentence = (
            f'This profile records their baseline {latest["year"]} ECI Form 26 filing ({latest["election"]}). '
            f'Multi-cycle growth charts appear automatically when subsequent election affidavits are filed.'
        )
    prose_summary = (
        f'{neta["name"]},{age_phrase} represents {neta["constituency"]} ({neta["state"]}) in the {neta["houseLabel"]} '
        f'as a member of {neta["party"]}{edu_phrase}. First elected in {neta["firstElectedYear"]} ({neta["firstRole"]}), '
        f'their latest {latest["year"]} ECI Form 26 affidavit declares {assets_compact} ({fmt_inr_full(latest["assets"])}) in total assets '
        f'and {liab_compact} in liabilities, resulting in a declared net worth of {nw_compact} ({fmt_inr_full(stats["latest_nw"])}). '
        f'{change_sentence}'
    )

    # JSON-LD structured data (Person + BreadcrumbList + FAQPage)
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
                    {"@type": "ListItem", "position": 2, "name": "States & UTs", "item": f"{base_url}/states/"},
                    {"@type": "ListItem", "position": 3, "name": neta["state"], "item": f"{base_url}/state/{state_slug}/"},
                    {"@type": "ListItem", "position": 4, "name": neta["name"], "item": canonical},
                ],
            },
            {
                "@type": "Person",
                "name": neta["name"],
                "jobTitle": f'{neta["house"]} — {neta["houseLabel"]} ({neta["constituency"]})',
                "affiliation": {"@type": "PoliticalParty", "name": neta["party"]},
                "url": canonical,
                "description": desc,
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f'What is {neta["name"]}\'s latest declared net worth?',
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": f'According to the {latest["year"]} ECI Form 26 affidavit, {neta["name"]} declared a net worth of {nw_compact} ({fmt_inr_full(stats["latest_nw"])}), comprising {assets_compact} in assets and {liab_compact} in liabilities.',
                        },
                    },
                    {
                        "@type": "Question",
                        "name": f'Which constituency and party does {neta["name"]} represent?',
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": f'{neta["name"]} represents {neta["constituency"]} in {neta["state"]} ({neta["houseLabel"]}) for {neta["party"]}.',
                        },
                    },
                    {
                        "@type": "Question",
                        "name": f'When did {neta["name"]} first become an MP or MLA?',
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": f'Recorded first election milestone: {neta["firstElectedYear"]} as {neta["firstRole"]}.',
                        },
                    },
                ],
            },
        ],
    }
    ld_json = json.dumps(ld, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")

    # Filings table rows (newest first)
    rows_html = []
    asc_nws = [f["assets"] - f["liabilities"] for f in filings]
    for idx in range(len(filings) - 1, -1, -1):
        f = filings[idx]
        nw = asc_nws[idx]
        if idx > 0:
            diff = nw - asc_nws[idx - 1]
            prev_nw = asc_nws[idx - 1]
            pct = (diff / abs(prev_nw)) * 100.0 if prev_nw != 0 else None
            cls = "neg" if diff < 0 else "pos"
            arrow = "▼" if diff < 0 else "▲"
            change_html = f'<span class="{cls}"><strong>{arrow} {esc(fmt_pct(pct))}</strong><br><span class="small muted">{"+" if diff >= 0 else ""}{esc(fmt_inr_compact(diff))} vs {filings[idx - 1]["year"]}</span></span>'
        else:
            change_html = '<span class="muted small">Baseline filing</span>'

        src_links = []
        src_url = f.get("sourceUrl", "")
        if src_url:
            lbl = "ADR Report ↗" if "adrindia.org" in src_url else "Form 26 ↗"
            src_links.append(f'<a href="{esc(src_url)}" target="_blank" rel="noopener noreferrer">{lbl}</a>')
        if f["year"] >= 2019:
            src_links.append(f'<a href="{esc(build_eci_lookup_url(neta, f))}" target="_blank" rel="noopener noreferrer">ECI ↗</a>')
        if not src_links:
            src_links.append(
                f'<a href="https://www.myneta.info/search_myneta.php?q={urllib.parse.quote(neta["name"])}" target="_blank" rel="noopener noreferrer">Archive ↗</a>'
            )

        rows_html.append(
            f"<tr>"
            f'<td><strong>{f["year"]}</strong><br><span class="small muted">{esc(f["election"])}</span></td>'
            f'<td>{esc(f["constituency"])}<br><span class="small muted">{esc(f["role"])}</span></td>'
            f'<td class="num" title="{esc(fmt_inr_full(f["assets"]))}">{esc(fmt_inr_compact(f["assets"]))}</td>'
            f'<td class="num" title="{esc(fmt_inr_full(f["liabilities"]))}">{esc(fmt_inr_compact(f["liabilities"])) if f["liabilities"] > 0 else "Nil"}</td>'
            f'<td class="num" title="{esc(fmt_inr_full(nw))}"><strong>{esc(fmt_inr_compact(nw))}</strong></td>'
            f'<td class="num">{change_html}</td>'
            f'<td class="num">{" · ".join(src_links)}</td>'
            f"</tr>"
        )

    svg_chart = render_static_svg_chart(neta, stats)
    chart_section = (
        f'<section class="card"><h2>Net Worth Growth &amp; Reduction Graph ({first["year"]}–{latest["year"]})</h2>'
        f'<div class="chart-box">{svg_chart}</div>'
        f'<p class="small muted" style="margin-top:8px;">Blue segments indicate growth, red segments indicate reduction, and dotted amber lines mark the year they first became an MLA/MP.</p></section>'
        if svg_chart
        else ""
    )

    latest_src = latest.get("sourceUrl") or f'https://www.myneta.info/search_myneta.php?q={urllib.parse.quote(neta["name"])}'
    eci_url = build_eci_lookup_url(neta, latest if latest["year"] >= 2019 else None)

    peers_html = "".join(
        f'<a class="link-card" href="../{esc(p["id"])}/"><strong>{esc(p["name"])}</strong>'
        f'<span>{esc(p["constituency"])} · {esc(p["party"])} · {esc(fmt_inr_compact(p["filings"][-1]["assets"] - p["filings"][-1]["liabilities"]))}</span></a>'
        for p in peers
    )

    overall_cls = "pos" if stats["overall_diff"] >= 0 else "neg"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(canonical)}" />
  <meta property="og:type" content="profile" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(canonical)}" />
  <meta name="twitter:card" content="summary" />
  <meta name="twitter:title" content="{esc(title)}" />
  <meta name="twitter:description" content="{esc(desc)}" />
  <link rel="stylesheet" href="../../seo.css" />
  <script type="application/ld+json">{ld_json}</script>
  {extra_head}
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <a class="brand" href="../../"><span class="brand-badge">NW</span><span>NetaWorth</span></a>
      <nav class="nav-links" aria-label="Main navigation">
        <a href="../../">Interactive Directory</a>
        <a href="../../states/">All States &amp; UTs</a>
        <a href="../../state/{esc(state_slug)}/">{esc(neta["state"])}</a>
        <a href="../../about.html">About</a>
        <a href="../../privacy.html">Privacy</a>
      </nav>
    </header>

    <div class="breadcrumb">
      <a href="../../">Home</a> <span>/</span>
      <a href="../../states/">States &amp; UTs</a> <span>/</span>
      <a href="../../state/{esc(state_slug)}/">{esc(neta["state"])}</a> <span>/</span>
      <span>{esc(neta["name"])}</span>
    </div>

    <section class="card">
      <div class="hero-flex">
        <div>
          <h1>{esc(neta["name"])} Net Worth ({latest["year"]})</h1>
          <div class="badges">
            <span class="badge primary">{esc(neta["party"])}</span>
            <span class="badge">{esc(neta["house"])} · {esc(neta["houseLabel"])}</span>
            <span class="badge">{esc(neta["constituency"])}, {esc(neta["state"])}</span>
            {f'<span class="badge">Age {neta["age"]}</span>' if neta.get("age") else ""}
            <span class="badge">First Elected: {neta["firstElectedYear"]}</span>
          </div>
          <p class="small muted">Education: <strong>{esc(neta.get("education") or "Not Given")}</strong> · Criminal Cases Declared: <strong>{neta.get("criminalCases", 0)}</strong> · First Role: <strong>{esc(neta["firstRole"])}</strong></p>
          <div class="btn-row">
            <a class="btn primary" href="../../?rep={esc(neta["id"])}">Open Interactive Chart &amp; Compare →</a>
            <a class="btn" href="{esc(latest_src)}" target="_blank" rel="noopener noreferrer">Official Affidavit Source ↗</a>
            <a class="btn" href="{esc(eci_url)}" target="_blank" rel="noopener noreferrer">Find on ECI Portal ↗</a>
          </div>
        </div>
        <div class="worth-box">
          <div class="kpi-label">Last Filed Net Worth ({latest["year"]})</div>
          <div class="worth-val">{esc(nw_compact)}</div>
          <div class="small muted">{esc(fmt_inr_full(stats["latest_nw"]))}</div>
        </div>
      </div>
    </section>

    <section class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Gross Assets ({latest["year"]})</div><div class="kpi-num">{esc(assets_compact)}</div></div>
      <div class="kpi"><div class="kpi-label">Liabilities ({latest["year"]})</div><div class="kpi-num {("neg" if latest["liabilities"] > 0 else "muted")}">{esc(liab_compact)}</div></div>
      <div class="kpi"><div class="kpi-label">Overall Change ({first["year"]}–{latest["year"]})</div><div class="kpi-num {overall_cls if is_multi else "muted"}">{esc(fmt_pct(stats["overall_pct"])) if is_multi else "Single Filing"}</div></div>
      <div class="kpi"><div class="kpi-label">Annualized Rate (CAGR)</div><div class="kpi-num">{esc(fmt_pct(stats["cagr"]) + "/yr") if stats["cagr"] is not None else "—"}</div></div>
    </section>

    <section class="card">
      <h2>Affidavit Summary</h2>
      <p>{esc(prose_summary)}</p>
    </section>

    {chart_section}

    <section class="card">
      <h2>All ECI Form 26 Election Affidavits ({len(filings)})</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Year &amp; Election</th>
              <th>Constituency &amp; Role</th>
              <th class="num">Gross Assets</th>
              <th class="num">Liabilities</th>
              <th class="num">Net Worth</th>
              <th class="num">Cycle Change</th>
              <th class="num">Source / ECI</th>
            </tr>
          </thead>
          <tbody>
            {"".join(rows_html)}
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <h2>Other Sitting MPs &amp; MLAs in {esc(neta["state"])}</h2>
      <div class="link-grid">{peers_html}</div>
      <p style="margin-top:12px;"><a href="../../state/{esc(state_slug)}/">View all sitting MPs &amp; MLAs in {esc(neta["state"])} →</a></p>
    </section>

    <footer class="footer">
      <span>Source: Public ECI Form 26 Election Affidavits via ADR / MyNeta.info. Strictly read-only civic reference.</span>
      <div class="footer-links">
        <a href="../../">Directory</a>
        <a href="../../states/">States &amp; UTs</a>
        <a href="../../about.html">About &amp; Methodology</a>
        <a href="../../privacy.html">Privacy Policy</a>
        <a href="../../disclaimer.html">Disclaimer</a>
      </div>
    </footer>
  </div>
</body>
</html>
"""


def render_state_page(
    state_name: str,
    state_slug: str,
    reps: list[dict],
    base_url: str,
    extra_head: str,
) -> str:
    reps_sorted = sorted(reps, key=lambda r: r["filings"][-1]["assets"] - r["filings"][-1]["liabilities"], reverse=True)
    ls_cnt = sum(1 for r in reps_sorted if r["houseLabel"] == "Lok Sabha")
    rs_cnt = sum(1 for r in reps_sorted if r["houseLabel"] == "Rajya Sabha")
    mla_cnt = sum(1 for r in reps_sorted if r["house"] == "MLA")
    nws = sorted(r["filings"][-1]["assets"] - r["filings"][-1]["liabilities"] for r in reps_sorted)
    total_nw = sum(nws)
    med_nw = nws[len(nws) // 2] if nws else 0
    multi_cnt = sum(1 for r in reps_sorted if len(r["filings"]) >= 2)

    canonical = f"{base_url}/state/{state_slug}/"
    title = f"{state_name} MP & MLA Net Worth List ({len(reps_sorted)} Representatives) | NetaWorth"
    desc = (
        f"Complete list of {len(reps_sorted)} sitting MPs and MLAs in {state_name} ({ls_cnt} Lok Sabha MPs, "
        f"{rs_cnt} Rajya Sabha MPs, {mla_cnt} MLAs) with declared ECI Form 26 net worth, liabilities, and multi-election growth."
    )

    rows = []
    for i, r in enumerate(reps_sorted, 1):
        latest = r["filings"][-1]
        nw = latest["assets"] - latest["liabilities"]
        rows.append(
            f"<tr>"
            f'<td class="num muted">{i}</td>'
            f'<td><a href="../../rep/{esc(r["id"])}/"><strong>{esc(r["name"])}</strong></a><br><span class="small muted">{esc(r["party"])} · {len(r["filings"])} {"filing" if len(r["filings"]) == 1 else "filings"}</span></td>'
            f'<td>{esc(r["constituency"])}<br><span class="small muted">{esc(r["houseLabel"])}</span></td>'
            f'<td class="num">{r["firstElectedYear"]}</td>'
            f'<td class="num">{esc(fmt_inr_compact(latest["assets"]))}</td>'
            f'<td class="num">{esc(fmt_inr_compact(latest["liabilities"])) if latest["liabilities"] > 0 else "Nil"}</td>'
            f'<td class="num"><strong>{esc(fmt_inr_compact(nw))}</strong></td>'
            f"</tr>"
        )

    ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
            {"@type": "ListItem", "position": 2, "name": "States & UTs", "item": f"{base_url}/states/"},
            {"@type": "ListItem", "position": 3, "name": state_name, "item": canonical},
        ],
    }
    ld_json = json.dumps(ld, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(canonical)}" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(desc)}" />
  <meta property="og:url" content="{esc(canonical)}" />
  <link rel="stylesheet" href="../../seo.css" />
  <script type="application/ld+json">{ld_json}</script>
  {extra_head}
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <a class="brand" href="../../"><span class="brand-badge">NW</span><span>NetaWorth</span></a>
      <nav class="nav-links" aria-label="Main navigation">
        <a href="../../">Interactive Directory</a>
        <a href="../../states/" class="active">All States &amp; UTs</a>
        <a href="../../about.html">About</a>
        <a href="../../privacy.html">Privacy</a>
      </nav>
    </header>

    <div class="breadcrumb">
      <a href="../../">Home</a> <span>/</span>
      <a href="../../states/">States &amp; UTs</a> <span>/</span>
      <span>{esc(state_name)}</span>
    </div>

    <section class="card">
      <h1>{esc(state_name)} — Sitting MPs &amp; MLAs Net Worth</h1>
      <p>{esc(desc)} Click any representative to view their complete filing history, net worth trajectory graph, and official ECI Form 26 verification links.</p>
      <div class="btn-row">
        <a class="btn primary" href="../../?state={urllib.parse.quote(state_name)}">Filter {esc(state_name)} in Interactive App →</a>
      </div>
    </section>

    <section class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Representatives</div><div class="kpi-num">{len(reps_sorted)}</div><div class="small muted">{ls_cnt} LS · {rs_cnt} RS · {mla_cnt} MLAs</div></div>
      <div class="kpi"><div class="kpi-label">Combined Net Worth</div><div class="kpi-num">{esc(fmt_inr_compact(total_nw))}</div></div>
      <div class="kpi"><div class="kpi-label">Median Net Worth</div><div class="kpi-num">{esc(fmt_inr_compact(med_nw))}</div></div>
      <div class="kpi"><div class="kpi-label">Multi-Filing Histories</div><div class="kpi-num">{multi_cnt}</div></div>
    </section>

    <section class="card">
      <h2>All {len(reps_sorted)} Representatives in {esc(state_name)} (Ranked by Last Filed Net Worth)</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th class="num">#</th>
              <th>Representative</th>
              <th>Constituency &amp; House</th>
              <th class="num">First Elected</th>
              <th class="num">Gross Assets</th>
              <th class="num">Liabilities</th>
              <th class="num">Net Worth</th>
            </tr>
          </thead>
          <tbody>
            {"".join(rows)}
          </tbody>
        </table>
      </div>
    </section>

    <footer class="footer">
      <span>Source: Public ECI Form 26 Election Affidavits via ADR / MyNeta.info.</span>
      <div class="footer-links">
        <a href="../../">Directory</a>
        <a href="../../states/">All States &amp; UTs</a>
        <a href="../../about.html">About &amp; Sources</a>
        <a href="../../privacy.html">Privacy Policy</a>
        <a href="../../disclaimer.html">Disclaimer</a>
      </div>
    </footer>
  </div>
</body>
</html>
"""


def render_states_hub(by_state: dict[str, list[dict]], base_url: str, extra_head: str) -> str:
    canonical = f"{base_url}/states/"
    total_reps = sum(len(v) for v in by_state.values())
    title = f"All 36 States & Union Territories — Indian MP & MLA Net Worth Directory | NetaWorth"
    desc = f"Browse declared ECI Form 26 net worth profiles for {total_reps:,} sitting MPs and MLAs across all 28 States and 8 Union Territories of India."
    cards = []
    for st in sorted(by_state.keys()):
        reps = by_state[st]
        st_slug = slugify(st)
        ls_c = sum(1 for r in reps if r["houseLabel"] == "Lok Sabha")
        rs_c = sum(1 for r in reps if r["houseLabel"] == "Rajya Sabha")
        mla_c = sum(1 for r in reps if r["house"] == "MLA")
        cards.append(
            f'<a class="link-card" href="../state/{esc(st_slug)}/">'
            f"<strong>{esc(st)} ({len(reps)})</strong>"
            f"<span>{ls_c} Lok Sabha · {rs_c} Rajya Sabha · {mla_c} MLAs</span></a>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}" />
  <link rel="canonical" href="{esc(canonical)}" />
  <link rel="stylesheet" href="../seo.css" />
  {extra_head}
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <a class="brand" href="../"><span class="brand-badge">NW</span><span>NetaWorth</span></a>
      <nav class="nav-links" aria-label="Main navigation">
        <a href="../">Interactive Directory</a>
        <a href="./" class="active">All States &amp; UTs</a>
        <a href="../about.html">About &amp; Sources</a>
        <a href="../privacy.html">Privacy Policy</a>
        <a href="../disclaimer.html">Disclaimer</a>
      </nav>
    </header>

    <div class="breadcrumb"><a href="../">Home</a> <span>/</span> <span>States &amp; UTs</span></div>

    <section class="card">
      <h1>Browse All 36 States &amp; Union Territories</h1>
      <p>Explore complete sitting Lok Sabha MP, Rajya Sabha MP, and State Assembly MLA ECI Form 26 net worth records across India ({total_reps:,} representatives).</p>
      <div class="link-grid">{"".join(cards)}</div>
    </section>

    <footer class="footer">
      <span>Source: Public ECI Form 26 Election Affidavits via ADR / MyNeta.info.</span>
      <div class="footer-links">
        <a href="../">Directory</a>
        <a href="../about.html">About &amp; Sources</a>
        <a href="../privacy.html">Privacy Policy</a>
        <a href="../disclaimer.html">Disclaimer</a>
      </div>
    </footer>
  </div>
</body>
</html>
"""


def write_xml_urlset(path: Path, urls: list[tuple[str, str, str]], lastmod: str) -> None:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, changefreq, priority in urls:
        lines.append(
            f"  <url><loc>{esc(loc)}</loc><lastmod>{lastmod}</lastmod>"
            f"<changefreq>{changefreq}</changefreq><priority>{priority}</priority></url>"
        )
    lines.append("</urlset>\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Build static SEO pages & XML sitemaps for NetaWorth.")
    parser.add_argument("--base-url", default="https://netaworth.in", help="Canonical site origin without trailing slash.")
    parser.add_argument("--ga-id", default="", help="Optional GA4 Measurement ID (e.g. G-XXXXXXXXXX).")
    parser.add_argument("--adsense-id", default="", help="Optional Google AdSense Publisher ID (e.g. ca-pub-XXXX).")
    args = parser.parse_args()

    t0 = time.time()
    base_url = args.base_url.rstrip("/")
    extra_head = tracking_tags(args.ga_id.strip(), args.adsense_id.strip())
    lastmod = datetime.date.today().isoformat()

    data_path = BASE_DIR / "netaworth-all-india.json"
    reps = json.loads(data_path.read_text(encoding="utf-8"))

    by_state: dict[str, list[dict]] = defaultdict(list)
    for r in reps:
        by_state[r["state"]].append(r)

    # Clean old generated directories so stale IDs never linger
    for folder_name in ("rep", "state", "states"):
        target = BASE_DIR / folder_name
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True, exist_ok=True)

    # Remove old chunked sitemaps
    for old_sm in BASE_DIR.glob("sitemap*.xml"):
        old_sm.unlink()

    # 1. Generate States Hub
    (BASE_DIR / "states" / "index.html").write_text(
        render_states_hub(by_state, base_url, extra_head), encoding="utf-8"
    )

    # 2. Generate 36 State & UT Pages
    state_urls = []
    for st, st_reps in sorted(by_state.items()):
        st_slug = slugify(st)
        st_dir = BASE_DIR / "state" / st_slug
        st_dir.mkdir(parents=True, exist_ok=True)
        (st_dir / "index.html").write_text(
            render_state_page(st, st_slug, st_reps, base_url, extra_head), encoding="utf-8"
        )
        state_urls.append((f"{base_url}/state/{st_slug}/", "monthly", "0.8"))

    # 3. Generate all 4,857 Representative Profile Pages
    rep_urls = []
    for st, st_reps in by_state.items():
        st_slug = slugify(st)
        # Pre-sort state reps by latest net worth for rich peer links
        st_sorted = sorted(
            st_reps,
            key=lambda x: (len(x["filings"]), x["filings"][-1]["assets"] - x["filings"][-1]["liabilities"]),
            reverse=True,
        )
        for r in st_reps:
            peers = [p for p in st_sorted if p["id"] != r["id"]][:8]
            r_dir = BASE_DIR / "rep" / r["id"]
            r_dir.mkdir(parents=True, exist_ok=True)
            (r_dir / "index.html").write_text(
                render_rep_page(r, peers, base_url, st_slug, extra_head), encoding="utf-8"
            )
            rep_urls.append((f'{base_url}/rep/{r["id"]}/', "monthly", "0.7"))

    # 4. Write Sitemaps (sitemap.xml index + core + states + chunked rep sitemaps of 1,000 URLs each)
    sitemap_files = []
    core_urls = [
        (f"{base_url}/", "weekly", "1.0"),
        (f"{base_url}/states/", "monthly", "0.9"),
        (f"{base_url}/about.html", "yearly", "0.5"),
        (f"{base_url}/privacy.html", "yearly", "0.3"),
        (f"{base_url}/disclaimer.html", "yearly", "0.3"),
    ]
    write_xml_urlset(BASE_DIR / "sitemap-core.xml", core_urls, lastmod)
    sitemap_files.append("sitemap-core.xml")

    write_xml_urlset(BASE_DIR / "sitemap-states.xml", state_urls, lastmod)
    sitemap_files.append("sitemap-states.xml")

    chunk_size = 1000
    for idx in range(0, len(rep_urls), chunk_size):
        chunk_num = idx // chunk_size + 1
        fname = f"sitemap-reps-{chunk_num}.xml"
        write_xml_urlset(BASE_DIR / fname, rep_urls[idx : idx + chunk_size], lastmod)
        sitemap_files.append(fname)

    index_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for sf in sitemap_files:
        index_lines.append(f"  <sitemap><loc>{esc(base_url)}/{sf}</loc><lastmod>{lastmod}</lastmod></sitemap>")
    index_lines.append("</sitemapindex>\n")
    (BASE_DIR / "sitemap.xml").write_text("\n".join(index_lines), encoding="utf-8")

    # 5. Write robots.txt
    robots = (
        "User-agent: *\n"
        "Allow: /\n\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    (BASE_DIR / "robots.txt").write_text(robots, encoding="utf-8")

    elapsed = time.time() - t0
    print(f"=== SEO STATIC BUILD COMPLETE ({elapsed:.2f}s) ===")
    print(f"Representative pages : {len(rep_urls):,} (/rep/<id>/index.html)")
    print(f"State & UT pages     : {len(state_urls):,} (/state/<slug>/index.html + /states/index.html)")
    print(f"XML Sitemaps         : {len(sitemap_files) + 1} files (sitemap.xml -> {', '.join(sitemap_files)})")
    print(f"Base URL             : {base_url}")


if __name__ == "__main__":
    main()
