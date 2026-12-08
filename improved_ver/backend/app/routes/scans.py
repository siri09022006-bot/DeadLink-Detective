import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session, selectinload

from ..database import SessionLocal
from ..models import LinkResult, Scan
from ..schemas import ComparisonOut, ScanOut, ScanRequest, ScanSummaryOut
from ..services.comparison import compare_scans
from ..services.crawler import crawl_site
from ..services.fetcher import fetch_page
from ..services.link_checker import FAILING, check_links
from ..services.url_validator import validate_public_url

router = APIRouter(prefix="/api/scans", tags=["scans"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


RESULT_FIELDS = ("url", "link_type", "http_status", "classification", "final_url", "error_message",
                 "resource_type", "source_page", "redirect_chain", "redirect_loop")


def to_result_row(item: dict) -> LinkResult:
    """Build a LinkResult from a checker dict, ignoring unknown keys and defaulting new ones."""
    values = {name: item.get(name) for name in RESULT_FIELDS}
    values["resource_type"] = values["resource_type"] or "Link"
    values["redirect_loop"] = bool(values["redirect_loop"])
    return LinkResult(**values)


def load_scan(db: Session, scan_id: int) -> Scan | None:
    return db.query(Scan).options(selectinload(Scan.results)).filter(Scan.scan_id == scan_id).first()


@router.post("", response_model=ScanOut, status_code=201)
async def create_scan(request: ScanRequest, db: Session = Depends(get_db)):
    submitted = str(request.url)
    validate_public_url(submitted)
    crawl = await crawl_site(submitted, request.max_depth, request.max_pages, fetch=fetch_page)
    checked = await check_links(crawl.links + crawl.images)  # one bad URL never aborts this call
    results = checked + crawl.broken_anchors

    def of_type(kind: str) -> list[dict]:
        return [item for item in results if (item.get("resource_type") or "Link") == kind]

    links, images = of_type("Link"), of_type("Image")
    counts = {name: sum(item["classification"] == name for item in links) for name in
              ("Working", "Redirected", "Broken", "Inaccessible", "Unknown")}
    scan = Scan(submitted_url=submitted, total_links=len(links), working_count=counts["Working"],
                redirected_count=counts["Redirected"], broken_count=counts["Broken"],
                inaccessible_count=counts["Inaccessible"], unknown_count=counts["Unknown"],
                crawl_depth=request.max_depth, max_pages=request.max_pages,
                pages_discovered=crawl.pages_discovered, pages_scanned=crawl.pages_scanned,
                images_checked=len(images), broken_images=sum(item["classification"] in FAILING for item in images),
                anchors_checked=crawl.anchors_checked, broken_anchors=len(crawl.broken_anchors))
    scan.results = [to_result_row(item) for item in results]
    db.add(scan)
    db.commit()
    db.refresh(scan)
    return load_scan(db, scan.scan_id)


@router.get("", response_model=list[ScanSummaryOut])
def list_scans(db: Session = Depends(get_db)):
    # Result rows are not loaded here: crawled scans can be large and the history only needs the counts.
    return db.query(Scan).order_by(Scan.scan_date.desc(), Scan.scan_id.desc()).limit(100).all()


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = load_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    return scan


@router.delete("/{scan_id}", status_code=204)
def delete_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    db.delete(scan)
    db.commit()
    return Response(status_code=204)


@router.get("/{scan_id}/compare", response_model=ComparisonOut)
def compare_with_previous(scan_id: int, previous_id: int | None = None, db: Session = Depends(get_db)):
    """Compare a scan with an earlier one (default: the most recent earlier scan of the same URL)."""
    current = load_scan(db, scan_id)
    if not current:
        raise HTTPException(status_code=404, detail="Scan not found.")
    if previous_id is None:
        previous = (db.query(Scan.scan_id).filter(Scan.submitted_url == current.submitted_url, Scan.scan_id < scan_id)
                    .order_by(Scan.scan_id.desc()).first())
        previous_id = previous[0] if previous else None
    elif previous_id == scan_id:
        raise HTTPException(status_code=400, detail="Choose a different scan to compare with.")
    if previous_id is None:
        return {"current_scan_id": scan_id, "current_date": current.scan_date}
    older = load_scan(db, previous_id)
    if not older:
        raise HTTPException(status_code=404, detail="The scan to compare with was not found.")
    return {"current_scan_id": scan_id, "previous_scan_id": previous_id, "current_date": current.scan_date,
            "previous_date": older.scan_date, **compare_scans(current, older)}


def format_chain(chain: list | None) -> str:
    return " -> ".join(f"{hop['url']} [{hop['status'] or 'loop'}]" for hop in chain) if chain else ""


@router.get("/{scan_id}/export")
def export_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = load_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Original URL", "Extracted hyperlink", "Link type", "HTTP status", "Classification", "Final URL", "Error details",
                     "Resource type", "Found on page", "Redirect chain", "Redirect loop"])
    for item in scan.results:
        writer.writerow([scan.submitted_url, item.url, item.link_type, item.http_status or "", item.classification, item.final_url or "", item.error_message or "",
                         item.resource_type, item.source_page or "", format_chain(item.redirect_chain),
                         "Yes" if item.redirect_loop else ""])
    return Response(content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="deadlink-scan-{scan_id}.csv"'})
