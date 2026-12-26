#!/usr/bin/env python3
"""
NetaWorth All-India ECI / MyNeta.info Affidavit Ingestion Pipeline
Fetches plain public HTML winners tables across Lok Sabha (2004-2024) and all 31
State/UT Legislative Assemblies (2004-2026), stitches multi-election filing
histories per representative, and outputs compact datasets for NetaWorth.
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adr_pdfs import parse_ls2024_pdf, parse_mlas2026_pdf, parse_rs2026_pdf

USER_AGENT = "Mozilla/5.0 (compatible; NetaWorthCivicResearch/1.0)"

ASSEMBLY_STATES = [
    ("Andhra Pradesh", "Andhra Pradesh"),
    ("Arunachal Pradesh", "Arunachal Pradesh"),
    ("Assam", "Assam"),
    ("Bihar", "Bihar"),
    ("Chattisgarh", "Chhattisgarh"),
    ("Delhi", "Delhi"),
    ("Goa", "Goa"),
    ("Gujarat", "Gujarat"),
    ("Haryana", "Haryana"),
    ("Himachal Pradesh", "Himachal Pradesh"),
    ("Jammu And Kashmir", "Jammu & Kashmir"),
    ("Jharkhand", "Jharkhand"),
    ("Karnataka", "Karnataka"),
    ("Kerala", "Kerala"),
    ("Madhya Pradesh", "Madhya Pradesh"),
    ("Maharashtra", "Maharashtra"),
    ("Manipur", "Manipur"),
    ("Meghalaya", "Meghalaya"),
    ("Mizoram", "Mizoram"),
    ("Nagaland", "Nagaland"),
    ("Odisha", "Odisha"),
    ("Puducherry", "Puducherry"),
    ("Punjab", "Punjab"),
    ("Rajasthan", "Rajasthan"),
    ("Sikkim", "Sikkim"),
    ("Tamil Nadu", "Tamil Nadu"),
    ("Telangana", "Telangana"),
    ("Tripura", "Tripura"),
    ("Uttar Pradesh", "Uttar Pradesh"),
    ("Uttarakhand", "Uttarakhand"),
    ("West Bengal", "West Bengal"),
]

# Extra 2026 folders announced on homepage that may not yet be linked on state_assembly.php
EXTRA_STATE_FOLDERS = {
    "Tamil Nadu": ["TamilNadu2026"],
    "Assam": ["Assam2026"],
    "Kerala": ["Kerala2026"],
    "West Bengal": ["WestBengal2026"],
    "Puducherry": ["Puducherry2026"],
}

LOK_SABHA_FOLDERS = [
    (2004, "loksabha2004"),
    (2009, "ls2009"),
    (2014, "ls2014"),
    (2019, "LokSabha2019"),
    (2024, "LokSabha2024"),
]

STATE_CANON_MAP = {
    "ANDAMAN AND NICOBAR ISLANDS": "Andaman & Nicobar Islands",
    "ANDAMAN & NICOBAR ISLANDS": "Andaman & Nicobar Islands",
    "ANDHRA PRADESH": "Andhra Pradesh",
    "ARUNACHAL PRADESH": "Arunachal Pradesh",
    "ASSAM": "Assam",
    "BIHAR": "Bihar",
    "CHANDIGARH": "Chandigarh",
    "CHHATTISGARH": "Chhattisgarh",
    "CHATTISGARH": "Chhattisgarh",
    "DADRA & NAGAR HAVELI": "Dadra & Nagar Haveli and Daman & Diu",
    "DADRA AND NAGAR HAVELI": "Dadra & Nagar Haveli and Daman & Diu",
    "DAMAN & DIU": "Dadra & Nagar Haveli and Daman & Diu",
    "DAMAN AND DIU": "Dadra & Nagar Haveli and Daman & Diu",
    "DADRA & NAGAR HAVELI AND DAMAN & DIU": "Dadra & Nagar Haveli and Daman & Diu",
    "DADRA AND NAGAR HAVELI AND DAMAN AND DIU": "Dadra & Nagar Haveli and Daman & Diu",
    "DADRA NAGAR HAVELI AND DAMAN DIU": "Dadra & Nagar Haveli and Daman & Diu",
    "DELHI": "Delhi",
    "NCT OF DELHI": "Delhi",
    "NATIONAL CAPITAL TERRITORY OF DELHI": "Delhi",
    "GOA": "Goa",
    "GUJARAT": "Gujarat",
    "HARYANA": "Haryana",
    "HIMACHAL PRADESH": "Himachal Pradesh",
    "JAMMU & KASHMIR": "Jammu & Kashmir",
    "JAMMU AND KASHMIR": "Jammu & Kashmir",
    "JHARKHAND": "Jharkhand",
    "KARNATAKA": "Karnataka",
    "KERALA": "Kerala",
    "LADAKH": "Ladakh",
    "LAKSHADWEEP": "Lakshadweep",
    "MADHYA PRADESH": "Madhya Pradesh",
    "MAHARASHTRA": "Maharashtra",
    "MANIPUR": "Manipur",
    "MEGHALAYA": "Meghalaya",
    "MIZORAM": "Mizoram",
    "NAGALAND": "Nagaland",
    "ODISHA": "Odisha",
    "ORISSA": "Odisha",
    "PUDUCHERRY": "Puducherry",
    "PONDICHERRY": "Puducherry",
    "PUNJAB": "Punjab",
    "RAJASTHAN": "Rajasthan",
    "SIKKIM": "Sikkim",
    "TAMIL NADU": "Tamil Nadu",
    "TELANGANA": "Telangana",
    "TRIPURA": "Tripura",
    "UTTAR PRADESH": "Uttar Pradesh",
    "UTTARAKHAND": "Uttarakhand",
    "UTTARANCHAL": "Uttarakhand",
    "WEST BENGAL": "West Bengal",
}


def fetch_html(url, retries=2):
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            if attempt == retries:
                return ""
            time.sleep(0.5 * (attempt + 1))
    return ""


class WinnersTableParser(HTMLParser):
    """Extracts plain HTML rows from MyNeta show_winners tables (ignoring scripts)."""

    def __init__(self):
        super().__init__()
        self.skip_depth = 0
        self.in_tr = False
        self.in_td = False
        self.cur_row = []
        self.cur_cell = []
        self.cur_href = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        attrs_d = dict(attrs)
        if tag == "tr":
            if self.in_tr and self.cur_row:
                self.rows.append(self.cur_row)
            self.in_tr = True
            self.cur_row = []
            self.in_td = False
        elif tag in ("td", "th") and self.in_tr:
            if self.in_td:
                txt = " ".join("".join(self.cur_cell).split())
                self.cur_row.append((txt, self.cur_href))
            self.in_td = True
            self.cur_cell = []
            self.cur_href = None
        elif tag == "a" and self.in_td and "href" in attrs_d:
            h = attrs_d["href"]
            if "candidate.php" in h:
                self.cur_href = h

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth:
            return
        if tag in ("td", "th") and self.in_td:
            txt = " ".join("".join(self.cur_cell).split())
            self.cur_row.append((txt, self.cur_href))
            self.in_td = False
        elif tag == "tr" and self.in_tr:
            if self.in_td:
                txt = " ".join("".join(self.cur_cell).split())
                self.cur_row.append((txt, self.cur_href))
                self.in_td = False
            if self.cur_row:
                self.rows.append(self.cur_row)
            self.cur_row = []
            self.in_tr = False

    def handle_data(self, data):
        if self.skip_depth:
            return
        if self.in_td:
            self.cur_cell.append(data)


def parse_rupees(text):
    if not text:
        return 0
    s = text.replace("\xa0", " ").strip()
    if s.lower().startswith("nil") or s.lower() == "0":
        return 0
    m = re.search(r"Rs\.?\s*([0-9,]+)", s, re.I)
    if not m:
        m = re.search(r"([0-9][0-9,]{2,})", s)
    if not m:
        return 0
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return 0


def parse_year_from_folder(folder):
    m = re.search(r"(20\d\d)", folder)
    if m:
        return int(m.group(1))
    m2 = re.search(r"(\d\d)$", folder)
    if m2:
        yr = int(m2.group(1))
        return 2000 + yr if yr < 50 else 1900 + yr
    return 0


def clean_constituency(raw):
    # Strip bye-election suffix for display & matching, keep clean title case
    c = raw.strip()
    bye_year = None
    m = re.search(r":\s*BYE[\s-]*ELECTION\s+ON\s+\d{2}-\d{2}-(20\d\d)", c, re.I)
    if m:
        bye_year = int(m.group(1))
        c = c[:m.start()].strip()
    else:
        c = re.sub(r":\s*BYE[\s-]*ELECTION.*$", "", c, flags=re.I).strip()
    # Keep (SC)/(ST) readable
    c = re.sub(r"\s+", " ", c)
    return c, bye_year


def title_case_constituency(c):
    words = c.split()
    out = []
    for w in words:
        if w.upper() in ("(SC)", "(ST)", "SC", "ST", "I", "II", "III", "IV", "V", "VI", "VII"):
            out.append(w.upper())
        elif "-" in w:
            out.append("-".join(p.upper() if p.upper() in ("I", "II", "III", "IV", "V", "SC", "ST") else p.capitalize() for p in w.split("-")))
        else:
            out.append(w.capitalize())
    return " ".join(out)


def norm_constituency(c):
    s = re.sub(r"\((?:SC|ST|BL|GEN)\)", "", c, flags=re.I)
    s = re.sub(r"[^a-z0-9]+", "", s.lower())
    return s


HONORIFICS = {
    "dr", "prof", "adv", "shri", "sri", "smt", "shrimati", "mr", "mrs", "ms", "er", "ca",
    "col", "gen", "maj", "capt", "sub", "kunwar", "thakur", "choudhary",
    "chaudhary", "sardar", "mohd", "md", "haji", "maulana", "comrade",
    "eng", "engr", "justice", "retd", "km", "kumari"
}


def norm_name(name):
    s = re.sub(r"\([^)]*\)", " ", name)
    s = re.sub(r"[^a-zA-Z\s]", " ", s).lower()
    tokens = [t for t in s.split() if t and t not in HONORIFICS]
    return " ".join(tokens)


def canonical_state(raw):
    k = " ".join(raw.upper().split())
    return STATE_CANON_MAP.get(k, raw.strip().title())


def fetch_ls_constituency_state_map():
    """Extracts exact Lok Sabha constituency -> State/UT map from LokSabha2024 home."""
    html = fetch_html("https://www.myneta.info/LokSabha2024/")
    mapping = {}
    # Split by state buttons
    blocks = re.split(r"<button[^>]*w3-button[^>]*>", html)
    for b in blocks[1:]:
        m_st = re.match(r"\s*([^<]+)", b)
        if not m_st:
            continue
        st_raw = m_st.group(1).strip()
        st = canonical_state(st_raw)
        if st not in set(STATE_CANON_MAP.values()):
            continue
        for cm in re.finditer(r"constituency_id=\d+[^>]*>([^<]+)<", b):
            cname = cm.group(1).strip()
            if "ALL CONSTITUENC" in cname.upper():
                continue
            mapping[norm_constituency(cname)] = st
    # Add common spelling / historical constituency variants
    extras = {
        "calcuttasouth": "West Bengal",
        "calcuttanorth": "West Bengal",
        "calcuttanortheast": "West Bengal",
        "calcuttanorthwest": "West Bengal",
        "madrascentral": "Tamil Nadu",
        "madrasnorth": "Tamil Nadu",
        "madrassouth": "Tamil Nadu",
        "pondicherry": "Puducherry",
        "andamanandnicobarislands": "Andaman & Nicobar Islands",
        "andamannicobarislands": "Andaman & Nicobar Islands",
        "dadraandnagarhaveli": "Dadra & Nagar Haveli and Daman & Diu",
        "dadranagarhaveli": "Dadra & Nagar Haveli and Daman & Diu",
        "damananddiu": "Dadra & Nagar Haveli and Daman & Diu",
        "damandiu": "Dadra & Nagar Haveli and Daman & Diu",
        "ladakh": "Ladakh",
        "lakshadweep": "Lakshadweep",
        "chandigarh": "Chandigarh",
        "nagaon": "Assam",
        "nowgong": "Assam",
        "kaliabor": "Assam",
        "mangaldoi": "Assam",
        "tezpur": "Assam",
        "autonomousdistrict": "Assam",
        "gauhati": "Assam",
        "guwahati": "Assam",
        "kaziranga": "Assam",
        "sonitpur": "Assam",
        "darrangudalguri": "Assam",
        "diphu": "Assam",
        "nanded": "Maharashtra",
        "wayanad": "Kerala",
        "raebareli": "Uttar Pradesh",
        "amethi": "Uttar Pradesh",
        "varanasi": "Uttar Pradesh",
        "gandhinagar": "Gujarat",
        "hyderabad": "Telangana",
        "nagpur": "Maharashtra",
        "baramati": "Maharashtra",
        "thiruvananthapuram": "Kerala",
        "kannauj": "Uttar Pradesh",
        "azamgarh": "Uttar Pradesh",
        "thoothukkudi": "Tamil Nadu",
        "krishnanagar": "West Bengal",
        "arunachalwest": "Arunachal Pradesh",
        "arunachaleast": "Arunachal Pradesh",
        "jorhat": "Assam",
        "rohtak": "Haryana",
        "hamirpur": "Himachal Pradesh",
        "godda": "Jharkhand",
        "vidisha": "Madhya Pradesh",
        "mizoram": "Mizoram",
        "kota": "Rajasthan",
        "sikkim": "Sikkim",
        "tripurawest": "Tripura",
        "tripuraeast": "Tripura",
        "nainitaludhamsinghnagar": "Uttarakhand",
        "domariyaganj": "Uttar Pradesh",
        "srinagar": "Jammu & Kashmir",
        "baramulla": "Jammu & Kashmir",
        "anantnagrajouri": "Jammu & Kashmir",
        "udhampur": "Jammu & Kashmir",
        "jammu": "Jammu & Kashmir",
        "firozpur": "Punjab",
        "bathinda": "Punjab",
        "ludhiana": "Punjab",
        "anandpursahib": "Punjab",
        "faridkot": "Punjab",
        "durg": "Chhattisgarh",
        "rajnandgaon": "Chhattisgarh",
        "tura": "Meghalaya",
        "shillong": "Meghalaya",
        "kadapa": "Andhra Pradesh",
        "cuddapah": "Andhra Pradesh",
    }
    for k, v in extras.items():
        mapping.setdefault(k, v)
    return mapping


def discover_state_folders():
    def _one(pair):
        query_st, canon_st = pair
        url = "https://www.myneta.info/state_assembly.php?state=" + urllib.parse.quote(query_st)
        html = fetch_html(url)
        folders = set(EXTRA_STATE_FOLDERS.get(canon_st, []))
        for m in re.finditer(r"href=[\"\x27]?/([A-Za-z0-9_]+)/index\.php\?action=show_winners", html):
            f = m.group(1)
            fl = f.lower()
            if any(bad in fl for bad in ("test", "mc", "panchayat", "corp", "civic", "municipal", "panaji", "bmc", "mcd", "pmc")):
                continue
            folders.add(f)
        parsed = []
        for f in folders:
            yr = parse_year_from_folder(f)
            if 2004 <= yr <= 2026:
                parsed.append((yr, f))
        parsed.sort()
        return canon_st, parsed

    result = {}
    with ThreadPoolExecutor(8) as ex:
        for canon_st, flist in ex.map(_one, ASSEMBLY_STATES):
            result[canon_st] = flist
    return result


def parse_winners_page(folder, default_year, house, state_name=None, ls_state_map=None):
    url = f"https://www.myneta.info/{folder}/index.php?action=show_winners&sort=default"
    html = fetch_html(url)
    if not html:
        return []
    tp = WinnersTableParser()
    tp.feed(html)

    records = []
    for row in tp.rows:
        if len(row) < 7:
            continue
        sno = row[0][0].strip()
        if not sno.isdigit():
            continue
        name = row[1][0].strip()
        href = row[1][1] or ""
        if not name or name.lower() in ("candidate", "name"):
            continue

        # Detect column alignment (some old pages have 7 cols, newer have 8 cols)
        # Standard 8 cols: Sno | Candidate | Constituency | Party | Criminal Case | Education | Total Assets | Liabilities
        if len(row) >= 8:
            const_raw = row[2][0]
            party = row[3][0].strip() or "IND"
            cases_txt = row[4][0]
            edu = row[5][0].strip() or "Not Given"
            assets_txt = row[6][0]
            liab_txt = row[7][0]
        else:
            const_raw = row[2][0]
            party = row[3][0].strip() or "IND"
            cases_txt = row[4][0]
            edu = "Not Given"
            assets_txt = row[5][0]
            liab_txt = row[6][0]

        const_clean, bye_yr = clean_constituency(const_raw)
        yr = bye_yr if bye_yr else default_year
        cases_m = re.search(r"\d+", cases_txt)
        cases = int(cases_m.group(0)) if cases_m else 0
        assets = parse_rupees(assets_txt)
        liab = parse_rupees(liab_txt)

        st = state_name
        if house == "MP" and ls_state_map is not None:
            nc = norm_constituency(const_clean)
            st = ls_state_map.get(nc)
            if not st:
                # Try prefix/substring fallback for renamed constituencies
                for k, v in ls_state_map.items():
                    if nc and (nc in k or k in nc) and len(min(nc, k, key=len)) >= 5:
                        st = v
                        break
            if not st:
                st = "Unknown"

        cid_m = re.search(r"candidate_id=(\d+)", href)
        cid = cid_m.group(1) if cid_m else ""

        records.append({
            "folder": folder,
            "year": yr,
            "is_bye": bye_yr is not None,
            "house": house,
            "state": st,
            "name": " ".join(name.split()),
            "norm_name": norm_name(name),
            "constituency": title_case_constituency(const_clean),
            "norm_const": norm_constituency(const_clean),
            "party": party,
            "cases": cases,
            "education": edu,
            "assets": assets,
            "liabilities": liab,
            "cid": cid,
        })
    return records


def load_curated_overrides(path):
    """Load our 44 hand-verified deep profiles as enrichments/overrides."""
    if not os.path.exists(path):
        return []
    txt = open(path, "r", encoding="utf-8").read()
    # Extract JS array using node
    import subprocess
    out = subprocess.check_output(
        ["node", "-e", f"const w={{}}; new Function('window', require('fs').readFileSync({json.dumps(path)},'utf8'))(w); console.log(JSON.stringify(w.NETAWORTH_INITIAL_DATA || []));"],
        text=True,
    )
    return json.loads(out)


def main():
    t0 = time.time()
    print("1. Fetching Lok Sabha 2024 constituency -> state mapping...")
    ls_state_map = fetch_ls_constituency_state_map()
    print(f"   Mapped {len(ls_state_map)} parliamentary constituencies across {len(set(ls_state_map.values()))} states/UTs.")

    print("2. Discovering all 31 State/UT Assembly election archives...")
    state_folders = discover_state_folders()
    total_assembly_archives = sum(len(v) for v in state_folders.values())
    print(f"   Found {total_assembly_archives} state assembly archives across {len(state_folders)} assemblies.")

    # Build fetch jobs
    jobs = []
    for yr, folder in LOK_SABHA_FOLDERS:
        jobs.append((folder, yr, "MP", None))
    for st, flist in state_folders.items():
        for yr, folder in flist:
            jobs.append((folder, yr, "MLA", st))

    print(f"3. Fetching {len(jobs)} plain-HTML MyNeta winners lists concurrently...")
    archive_rows = {}
    with ThreadPoolExecutor(8) as ex:
        fut_map = {
            ex.submit(parse_winners_page, folder, yr, house, st, ls_state_map): (folder, yr, house, st)
            for (folder, yr, house, st) in jobs
        }
        done = 0
        for fut in as_completed(fut_map):
            folder, yr, house, st = fut_map[fut]
            rows = fut.result()
            archive_rows[folder] = rows
            done += 1
            if done % 25 == 0 or done == len(jobs):
                print(f"   Fetched {done}/{len(jobs)} archives...")

    # Determine latest sitting archive per state assembly
    latest_assembly_folder = {}
    for st, flist in state_folders.items():
        # Pick highest year that has >= 15 parsed winners
        for yr, folder in reversed(flist):
            if len(archive_rows.get(folder, [])) >= 15:
                latest_assembly_folder[st] = (yr, folder)
                break

    print("\n4. Latest sitting assembly chosen per State/UT:")
    for st in sorted(latest_assembly_folder):
        yr, folder = latest_assembly_folder[st]
        print(f"   {st:20s}: {folder:22s} ({len(archive_rows[folder])} plain-HTML winners)")

    print("\n5. Parsing official ADR published PDF reports (100% sitting MP & MLA rosters)...")
    adr_ls_winners, adr_ls_reelected = parse_ls2024_pdf()
    adr_rs_members = parse_rs2026_pdf()
    adr_mlas_2026 = parse_mlas2026_pdf()
    print(f"   ADR Lok Sabha 2024 : {len(adr_ls_winners)} sitting MPs ({len(adr_ls_reelected)} re-elected 2019->2024)")
    print(f"   ADR Rajya Sabha 2026: {len(adr_rs_members)} sitting MPs (Nov 2026)")
    print(f"   ADR Sitting MLAs 2026: {len(adr_mlas_2026)} sitting MLAs across 28 States & 3 UTs (Dec 2026)")

    # Build global historical index across ALL 140+ plain-HTML archives for multi-election matching
    hist_by_name_state = {}
    hist_by_name_global = {}
    for folder, rows in archive_rows.items():
        for r in rows:
            if not r["norm_name"]:
                continue
            hist_by_name_state.setdefault((r["norm_name"], r["state"]), []).append(r)
            hist_by_name_global.setdefault(r["norm_name"], []).append(r)

    # Index MyNeta LokSabha2024 plain-HTML rows for liabilities/education/sourceUrl enrichment
    ls24_myneta = archive_rows.get("LokSabha2024", [])
    ls24_by_const_st = {}
    ls24_by_name_st = {}
    for r in ls24_myneta:
        key_c = (r["norm_const"], r["state"])
        prev = ls24_by_const_st.get(key_c)
        if prev is None or (r["is_bye"] and not prev["is_bye"]) or r["year"] > prev["year"]:
            ls24_by_const_st[key_c] = r
        ls24_by_name_st[(r["norm_name"], r["state"])] = r

    # Index ADR 2019->2024 re-elected comparison by (norm_name, state) and (norm_const_2024, state)
    reelect_by_key = {}
    for rm in adr_ls_reelected:
        st = canonical_state(rm["state_raw"])
        reelect_by_key[(norm_name(rm["name"]), st)] = rm
        reelect_by_key[(norm_constituency(rm["constituency_2024"]), st)] = rm

    # Index latest MyNeta plain-HTML assembly winners per state for sourceUrl enrichment
    mla_myneta_by_const = {}
    mla_myneta_by_name = {}
    for st, (yr, folder) in latest_assembly_folder.items():
        for r in archive_rows.get(folder, []):
            key_c = (r["norm_const"], st)
            prev = mla_myneta_by_const.get(key_c)
            if prev is None or (r["is_bye"] and not prev["is_bye"]) or r["year"] > prev["year"]:
                mla_myneta_by_const[key_c] = r
            mla_myneta_by_name[(r["norm_name"], st)] = r

    def clean_person_name(raw):
        return " ".join(re.sub(r"^[\*\s]+|[\*\s]+$", "", raw).split())

    def clean_party_name(raw):
        s = " ".join((raw or "IND").split())
        s = re.sub(r"-\s+", "-", s)
        s = re.sub(r"\s+\(", " (", s)
        return s or "IND"

    # Collect authoritative sitting representatives from ADR official rosters:
    # A) All 543 Sitting Lok Sabha MPs (with post-June-2024 Lok Sabha bye-election winners overlaid)
    # B) All 230 Sitting Rajya Sabha MPs
    # C) All 4,084 Sitting State & UT Assembly MLAs
    sitting_raw = []

    # A) Lok Sabha 2024 (all 543, plus post-June-2024 bye-election replacements such as Wayanad / Nanded / Nagaon)
    for w in adr_ls_winners:
        st = canonical_state(w["state_raw"])
        const_clean, bye_yr = clean_constituency(w["constituency_raw"])
        nc = norm_constituency(const_clean)
        w_name = clean_person_name(w["name"])
        nn = norm_name(w_name)
        m_row = ls24_by_const_st.get((nc, st))
        # Check if this seat had a post-June-2024 Lok Sabha bye-election won by a new MP
        if m_row and m_row["is_bye"] and m_row["norm_name"] != nn:
            sitting_raw.append({
                "folder": m_row["folder"],
                "year": m_row["year"],
                "is_bye": True,
                "house": "MP",
                "house_label": "Lok Sabha",
                "house_code": 0,
                "state": st,
                "name": clean_person_name(m_row["name"]),
                "norm_name": m_row["norm_name"],
                "constituency": title_case_constituency(const_clean),
                "norm_const": nc,
                "party": clean_party_name(m_row["party"]),
                "age": None,
                "cases": m_row["cases"],
                "education": m_row["education"],
                "assets": m_row["assets"],
                "liabilities": m_row["liabilities"],
                "cid": m_row["cid"],
                "source_pdf": "",
                "extra_filings": [],
            })
            continue

        if not m_row or m_row["norm_name"] != nn:
            m_row_name = ls24_by_name_st.get((nn, st))
            if m_row_name and m_row_name["norm_const"] == nc:
                m_row = m_row_name
            elif m_row and m_row["norm_const"] == nc and m_row["is_bye"]:
                pass
            elif m_row and m_row["norm_name"] != nn:
                # Only trust m_row if names overlap (e.g. minor spelling difference)
                t1, t2 = set(nn.split()), set(m_row["norm_name"].split())
                if not (t1 & t2):
                    m_row = None

        rm = reelect_by_key.get((nn, st)) or reelect_by_key.get((nc, st))

        extra_filings = []
        if rm and rm["assets_2019"] > 0:
            c19_clean, _ = clean_constituency(rm["constituency_2019"])
            extra_filings.append({
                "folder": "",
                "year": 2019,
                "is_bye": False,
                "house": "MP",
                "house_label": "Lok Sabha",
                "state": st,
                "name": w_name,
                "norm_name": nn,
                "constituency": title_case_constituency(c19_clean or const_clean),
                "norm_const": norm_constituency(c19_clean or const_clean),
                "party": clean_party_name(rm["party_2019"]),
                "cases": 0,
                "education": "Not Given",
                "assets": rm["assets_2019"],
                "liabilities": 0,
                "cid": "",
                "source_pdf": w["source_pdf"],
            })

        sitting_raw.append({
            "folder": m_row["folder"] if m_row else "",
            "year": bye_yr if bye_yr else (m_row["year"] if m_row else 2024),
            "is_bye": bool(bye_yr or (m_row and m_row["is_bye"])),
            "house": "MP",
            "house_label": "Lok Sabha",
            "house_code": 0,
            "state": st,
            "name": w_name,
            "norm_name": nn,
            "constituency": title_case_constituency(const_clean),
            "norm_const": nc,
            "party": clean_party_name(w["party"] or (m_row["party"] if m_row else "IND")),
            "age": w["age"],
            "cases": m_row["cases"] if m_row else 0,
            "education": m_row["education"] if m_row else "Not Given",
            "assets": m_row["assets"] if (m_row and m_row["assets"] > 0) else w["assets"],
            "liabilities": m_row["liabilities"] if m_row else 0,
            "cid": m_row["cid"] if m_row else "",
            "source_pdf": w["source_pdf"],
            "extra_filings": extra_filings,
        })

    # B) Sitting Rajya Sabha MPs (all 230 — Nov 2026)
    for rs in adr_rs_members:
        st = canonical_state(rs["state_raw"])
        rs_name = clean_person_name(rs["name"])
        nn = norm_name(rs_name)
        sitting_raw.append({
            "folder": "",
            "year": rs["start_year"],
            "is_bye": False,
            "house": "MP",
            "house_label": "Rajya Sabha",
            "house_code": 2,
            "state": st,
            "name": rs_name,
            "norm_name": nn,
            "constituency": f"{st} (Term {rs['term']})",
            "norm_const": norm_constituency(f"{st}-rs-{rs['sno']}"),
            "party": clean_party_name(rs["party"]),
            "age": rs["age"],
            "cases": 0,
            "education": "Not Given",
            "assets": rs["assets"],
            "liabilities": 0,
            "cid": "",
            "source_pdf": rs["source_pdf"],
            "extra_filings": [],
        })

    # C) Sitting State & UT Assembly MLAs (all 4,084 — Dec 18, 2026)
    for mla in adr_mlas_2026:
        st = canonical_state(mla["state_raw"])
        const_clean, bye_yr = clean_constituency(mla["constituency_raw"])
        nc = norm_constituency(const_clean)
        mla_name = clean_person_name(mla["name"])
        nn = norm_name(mla_name)
        m_row = mla_myneta_by_const.get((nc, st)) or mla_myneta_by_name.get((nn, st))
        cid = ""
        fld = ""
        if m_row and (m_row["norm_name"] == nn or m_row["norm_const"] == nc):
            if abs(m_row["year"] - (bye_yr or mla["year"])) <= 1:
                cid = m_row["cid"]
                fld = m_row["folder"]

        sitting_raw.append({
            "folder": fld,
            "year": bye_yr if bye_yr else mla["year"],
            "is_bye": bye_yr is not None,
            "house": "MLA",
            "house_label": f"{st} Assembly",
            "house_code": 1,
            "state": st,
            "name": mla_name,
            "norm_name": nn,
            "constituency": title_case_constituency(const_clean),
            "norm_const": nc,
            "party": clean_party_name(mla["party"]),
            "age": mla["age"],
            "cases": mla["cases"],
            "education": mla["education"],
            "assets": mla["assets"],
            "liabilities": mla["liabilities"],
            "cid": cid,
            "source_pdf": mla["source_pdf"],
            "extra_filings": [],
        })

    # Detect colliding names among sitting reps (e.g., 3 Bihar MLAs named Sanjay Kumar Singh, or Gujarat MLA + MP Amit Shah)
    from collections import Counter
    sitting_name_state_cnt = Counter((r["norm_name"], r["state"]) for r in sitting_raw if r["norm_name"])
    sitting_name_global_cnt = Counter(r["norm_name"] for r in sitting_raw if r["norm_name"])

    print(f"\n6. Stitching multi-election histories for {len(sitting_raw)} sitting MPs & MLAs...")

    def build_profile_from_row(r):
        # Gather historical filings strictly at or before r["year"] (never overwrite a sitting rep's latest filing with someone else's newer election!)
        cands = [r] + list(r.get("extra_filings", []))
        is_ambig_state = sitting_name_state_cnt[(r["norm_name"], r["state"])] > 1
        is_ambig_global = sitting_name_global_cnt[r["norm_name"]] > 1

        for x in hist_by_name_state.get((r["norm_name"], r["state"]), []):
            if x["year"] > r["year"]:
                continue
            # If multiple sitting reps in the same state share this exact name, only stitch same-constituency history
            if is_ambig_state and x["norm_const"] != r["norm_const"]:
                continue
            cands.append(x)

        if len(r["norm_name"].split()) >= 2 and not is_ambig_global:
            g = hist_by_name_global.get(r["norm_name"], [])
            if len({x["state"] for x in g}) <= 2 and len(g) <= 8:
                seen_f = {(x.get("folder", ""), x["year"], x["norm_const"]) for x in cands}
                for x in g:
                    if x["year"] > r["year"]:
                        continue
                    if (x.get("folder", ""), x["year"], x["norm_const"]) not in seen_f:
                        cands.append(x)

        # Deduplicate filings by year, preferring the authoritative current sitting row `r` for r["year"],
        # and preferring MyNeta rows (which have liabilities + direct candidate_id URLs) over PDF-only fallbacks for prior years.
        by_yr = {}
        for x in cands:
            yr = x["year"]
            is_authoritative = (x is r)
            prev = by_yr.get(yr)
            if prev is None:
                by_yr[yr] = x
            elif is_authoritative:
                merged = dict(x)
                if not merged.get("cid") and prev.get("cid") and prev["house"] == merged["house"]:
                    merged["cid"] = prev["cid"]
                    merged["folder"] = prev["folder"]
                if merged["liabilities"] == 0 and prev["liabilities"] > 0 and merged["house_code"] == 0 and prev["house"] == merged["house"]:
                    merged["liabilities"] = prev["liabilities"]
                by_yr[yr] = merged
            elif prev is r:
                if not prev.get("cid") and x.get("cid") and prev["house"] == x["house"]:
                    prev = dict(prev)
                    prev["cid"] = x["cid"]
                    prev["folder"] = x["folder"]
                    by_yr[yr] = prev
            else:
                if (x.get("cid") and not prev.get("cid")) or (bool(x.get("cid")) == bool(prev.get("cid")) and (x["is_bye"] or x["assets"] > prev["assets"])):
                    by_yr[yr] = x

        filings_sorted = sorted(by_yr.values(), key=lambda x: x["year"])
        filings = []
        first_mp = None
        first_mla = None
        for f in filings_sorted:
            if f["house"] == "MP" and first_mp is None:
                first_mp = f["year"]
            if f["house"] == "MLA" and first_mla is None:
                first_mla = f["year"]
            if f.get("house_label"):
                el_label = f["house_label"]
            else:
                el_label = "Lok Sabha" if f["house"] == "MP" else f"{f['state']} Assembly"
            if f.get("is_bye"):
                el_label += " (Bye)"
            role_lbl = "MP (RS)" if f.get("house_label") == "Rajya Sabha" else f["house"]
            if f.get("folder") and f.get("cid"):
                src_url = f"https://www.myneta.info/{f['folder']}/candidate.php?candidate_id={f['cid']}"
                src_pdf = ""
            elif f.get("source_pdf"):
                src_url = f["source_pdf"]
                src_pdf = f["source_pdf"]
            else:
                src_url = ""
                src_pdf = ""
            filings.append({
                "year": f["year"],
                "election": el_label,
                "role": role_lbl,
                "constituency": f["constituency"],
                "assets": f["assets"],
                "liabilities": f["liabilities"],
                "folder": f.get("folder", ""),
                "cid": f.get("cid", ""),
                "sourcePdf": src_pdf,
                "sourceUrl": src_url,
            })

        first_rec = filings_sorted[0]
        house_slug = "rs-mp" if r["house_code"] == 2 else r["house"].lower()
        slug = re.sub(r"[^a-z0-9]+", "-", f"{r['name']}-{r['constituency']}-{house_slug}".lower()).strip("-")
        # Enrich education from historical MyNeta rows if PDF row lacked it
        edu = r["education"]
        if edu == "Not Given":
            for f in reversed(filings_sorted):
                if f.get("education") and f["education"] != "Not Given":
                    edu = f["education"]
                    break
        first_role_tag = "MP (RS)" if first_rec.get("house_label") == "Rajya Sabha" else first_rec["house"]
        return {
            "id": slug,
            "name": r["name"],
            "party": r["party"],
            "house": r["house"],
            "houseCode": r["house_code"],
            "houseLabel": r["house_label"],
            "constituency": r["constituency"],
            "state": r["state"],
            "age": r.get("age"),
            "education": edu,
            "criminalCases": r["cases"],
            "firstElectedYear": first_rec["year"],
            "firstRole": f"{first_role_tag} ({first_rec['constituency']})",
            "firstMpYear": first_mp,
            "firstMlaYear": first_mla,
            "filings": filings,
        }

    profiles = [build_profile_from_row(r) for r in sitting_raw]

    # Merge hand-verified deep profiles (enriching pre-2004 firstElectedYear + verified extra filings)
    curated_backup = BASE_DIR / "scripts" / "curated_44.json"
    if curated_backup.exists():
        curated = json.load(open(curated_backup, "r", encoding="utf-8"))
    else:
        curated = []

    prof_by_norm = {}
    prof_by_const = {}
    for p in profiles:
        prof_by_norm.setdefault((norm_name(p["name"]), p["state"]), []).append(p)
        prof_by_const.setdefault((norm_constituency(p["constituency"]), p["state"], p["house"]), []).append(p)

    merged_curated = 0
    skipped_nonsitting = 0
    for c in curated:
        cn = norm_name(c["name"])
        key = (cn, c["state"])
        matches = prof_by_norm.get(key, [])
        if not matches:
            # Match by constituency + state + house with strict subset/first-name token check (handles middle names & initials without colliding different people)
            c_list = cn.split()
            c_tokens = set(c_list)
            for p in prof_by_const.get((norm_constituency(c["constituency"]), c["state"], c["house"]), []):
                p_list = norm_name(p["name"]).split()
                p_tokens = set(p_list)
                if not c_list or not p_list:
                    continue
                if c_tokens.issubset(p_tokens) or (c_list[0] == p_list[0] and c_list[-1] == p_list[-1]):
                    matches = [p]
                    break
        if not matches:
            for p in profiles:
                if norm_name(p["name"]) == cn:
                    matches = [p]
                    break
        if matches:
            target = matches[0]
            by_yr = {f["year"]: f for f in target["filings"]}
            for cf in c["filings"]:
                merged_f = dict(cf)
                existing = by_yr.get(cf["year"])
                if existing:
                    if not merged_f.get("sourceUrl"):
                        merged_f["folder"] = existing.get("folder", "")
                        merged_f["cid"] = existing.get("cid", "")
                        merged_f["sourcePdf"] = existing.get("sourcePdf", "")
                        merged_f["sourceUrl"] = existing.get("sourceUrl", "")
                    elif "myneta.info/" in merged_f["sourceUrl"] and not merged_f.get("folder"):
                        m_u = re.search(r"myneta\.info/([^/]+)/candidate\.php\?candidate_id=(\d+)", merged_f["sourceUrl"])
                        if m_u:
                            merged_f["folder"] = m_u.group(1)
                            merged_f["cid"] = m_u.group(2)
                by_yr[cf["year"]] = merged_f
            target["filings"] = sorted(by_yr.values(), key=lambda x: x["year"])
            target["firstElectedYear"] = min(target["firstElectedYear"], c["firstElectedYear"])
            target["firstRole"] = c["firstRole"]
            if c.get("firstMpYear"):
                target["firstMpYear"] = min(target["firstMpYear"], c["firstMpYear"]) if target["firstMpYear"] else c["firstMpYear"]
            if c.get("firstMlaYear"):
                target["firstMlaYear"] = min(target["firstMlaYear"], c["firstMlaYear"]) if target["firstMlaYear"] else c["firstMlaYear"]
            if not target.get("age") and c.get("age"):
                target["age"] = c["age"]
            if target.get("education") == "Not Given" and c.get("education"):
                target["education"] = c["education"]
            merged_curated += 1
        else:
            skipped_nonsitting += 1

    # Ensure unique IDs & sort by latest net worth descending
    seen_ids = set()
    for p in profiles:
        base_id = p["id"]
        uid = base_id
        k = 2
        while uid in seen_ids:
            uid = f"{base_id}-{k}"
            k += 1
        p["id"] = uid
        seen_ids.add(uid)

    profiles.sort(key=lambda p: (p["filings"][-1]["assets"] - p["filings"][-1]["liabilities"]), reverse=True)

    # Stats summary
    states_present = sorted({p["state"] for p in profiles})
    ls_mps = sum(1 for p in profiles if p["houseCode"] == 0)
    rs_mps = sum(1 for p in profiles if p["houseCode"] == 2)
    mlas = sum(1 for p in profiles if p["houseCode"] == 1)
    multi = sum(1 for p in profiles if len(p["filings"]) >= 2)
    total_filings = sum(len(p["filings"]) for p in profiles)
    with_url = sum(1 for p in profiles for f in p["filings"] if f.get("sourceUrl"))
    odisha_ls = [p for p in profiles if p["state"] == "Odisha" and p["houseCode"] == 0]
    assam_all = [p for p in profiles if p["state"] == "Assam"]

    print(f"\n=== INGESTION COMPLETE ({time.time() - t0:.1f}s) ===")
    print(f"Total profiles      : {len(profiles)} ({ls_mps} Lok Sabha MPs, {rs_mps} Rajya Sabha MPs, {mlas} MLAs)")
    print(f"States & UTs covered: {len(states_present)}")
    print(f"Multi-filing reps   : {multi} ({total_filings} total affidavits, {with_url} with direct source URLs)")
    print(f"Curated merged/skip : {merged_curated} merged, {skipped_nonsitting} non-sitting skipped")
    print(f"Odisha Lok Sabha MPs: {len(odisha_ls)} | Assam total: {len(assam_all)}")

    # Write full JSON export (clean without redundant internal folder/cid/houseCode keys, keeping sourceUrl)
    json_profiles = []
    for p in profiles:
        jp = {k: v for k, v in p.items() if k != "houseCode"}
        jp["filings"] = [
            {
                "year": f["year"],
                "election": f["election"],
                "role": f["role"],
                "constituency": f["constituency"],
                "assets": f["assets"],
                "liabilities": f["liabilities"],
                **({"sourceUrl": f["sourceUrl"]} if f.get("sourceUrl") else {}),
            }
            for f in p["filings"]
        ]
        json_profiles.append(jp)

    out_json = BASE_DIR / "netaworth-all-india.json"
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(json_profiles, fh, separators=(",", ":"))

    # Write compact columnar JS for blazing-fast browser loading
    state_tbl = sorted({p["state"] for p in profiles})
    party_tbl = sorted({p["party"] for p in profiles})
    edu_tbl = sorted({p["education"] for p in profiles})
    elec_tbl = sorted({f["election"] for p in profiles for f in p["filings"]})
    role_tbl = sorted({f["role"] for p in profiles for f in p["filings"]})
    folder_tbl = sorted({f["folder"] for p in profiles for f in p["filings"] if f.get("folder")})
    pdf_tbl = sorted({f["sourcePdf"] for p in profiles for f in p["filings"] if f.get("sourcePdf") and not (f.get("folder") and f.get("cid"))})

    s_idx = {v: i for i, v in enumerate(state_tbl)}
    p_idx = {v: i for i, v in enumerate(party_tbl)}
    e_idx = {v: i for i, v in enumerate(edu_tbl)}
    el_idx = {v: i for i, v in enumerate(elec_tbl)}
    r_idx = {v: i for i, v in enumerate(role_tbl)}
    f_idx = {v: i for i, v in enumerate(folder_tbl)}
    pdf_idx = {v: i for i, v in enumerate(pdf_tbl)}

    compact_rows = []
    for p in profiles:
        c_filings = []
        for f in p["filings"]:
            fld = f.get("folder", "")
            cid_str = str(f.get("cid", "")).strip()
            spdf = f.get("sourcePdf", "")
            if fld and cid_str.isdigit():
                c_filings.append([f["year"], el_idx[f["election"]], r_idx[f["role"]], f["constituency"], f["assets"], f["liabilities"], f_idx[fld], int(cid_str)])
            elif spdf and spdf in pdf_idx:
                c_filings.append([f["year"], el_idx[f["election"]], r_idx[f["role"]], f["constituency"], f["assets"], f["liabilities"], pdf_idx[spdf]])
            else:
                c_filings.append([f["year"], el_idx[f["election"]], r_idx[f["role"]], f["constituency"], f["assets"], f["liabilities"]])
        compact_rows.append([
            p["id"],
            p["name"],
            p_idx[p["party"]],
            p["houseCode"],
            p["constituency"],
            s_idx[p["state"]],
            e_idx[p["education"]],
            p["criminalCases"],
            p["firstElectedYear"],
            p["firstRole"],
            p["firstMpYear"] or 0,
            p["firstMlaYear"] or 0,
            c_filings,
            p["age"] or 0,
        ])

    compact_obj = {
        "states": state_tbl,
        "parties": party_tbl,
        "edus": edu_tbl,
        "elections": elec_tbl,
        "roles": role_tbl,
        "folders": folder_tbl,
        "pdfs": pdf_tbl,
        "rows": compact_rows,
    }

    out_js = BASE_DIR / "data.js"
    with open(out_js, "w", encoding="utf-8") as fh:
        fh.write("// Auto-generated All-India ECI Form 26 / ADR & MyNeta.info MP & MLA Affidavit Dataset\n")
        fh.write("window.NETAWORTH_COMPACT = ")
        json.dump(compact_obj, fh, separators=(",", ":"), ensure_ascii=False)
        fh.write(";\n")
        fh.write("""window.NETAWORTH_INITIAL_DATA = window.NETAWORTH_COMPACT.rows.map(function(r){
  var c = window.NETAWORTH_COMPACT;
  var hc = r[3];
  var house = hc === 1 ? 'MLA' : 'MP';
  var st = c.states[r[5]];
  var houseLabel = hc === 0 ? 'Lok Sabha' : (hc === 2 ? 'Rajya Sabha' : (st + ' Assembly'));
  return {
    id: r[0], name: r[1], party: c.parties[r[2]], house: house,
    houseLabel: houseLabel,
    constituency: r[4], state: st, age: r[13] || null, education: c.edus[r[6]],
    criminalCases: r[7], firstElectedYear: r[8], firstRole: r[9],
    firstMpYear: r[10] || null, firstMlaYear: r[11] || null,
    filings: r[12].map(function(f){
      var url = null;
      if (f.length >= 8 && c.folders && c.folders[f[6]]) {
        url = 'https://www.myneta.info/' + c.folders[f[6]] + '/candidate.php?candidate_id=' + f[7];
      } else if (f.length === 7 && c.pdfs && c.pdfs[f[6]]) {
        url = c.pdfs[f[6]];
      }
      return { year: f[0], election: c.elections[f[1]], role: c.roles[f[2]], constituency: f[3], assets: f[4], liabilities: f[5], sourceUrl: url };
    })
  };
});\n""")

    js_kb = os.path.getsize(out_js) / 1024
    json_kb = os.path.getsize(out_json) / 1024
    print(f"Written {out_js} ({js_kb:.1f} KB) and {out_json} ({json_kb:.1f} KB)")


if __name__ == "__main__":
    main()

