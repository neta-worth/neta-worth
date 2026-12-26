# NetaWorth — All-India MP & MLA Net Worth Tracker

Strictly read-only static web app and SEO static-page generator tracking ECI Form 26 declared net worth, liabilities, constituency details, first-elected milestones, and multi-election wealth trajectories for **4,857 sitting Indian MPs and MLAs** across all **36 States & Union Territories**:

- **543** Sitting Lok Sabha MPs (100%)
- **230** Sitting Rajya Sabha MPs (ADR Nov 2026)
- **4,084** Sitting State & UT Assembly MLAs (ADR Dec 2026)
- **7,840** total ECI Form 26 affidavits (**1,923** multi-election trajectories)

## Project Structure

- `index.html`, `styles.css`, `app.js`, `data.js` — Interactive read-only SPA (Directory, Profile charts, Compare up to 4 reps)
- `privacy.html`, `about.html`, `disclaimer.html`, `ads.txt`, `seo.css` — Policy/trust pages and shared SEO stylesheet
- `netaworth-all-india.json` — Complete structured dataset
- `scripts/adr_pdfs.py` & `scripts/ingest_myneta.py` — Official ADR PDF + plain-HTML historical ingestion pipeline
- `scripts/build_seo_pages.py` — Generates 4,857 `/rep/<id>/` pages, 36 `/state/<slug>/` pages, `/states/`, `robots.txt`, and chunked `sitemap.xml` in ~5 seconds

## Deploy for Free

### Option A: Cloudflare Pages (Recommended)
1. Connect this GitHub repository in **Cloudflare Dashboard → Workers & Pages → Create → Pages**.
2. Set **Framework preset** to `None`, **Build output directory** to `.`, and **Build command** to:
   ```bash
   python3 scripts/build_seo_pages.py --base-url https://yourdomain.in
   ```
   *(Optionally append `--ga-id G-XXXXXXXXXX --adsense-id ca-pub-XXXXXXXXXXXXXXXX`.)*

### Option B: GitHub Pages
1. Open **Settings → Pages** in this repository.
2. Under **Build and deployment**, set **Source** to **GitHub Actions**.
3. The included `.github/workflows/deploy-pages.yml` automatically builds all 4,894+ SEO pages and deploys on every push to `main`.
4. *(Optional)* Set repository Variables (`Settings → Secrets and variables → Actions → Variables`) for `BASE_URL`, `GA_ID`, and `ADSENSE_ID`.

## Updating Data After Future Elections

Run locally:
```bash
pip install -r requirements.txt
python3 scripts/ingest_myneta.py
python3 scripts/build_seo_pages.py --base-url https://yourdomain.in
```
Or click **Actions → Refresh ECI & ADR Affidavit Dataset → Run workflow** directly inside GitHub.

## Data Sources

All financial and electoral data is sourced from public **Election Commission of India (ECI) Form 26 affidavits** compiled via official published reports from the **Association for Democratic Reforms (ADR)** (`adrindia.org`) and **MyNeta.info**.
