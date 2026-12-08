# DeadLink Detective

DeadLink Detective is a local website link auditor. Submit a webpage (and optionally let it follow internal links to other pages of the same site) to check its links, images and `#anchors`, review saved reports, see what changed since the last scan, search and filter results, and export a report as CSV.

## What's new in this version

| Feature | What you get |
| --- | --- |
| **Recursive crawling** | Pick a crawl depth (0–3) and a page limit (1–50). Pages on the same site are read breadth-first; duplicates and loops are skipped. The report shows *pages scanned of pages discovered*. |
| **Redirect chains** | Every hop of a redirect (`301 → 302 → 200`) is recorded and shown, with the original URL and final destination. Redirect loops are detected and reported as **Broken**. |
| **Broken images and anchors** | `<img>` sources are checked like links (HTTP status, plus a "this is not an image" check). Links such as `#section` or `/page#section` are checked against the ids found on the scanned page. |
| **Scan comparison** | Each report compares itself with the previous scan of the same URL: **newly broken**, **fixed**, **still broken**, **new redirects** and **no longer found**. You can pick any earlier scan as the baseline. |

Single-page scanning still works exactly as before: choose **Crawl depth → This page only**.

## Requirements

- Python 3.10 or newer
- Node.js 18 or newer
- Docker Desktop (optional)

## Run locally (Windows PowerShell)

Terminal 1 - the API:

```powershell
cd backend
python -m venv .venv
# If PowerShell blocks the next line, run this once first:  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Terminal 2 - the frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (usually `http://localhost:5173`). FastAPI's interactive API documentation is at `http://localhost:8000/docs`. The SQLite database is created at `backend/deadlink.db`.

**Existing database?** If you already have a `backend/deadlink.db` from the MVP, just keep it: on start-up `app/migrations.py` adds the new columns without touching your old scans. `backend/schema.sql` shows the full current schema for reference.

## Run the tests

Backend (from the `backend` folder, with the virtual environment active):

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

Frontend build check (from the `frontend` folder):

```powershell
npm run build
```

## Docker

From the repository root, run `docker compose up --build`. The application is available at `http://localhost:5173` and the API at `http://localhost:8000/docs`. Scan data is persisted in the `deadlink-data` volume.

## How the new features work

### Recursive crawling (`backend/app/services/crawler.py`)
1. The start page is fetched. Errors on this page are reported to the user, as in the MVP.
2. Its internal links (same host) become the next "level". Each level is fetched concurrently (5 at a time) and the process repeats until `max_depth` is reached or `max_pages` pages have been fetched.
3. **Loops and duplicates:** a `seen` set of normalised URLs (lower-case host, no `#fragment`, no default port) makes sure a page is queued only once, so `A → B → A` stops immediately. A page that redirects to an already scanned page, or off-site, is not scanned again. File links (`.pdf`, `.zip`, images, ...) are checked as links but never crawled.
4. A page that cannot be fetched is skipped; the crawl continues (it is still listed as a link and checked).
5. Links and images are de-duplicated across all pages, so each URL is checked once; the first page it was found on is stored as **Found on**.

### Redirect chains (`backend/app/services/link_checker.py`)
Redirects are followed manually, one hop at a time (max 10), because the SSRF check must run on every hop. Each hop `{url, status}` is stored in `redirect_chain`. If the next URL has already been visited the link is flagged as a **redirect loop** (classification *Broken*). The UI shows a "N redirects" button on a row that expands to the full path, original URL and final destination.

### Broken images and anchors
* Images use the same HTTP checker as links (`HEAD`, falling back to a small ranged `GET`). A `200` response whose `Content-Type` is not `image/*` (or `application/octet-stream`) is reported as *not an image*.
* Anchors: while parsing a page we collect every `id="..."` and `<a name="...">`. A link to `#x` or `/other#x` is broken when the target page was scanned and has no such id. `#`, `#top` and router-style `#/route` links are ignored. Only **broken** anchors are listed in the results; the stat card shows how many were checked.

### Scan comparison (`backend/app/services/comparison.py`, `GET /api/scans/{id}/compare`)
Results of two scans are matched by *(resource type, URL)*. In the comparison, **broken** means *Broken* or *Inaccessible* (403/429 are "Unknown" and never count).

| Group | Meaning |
| --- | --- |
| Newly broken | Failing now; was fine before or was not found before |
| Fixed | Failed before; present now and no longer failing |
| Still broken | Failing in both scans |
| New redirects | Redirects now; did not before (or is new) |
| No longer found | Failed before and is not in the current scan |

A warning is shown when the two scans used different crawl settings or scanned a different number of pages, because differences may then reflect coverage rather than real changes.

## API changes (all backwards compatible)

* `POST /api/scans` accepts optional `max_depth` (0–3, default 0) and `max_pages` (1–50, default 10). Existing clients that send only `url` get the old single-page behaviour.
* Scan and result objects gain fields (`pages_scanned`, `pages_discovered`, `images_checked`, `broken_images`, `anchors_checked`, `broken_anchors`; per result `resource_type`, `source_page`, `redirect_chain`, `redirect_loop`). The scan counters `total_links`, `working_count`, ... still count **hyperlinks only**.
* `GET /api/scans` (history) no longer includes each scan's `results` list: crawled scans can be large and the history only needs the counts. Open a scan with `GET /api/scans/{id}` for its results.
* `GET /api/scans/{id}/compare?previous_id=` is new.
* The CSV export keeps its original columns and appends *Resource type, Found on page, Redirect chain, Redirect loop*.

## Safety and scope

Requests are limited to HTTP and HTTPS, reject local and private network destinations (including resolved DNS addresses and every redirect hop), use bounded concurrency, cap timeouts and response sizes, and validate redirect destinations. Crawling never leaves the submitted site (host). Page JavaScript is not executed. Some sites block automated requests; responses such as 403 and 429 are therefore reported as **Unknown**.

## Known limitations

* **JavaScript-rendered content is invisible.** Links, images and ids created by JavaScript are not seen.
* **"Same site" means same hostname.** `example.com` and `www.example.com` are different sites, and the port is ignored (existing MVP rule).
* **robots.txt is not read** and there is no per-site rate limit. Keep the page limit modest on sites you do not own.
* **Normalisation is simple.** `/a` and `/a/` and different query strings count as different pages. Query-string-heavy sites (calendars, filters) can use up the page limit; that is what the limit is for.
* **Scans are synchronous.** The request stays open until the crawl finishes (a 50-page crawl can take minutes) and there is no cancel button or live progress.
* **Anchors:** only anchors that point to pages scanned in this crawl can be verified, and only broken anchors are stored. Fragment links to pages outside the crawl are not checked.
* **Images:** only `<img src>` (and `data-src`) are checked, not `srcset`, `<picture>`, CSS backgrounds or `data:` images. Image checks do not decode the file, so a corrupt file served with an `image/*` type is reported as working.
* **Page failures are not listed separately.** A page that could not be read during the crawl is simply not scanned (it still appears as a checked link with its status).
* **Comparison only matches by URL.** A link whose URL changed shows up as one "no longer found" plus one new link. Scans of the same URL with different crawl settings can be compared, but with the warning above.
* **DNS rebinding:** hostnames are validated before each request, but a malicious DNS server could still change its answer between validation and connection (inherited from the MVP).
* **Link location:** a link used on many pages shows only the first page it was found on.
