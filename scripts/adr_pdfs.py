#!/usr/bin/env python3
"""
Official ADR (Association for Democratic Reforms) Published PDF Report Parser.

Downloads (with local caching) and parses official public voter-awareness PDF
reports published by ADR (https://adrindia.org) sourced from ECI Form 26
affidavits:
  1. Lok Sabha 2024 Winning Candidates (all 543 MPs + 214 re-elected 2019->2024 comparison)
  2. Sitting Rajya Sabha MPs — November 2026 (all 230 analysed Rajya Sabha MPs)
  3. Sitting MLAs across 28 State Assemblies & 3 UTs — December 2026 (all 4,084 analysed MLAs)
"""

import bisect
import os
import re
import urllib.request
from pathlib import Path

import pymupdf

USER_AGENT = "Mozilla/5.0 (compatible; NetaWorthCivicResearch/1.0)"

ADR_REPORTS = {
    "ls2024": (
        "https://adrindia.org/sites/default/files/"
        "Lok_Sabha_Elections_2024_Criminal_and_Financial_background_details_of_Winning_Candidates_Finalver_English%20%281%29.pdf"
    ),
    "rs2026": (
        "https://adrindia.org/sites/default/files/"
        "Analysis_of_Criminal_Background_Financial_Education_Gender_and_other_details_of_Sitting_Rajya_Sabha_MPs_November_2026_Eng.pdf"
    ),
    "mlas2026": (
        "https://adrindia.org/sites/default/files/"
        "Analysis_of_Sitting_MLAs_from_28_State_Assemblies_and_3_Union_Territories_of_India_2026_English.pdf"
    ),
}

DEFAULT_CACHE_DIR = Path("/tmp")


def ensure_pdf(key: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / f"{key}.pdf"
    if dest.exists() and dest.stat().st_size > 100_000:
        return dest
    url = ADR_REPORTS[key]
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=45) as resp:
        dest.write_bytes(resp.read())
    return dest


def parse_adr_rupees(text: str) -> int:
    """Parse exact INR integer from ADR PDF cells like 'Rs. 58,63,72,86,138 5863 Crore+' or '1,14,69,84,89 7 114 Crore+'."""
    if not text:
        return 0
    s = " ".join(str(text).split()).strip()
    low = s.lower()
    if low in ("nil", "0", "rs. 0", "rs 0", "-", "na", "n/a", ""):
        return 0
    # Strip trailing human summary like '67 Crore+', '114 Crore+', '5 Lacs+', '72 Thou+', '8 Hund+'
    s = re.sub(r"\b\d+\s*(?:crore|lacs?|lakhs?|thou|hund)\+?.*$", "", s, flags=re.I).strip()
    # Strip 'Rs.' prefix
    s = re.sub(r"^rs\.?\s*", "", s, flags=re.I).strip()
    # Keep digits (joining line-wrapped digits like '1,14,69,84,89 7')
    digits = re.sub(r"[^0-9]", "", s)
    return int(digits) if digits else 0


def _extract_grid_table(page) -> list[list[str]]:
    """Fast exact cell extraction using thin vector table borders + PyMuPDF words."""
    drawings = page.get_drawings()
    xs = set()
    ys = set()
    for d in drawings:
        # Ignore blue hyperlink underlines
        if d.get("fill") == (0.0, 0.0, 1.0):
            continue
        r = d["rect"]
        w, h = r.width, r.height
        if h < 2.5 and w > 15:
            ys.add(round(r.y0, 1))
        elif w < 2.5 and h > 8:
            xs.add(round(r.x0, 1))

    def cluster(vals, tol=3.0):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > tol:
                out.append(v)
        return out

    cx = cluster(xs, 3.0)
    cy = cluster(ys, 3.0)
    if len(cx) < 5 or len(cy) < 2:
        return []

    words = page.get_text("words")
    nrows, ncols = len(cy) - 1, len(cx) - 1
    grid = [[[] for _ in range(ncols)] for _ in range(nrows)]
    for w in words:
        xmid = (w[0] + w[2]) * 0.5
        ymid = (w[1] + w[3]) * 0.5
        ci = bisect.bisect_right(cx, xmid) - 1
        ri = bisect.bisect_right(cy, ymid) - 1
        if 0 <= ri < nrows and 0 <= ci < ncols:
            grid[ri][ci].append((w[1], w[0], w[4]))

    rows = []
    for r in grid:
        row_txt = [
            " ".join(t[2] for t in sorted(cell, key=lambda t: (round(t[0] / 3.0), t[1]))).strip()
            for cell in r
        ]
        if any(row_txt):
            rows.append(row_txt)
    return rows


def parse_ls2024_pdf(cache_dir: Path = DEFAULT_CACHE_DIR):
    """Returns (winners_543, reelected_214) from ADR's official Lok Sabha 2024 report."""
    pdf_path = ensure_pdf("ls2024", cache_dir)
    doc = pymupdf.open(str(pdf_path))

    winners = []
    for pno in range(43, 78):
        for r in _extract_grid_table(doc[pno - 1]):
            if len(r) < 9:
                continue
            sno = r[0].rstrip(".").strip()
            if not sno.isdigit():
                continue
            age = int(r[5]) if r[5].isdigit() else None
            winners.append({
                "sno": int(sno),
                "name": r[1],
                "state_raw": r[2],
                "constituency_raw": r[3],
                "party": r[4] or "IND",
                "age": age,
                "assets": parse_adr_rupees(r[8]),
                "source_pdf": ADR_REPORTS["ls2024"],
            })

    reelected = []
    for pno in range(78, 110):
        for r in _extract_grid_table(doc[pno - 1]):
            if len(r) < 11:
                continue
            sno = r[0].rstrip(".").strip()
            if not sno.isdigit():
                continue
            reelected.append({
                "sno": int(sno),
                "name": r[1],
                "party_2024": r[4] or "IND",
                "party_2019": r[5] or "IND",
                "state_raw": r[6],
                "constituency_2024": r[7],
                "constituency_2019": r[8],
                "assets_2024": parse_adr_rupees(r[9]),
                "assets_2019": parse_adr_rupees(r[10]),
            })

    return winners, reelected


def parse_rs2026_pdf(cache_dir: Path = DEFAULT_CACHE_DIR):
    """Returns all 230 sitting Rajya Sabha MPs from ADR's Nov 2026 report."""
    pdf_path = ensure_pdf("rs2026", cache_dir)
    doc = pymupdf.open(str(pdf_path))

    members = []
    for pno in range(39, 52):
        for r in _extract_grid_table(doc[pno - 1]):
            if len(r) < 9:
                continue
            sno = r[0].rstrip(".").strip()
            if not sno.isdigit():
                continue
            age = int(r[5]) if r[5].isdigit() else None
            term_raw = r[3]
            yrs = [int(y) for y in re.findall(r"(20\d\d)", term_raw)]
            start_yr = yrs[0] if yrs else 2024
            end_yr = yrs[-1] if len(yrs) >= 2 else (start_yr + 6)
            members.append({
                "sno": int(sno),
                "name": r[1],
                "state_raw": r[2],
                "term": f"{start_yr}-{end_yr}",
                "start_year": start_yr,
                "party": r[4] or "IND",
                "age": age,
                "assets": parse_adr_rupees(r[8]),
                "source_pdf": ADR_REPORTS["rs2026"],
            })
    return members


def parse_mlas2026_pdf(cache_dir: Path = DEFAULT_CACHE_DIR):
    """Returns all 4,084 sitting MLAs from ADR's Dec 18, 2026 All-India Sitting MLAs report."""
    pdf_path = ensure_pdf("mlas2026", cache_dir)
    doc = pymupdf.open(str(pdf_path))

    mlas = []
    for pno in range(72, 339):
        for r in _extract_grid_table(doc[pno - 1]):
            if len(r) < 12:
                continue
            sno = r[0].rstrip(".").strip()
            if not sno.isdigit():
                continue
            elec_raw = r[1]
            # Parse state & year from e.g. 'Tamil Nadu Assembly 2026'
            m = re.match(r"^(.*?)\s+Assembly\s+(20\d\d)$", elec_raw, re.I)
            if m:
                state_raw = m.group(1).strip()
                yr = int(m.group(2))
            else:
                ym = re.search(r"(20\d\d)", elec_raw)
                yr = int(ym.group(1)) if ym else 2024
                state_raw = re.sub(r"\s*Assembly.*$", "", elec_raw, flags=re.I).strip()
            age = int(r[5]) if r[5].isdigit() else None
            cases = int(r[9]) if r[9].isdigit() else 0
            mlas.append({
                "sno": int(sno),
                "election_raw": elec_raw,
                "state_raw": state_raw,
                "year": yr,
                "constituency_raw": r[2],
                "name": r[3],
                "party": r[4] or "IND",
                "age": age,
                "assets": parse_adr_rupees(r[7]),
                "liabilities": parse_adr_rupees(r[8]),
                "cases": cases,
                "education": r[11] or "Not Given",
                "source_pdf": ADR_REPORTS["mlas2026"],
            })
    return mlas


if __name__ == "__main__":
    w, re_m = parse_ls2024_pdf()
    rs = parse_rs2026_pdf()
    mlas = parse_mlas2026_pdf()
    print(f"LS2024: {len(w)} winners, {len(re_m)} re-elected | RS2026: {len(rs)} | MLAs2026: {len(mlas)}")
