"""HTTP entry point for the local UCOS backend."""

import os
import json
import hashlib
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse

from app.database import DATA_DIR, connect, initialize_database
from app.pdf_engine import generate_product_pdf, render_first_page_preview
from app.integrations.registry import ADAPTERS, get_adapter
from app.product_schemas import (
    Product,
    Approval,
    ApprovalCreate,
    ApprovalDecision,
    ProductAsset,
    ProductCreate,
    PdfGenerationResult,
    PdfGenerationRequest,
    ProductStatusChange,
    ProductUpdate,
    ProductVersion,
    ProductVersionCreate,
    Listing,
    ListingCreate,
    ResearchSource,
    ResearchSourceCreate,
    Opportunity,
    OpportunityCreate,
    FinancialEntry,
    FinancialEntryCreate,
    ComplianceReview,
    ComplianceReviewUpdate,
    SalesRecord,
    SalesRecordCreate,
    MarketingEvent,
    MarketingEventCreate,
    MarketingEventStatus,
)

APP_NAME = "Universal Commerce OS"
APP_VERSION = "0.1.0"

app = FastAPI(title=APP_NAME, version=APP_VERSION)

# Keep the API local-first. The dashboard dev server is the only browser origin
# allowed during local development; deployments should configure this explicitly.
allowed_origins = os.getenv("UCOS_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.on_event("startup")
def startup() -> None:
    initialize_database()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def row_to_product(row) -> dict:
    return dict(row)


def expire_pending_approvals(connection, product_id: str, now: str) -> None:
    connection.execute(
        """UPDATE approvals SET status = 'EXPIRED', decision_note = 'Product Brief đã thay đổi', decided_at = ?
           WHERE product_id = ? AND status = 'PENDING'""",
        (now, product_id),
    )


def write_audit_event(connection, event_type: str, target_type: str, target_id: str, payload: dict, created_at: str | None = None) -> None:
    connection.execute(
        """INSERT INTO audit_events (id, event_type, target_type, target_id, payload_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (str(uuid.uuid4()), event_type, target_type, target_id,
         json.dumps(payload, ensure_ascii=False, sort_keys=True), created_at or utc_now()),
    )


@app.get("/api/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Report that the backend process is responding."""
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@app.get("/api/products", response_model=list[Product], tags=["products"])
def list_products(limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM products ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [row_to_product(row) for row in rows]


@app.post("/api/products", response_model=Product, status_code=201, tags=["products"])
def create_product(payload: ProductCreate) -> dict:
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Tên sản phẩm không được để trống")
    now = utc_now()
    product_id = str(uuid.uuid4())
    with connect() as connection:
        connection.execute(
            """INSERT INTO products
               (id, name, brief, target_customer, product_format, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'IDEA', ?, ?)""",
            (product_id, payload.name.strip(), payload.brief, payload.target_customer,
             payload.product_format, now, now),
        )
        connection.execute(
            """INSERT INTO product_versions
               (id, product_id, version_number, brief_snapshot, change_note, created_at)
               VALUES (?, ?, 1, ?, 'Khởi tạo sản phẩm', ?)""",
            (str(uuid.uuid4()), product_id, payload.brief, now),
        )
        write_audit_event(connection, "product.created", "product", product_id, {"status": "IDEA"}, now)
        row = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return row_to_product(row)


@app.get("/api/products/{product_id}", response_model=Product, tags=["products"])
def get_product(product_id: str) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    return row_to_product(row)


@app.patch("/api/products/{product_id}", response_model=Product, tags=["products"])
def update_product(product_id: str, payload: ProductUpdate) -> dict:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Không có trường nào cần cập nhật")
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise HTTPException(status_code=422, detail="Tên sản phẩm không được để trống")
    changes["updated_at"] = utc_now()
    assignments = ", ".join(f"{field} = ?" for field in changes)
    with connect() as connection:
        existing = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        content_fields = ("name", "brief", "target_customer", "product_format")
        changed_fields = [
            field for field in content_fields
            if field in changes and changes[field] != existing[field]
        ]
        if not changed_fields:
            return row_to_product(existing)
        result = connection.execute(
            f"UPDATE products SET {assignments} WHERE id = ?",
            (*changes.values(), product_id),
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        if changed_fields:
            latest = connection.execute(
                "SELECT COALESCE(MAX(version_number), 0) FROM product_versions WHERE product_id = ?",
                (product_id,),
            ).fetchone()[0]
            updated_brief = changes.get("brief", existing["brief"])
            connection.execute(
                """INSERT INTO product_versions
                   (id, product_id, version_number, brief_snapshot, change_note, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (str(uuid.uuid4()), product_id, latest + 1, updated_brief,
                 "Cập nhật: " + ", ".join(changed_fields), changes["updated_at"]),
            )
            expire_pending_approvals(connection, product_id, changes["updated_at"])
            write_audit_event(connection, "product.updated", "product", product_id,
                              {"changed_fields": changed_fields}, changes["updated_at"])
        row = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return row_to_product(row)


STATUS_TRANSITIONS = {
    "IDEA": {"DRAFT", "ARCHIVED"},
    "DRAFT": {"QA_PENDING", "REVIEW", "ARCHIVED"},
    "GENERATING": {"QA_PENDING", "DRAFT"},
    "QA_PENDING": {"REVIEW", "DRAFT"},
    "REVIEW": {"DRAFT"},
    "APPROVED": {"ACTIVE", "DRAFT"},
    "ACTIVE": {"ARCHIVED"},
    "ARCHIVED": {"DRAFT"},
}


@app.patch("/api/products/{product_id}/status", response_model=Product, tags=["products"])
def change_product_status(product_id: str, payload: ProductStatusChange) -> dict:
    now = utc_now()
    with connect() as connection:
        row = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        current_status = row["status"]
        if payload.status not in STATUS_TRANSITIONS[current_status]:
            raise HTTPException(
                status_code=409,
                detail=f"Không thể chuyển trạng thái từ {current_status} sang {payload.status}",
            )
        if payload.status == "APPROVED":
            approval = connection.execute(
                "SELECT payload_json, decided_at FROM approvals WHERE product_id = ? AND status = 'APPROVED' ORDER BY decided_at DESC LIMIT 1",
                (product_id,),
            ).fetchone()
            approved_payload = json.loads(approval["payload_json"]) if approval else {}
            current_payload = current_product_snapshot(dict(row))
            approved_snapshot = {key: approved_payload.get(key) for key in current_payload}
            if approval is None or approved_snapshot != current_payload or approval["decided_at"] != row["updated_at"]:
                raise HTTPException(status_code=409, detail="Cần có phê duyệt hợp lệ trước khi duyệt sản phẩm")
        connection.execute(
            "UPDATE products SET status = ?, updated_at = ? WHERE id = ?",
            (payload.status, now, product_id),
        )
        expire_pending_approvals(connection, product_id, now)
        write_audit_event(connection, "product.status_changed", "product", product_id,
                          {"from": current_status, "to": payload.status}, now)
        updated = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return row_to_product(updated)


@app.get("/api/products/{product_id}/versions", response_model=list[ProductVersion], tags=["products"])
def list_product_versions(product_id: str) -> list[dict]:
    with connect() as connection:
        product = connection.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        rows = connection.execute(
            "SELECT * FROM product_versions WHERE product_id = ? ORDER BY version_number DESC",
            (product_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def row_to_asset(row) -> dict:
    asset = dict(row)
    asset["qa_report"] = json.loads(asset["qa_report"])
    asset.pop("relative_path", None)
    return asset


@app.post("/api/products/{product_id}/pdf", response_model=PdfGenerationResult, status_code=201, tags=["products"])
def create_product_pdf(product_id: str, payload: PdfGenerationRequest = PdfGenerationRequest()) -> dict:
    with connect() as connection:
        product = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        version = connection.execute(
            "SELECT * FROM product_versions WHERE product_id = ? ORDER BY version_number DESC LIMIT 1",
            (product_id,),
        ).fetchone()
        if version is None:
            raise HTTPException(status_code=409, detail="Sản phẩm chưa có phiên bản")

    product_data = dict(product)
    output_path = DATA_DIR / "products" / product_id / f"v{version['version_number']}" / f"{payload.template_key}.pdf"
    qa = generate_product_pdf(output_path, product_data, payload.template_key)
    preview_path = output_path.with_suffix(".png")
    preview = render_first_page_preview(output_path, preview_path)
    relative_path = output_path.relative_to(DATA_DIR).as_posix()
    preview_relative_path = preview_path.relative_to(DATA_DIR).as_posix()
    created_at = utc_now()
    asset_id = str(uuid.uuid4())
    preview_asset_id = str(uuid.uuid4())
    file_name = output_path.name
    qa_report = {"status": qa["status"], "checks": qa["checks"], "page_count": qa["page_count"], "template_key": payload.template_key}
    preview_report = {
        "status": preview["status"], "page_count": 1,
        "checks": [
            {"name": "png_signature", "status": "PASS" if preview["status"] == "PASS" else "FAIL", "message": "Preview PNG hợp lệ."},
            {"name": "dimensions", "status": "PASS" if preview["width"] > 100 and preview["height"] > 100 else "FAIL", "message": f"{preview['width']} × {preview['height']} px."},
        ],
        "template_key": payload.template_key,
    }
    with connect() as connection:
        connection.execute(
            """INSERT INTO product_assets
               (id, product_id, version_id, file_name, relative_path, media_type,
                size_bytes, sha256, qa_status, qa_report, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(relative_path) DO UPDATE SET
                 id = excluded.id, size_bytes = excluded.size_bytes, sha256 = excluded.sha256,
                 qa_status = excluded.qa_status, qa_report = excluded.qa_report,
                 created_at = excluded.created_at""",
            (asset_id, product_id, version["id"], file_name, relative_path, "application/pdf",
             qa["size_bytes"], qa["sha256"], qa["status"], json.dumps(qa_report, ensure_ascii=False), created_at),
        )
        connection.execute(
            """INSERT INTO product_assets
               (id, product_id, version_id, file_name, relative_path, media_type,
                size_bytes, sha256, qa_status, qa_report, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(relative_path) DO UPDATE SET
                 id = excluded.id, size_bytes = excluded.size_bytes, sha256 = excluded.sha256,
                 qa_status = excluded.qa_status, qa_report = excluded.qa_report,
                 created_at = excluded.created_at""",
            (preview_asset_id, product_id, version["id"], preview_path.name, preview_relative_path,
             "image/png", preview["size_bytes"], preview["sha256"], preview["status"],
             json.dumps(preview_report, ensure_ascii=False), created_at),
        )
        write_audit_event(connection, "product.pdf_generated", "product", product_id,
                          {"template_key": payload.template_key, "qa_status": qa["status"]}, created_at)
        row = connection.execute(
            "SELECT * FROM product_assets WHERE relative_path = ?", (relative_path,)
        ).fetchone()
        preview_row = connection.execute(
            "SELECT * FROM product_assets WHERE relative_path = ?", (preview_relative_path,)
        ).fetchone()
    return {"asset": row_to_asset(row), "page_count": qa["page_count"], "preview_asset": row_to_asset(preview_row)}


@app.get("/api/products/{product_id}/assets", response_model=list[ProductAsset], tags=["products"])
def list_product_assets(product_id: str) -> list[dict]:
    with connect() as connection:
        product = connection.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        rows = connection.execute(
            "SELECT * FROM product_assets WHERE product_id = ? ORDER BY created_at DESC", (product_id,)
        ).fetchall()
    return [row_to_asset(row) for row in rows]


@app.get("/api/assets/{asset_id}/download", tags=["products"])
def download_asset(asset_id: str) -> FileResponse:
    with connect() as connection:
        row = connection.execute("SELECT * FROM product_assets WHERE id = ?", (asset_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy file")
    base_path = DATA_DIR.resolve()
    file_path = (DATA_DIR / row["relative_path"]).resolve()
    if base_path not in file_path.parents or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File không tồn tại")
    return FileResponse(file_path, media_type=row["media_type"], filename=row["file_name"])


def row_to_listing(row) -> dict:
    listing = dict(row)
    listing["tags"] = json.loads(listing.pop("tags_json"))
    listing["adapter_payload"] = json.loads(listing["adapter_payload"])
    listing["is_supply"] = bool(listing["is_supply"])
    return listing


@app.get("/api/platforms", tags=["platforms"])
def list_platform_adapters() -> list[dict]:
    return [
        {
            "channel": "ETSY",
            "adapter": "Etsy Open API v3 draft mapper",
            "mode": "local draft plan only",
            "network_enabled": False,
            "endpoint_configured": bool(os.getenv("UCOS_ETSY_LISTING_ENDPOINT") or os.getenv("UCOS_ETSY_API_BASE_URL")),
            "shop_id_configured": bool(os.getenv("UCOS_ETSY_SHOP_ID")),
            "api_key_configured": bool(os.getenv("UCOS_ETSY_API_KEY")),
            "oauth_token_configured": bool(os.getenv("UCOS_ETSY_OAUTH_TOKEN")),
            "notes": ["Cần shop_id, taxonomy_id, API key và OAuth listings_w.", "Digital file upload là bước API riêng sau khi tạo draft."],
        },
        {
            "channel": "GUMROAD",
            "adapter": "Gumroad manual/custom endpoint handoff",
            "mode": "local export only",
            "network_enabled": False,
            "custom_endpoint_configured": bool(os.getenv("UCOS_GUMROAD_PRODUCT_ENDPOINT")),
            "notes": ["Có thể xuất dữ liệu để tạo sản phẩm thủ công.", "Custom endpoint có thể cấu hình khi được cung cấp."],
        },
    ]


@app.get("/api/listings", response_model=list[Listing], tags=["listings"])
def list_listings(product_id: str | None = None, channel: str | None = None) -> list[dict]:
    query = "SELECT * FROM listings"
    clauses = []
    params = []
    if product_id:
        clauses.append("product_id = ?")
        params.append(product_id)
    if channel:
        if channel.upper() not in ADAPTERS:
            raise HTTPException(status_code=422, detail="Kênh chưa được hỗ trợ")
        clauses.append("channel = ?")
        params.append(channel.upper())
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY updated_at DESC LIMIT 200"
    with connect() as connection:
        rows = connection.execute(query, params).fetchall()
    return [row_to_listing(row) for row in rows]


@app.post("/api/listings", response_model=Listing, status_code=201, tags=["listings"])
def create_listing(payload: ListingCreate) -> dict:
    with connect() as connection:
        product_row = connection.execute("SELECT id FROM products WHERE id = ?", (payload.product_id,)).fetchone()
        if product_row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        version_row = connection.execute(
            "SELECT id FROM product_versions WHERE product_id = ? ORDER BY version_number DESC LIMIT 1",
            (payload.product_id,),
        ).fetchone()
        if version_row is None:
            raise HTTPException(status_code=409, detail="Sản phẩm chưa có phiên bản")
        asset = None
        if payload.asset_id:
            asset_row = connection.execute(
                "SELECT * FROM product_assets WHERE id = ? AND product_id = ?",
                (payload.asset_id, payload.product_id),
            ).fetchone()
            if asset_row is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy file thuộc sản phẩm này")
            asset = dict(asset_row)
            if asset["media_type"] != "application/pdf":
                raise HTTPException(status_code=422, detail="Listing file phải là PDF")
        now = utc_now()
        listing_id = str(uuid.uuid4())
        tags = list(dict.fromkeys(tag.strip() for tag in payload.tags if tag.strip()))
        listing_data = {
            "id": listing_id,
            "product_id": payload.product_id,
            "version_id": version_row["id"],
            "channel": payload.channel,
            "title": payload.title.strip(),
            "description": payload.description.strip(),
            "tags": tags,
            "price": format(payload.price, ".2f"),
            "currency": payload.currency,
            "taxonomy_id": payload.taxonomy_id,
            "who_made": payload.who_made,
            "when_made": payload.when_made,
            "is_supply": payload.is_supply,
        }
        if payload.channel == "ETSY":
            invalid_tags = [tag for tag in tags if len(tag) > 20]
            if invalid_tags:
                raise HTTPException(status_code=422, detail="Etsy hỗ trợ tối đa 20 ký tự cho mỗi tag")
        adapter_payload = get_adapter(payload.channel).prepare(listing_data, asset)
        connection.execute(
            """INSERT INTO listings
               (id, product_id, version_id, channel, title, description, tags_json, price, currency,
                taxonomy_id, who_made, when_made, is_supply, asset_id, status,
                adapter_payload, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', ?, ?, ?)""",
            (listing_id, payload.product_id, version_row["id"], payload.channel, listing_data["title"],
             listing_data["description"], json.dumps(tags, ensure_ascii=False), listing_data["price"],
             payload.currency, payload.taxonomy_id, payload.who_made, payload.when_made,
             int(payload.is_supply), payload.asset_id,
             json.dumps(adapter_payload, ensure_ascii=False), now, now),
        )
        write_audit_event(connection, "listing.draft_created", "listing", listing_id,
                          {"product_id": payload.product_id, "channel": payload.channel,
                           "network_request_sent": False}, now)
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
    return row_to_listing(row)


@app.get("/api/listings/{listing_id}", response_model=Listing, tags=["listings"])
def get_listing(listing_id: str) -> dict:
    with connect() as connection:
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy listing")
    return row_to_listing(row)


@app.get("/api/listings/{listing_id}/export", tags=["listings"])
def export_listing_payload(listing_id: str) -> JSONResponse:
    with connect() as connection:
        row = connection.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy listing")
    listing = row_to_listing(row)
    return JSONResponse(
        content={"listing_id": listing_id, "channel": listing["channel"], "adapter_payload": listing["adapter_payload"]},
        headers={"Content-Disposition": f'attachment; filename="{listing["channel"].lower()}-listing-{listing_id[:8]}.json"'},
    )


def current_product_snapshot(product: dict) -> dict:
    return {
        "id": product["id"],
        "name": product["name"],
        "brief": product["brief"],
        "target_customer": product["target_customer"],
        "product_format": product["product_format"],
        "status": product["status"],
    }


def row_to_compliance_review(row) -> dict:
    review = dict(row)
    for field in ("asset_rights_confirmed", "platform_policy_reviewed", "claims_checked"):
        review[field] = bool(review[field])
    return review


@app.get("/api/products/{product_id}/compliance", response_model=ComplianceReview | None, tags=["compliance"])
def get_compliance_review(product_id: str) -> dict | None:
    with connect() as connection:
        product = connection.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        latest_version = connection.execute(
            "SELECT id FROM product_versions WHERE product_id = ? ORDER BY version_number DESC LIMIT 1",
            (product_id,),
        ).fetchone()
        if latest_version is None:
            return None
        row = connection.execute(
            "SELECT * FROM compliance_reviews WHERE product_id = ? AND version_id = ?",
            (product_id, latest_version["id"]),
        ).fetchone()
    return row_to_compliance_review(row) if row else None


@app.put("/api/products/{product_id}/compliance", response_model=ComplianceReview, tags=["compliance"])
def save_compliance_review(product_id: str, payload: ComplianceReviewUpdate) -> dict:
    now = utc_now()
    review_id = str(uuid.uuid4())
    ready = all((payload.asset_rights_confirmed, payload.platform_policy_reviewed, payload.claims_checked))
    status = "READY" if ready else "PENDING"
    with connect() as connection:
        product = connection.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        version = connection.execute(
            "SELECT id FROM product_versions WHERE product_id = ? ORDER BY version_number DESC LIMIT 1",
            (product_id,),
        ).fetchone()
        if version is None:
            raise HTTPException(status_code=409, detail="Sản phẩm chưa có phiên bản")
        connection.execute(
            """INSERT INTO compliance_reviews
               (id, product_id, version_id, asset_rights_confirmed, platform_policy_reviewed,
                claims_checked, review_notes, status, reviewed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(product_id, version_id) DO UPDATE SET
                 id = excluded.id, asset_rights_confirmed = excluded.asset_rights_confirmed,
                 platform_policy_reviewed = excluded.platform_policy_reviewed,
                 claims_checked = excluded.claims_checked, review_notes = excluded.review_notes,
                 status = excluded.status, reviewed_at = excluded.reviewed_at""",
            (review_id, product_id, version["id"], int(payload.asset_rights_confirmed),
             int(payload.platform_policy_reviewed), int(payload.claims_checked),
             payload.review_notes, status, now),
        )
        write_audit_event(connection, "compliance.review_saved", "product", product_id,
                          {"version_id": version["id"], "status": status}, now)
        row = connection.execute(
            "SELECT * FROM compliance_reviews WHERE product_id = ? AND version_id = ?",
            (product_id, version["id"]),
        ).fetchone()
    return row_to_compliance_review(row)


def row_to_approval(row) -> dict:
    approval = dict(row)
    approval["payload"] = json.loads(approval.pop("payload_json"))
    return approval


@app.get("/api/approvals", response_model=list[Approval], tags=["approvals"])
def list_approvals(status: str = Query(default="PENDING", pattern="^(PENDING|APPROVED|REJECTED|EXPIRED|ALL)$")) -> list[dict]:
    query = """SELECT approvals.*, products.name AS product_name
               FROM approvals JOIN products ON products.id = approvals.product_id"""
    params: tuple = ()
    if status != "ALL":
        query += " WHERE approvals.status = ?"
        params = (status,)
    query += " ORDER BY approvals.created_at DESC LIMIT 200"
    with connect() as connection:
        rows = connection.execute(query, params).fetchall()
    return [row_to_approval(row) for row in rows]


@app.post("/api/products/{product_id}/approvals", response_model=Approval, status_code=201, tags=["approvals"])
def request_product_approval(product_id: str, payload: ApprovalCreate) -> dict:
    with connect() as connection:
        product_row = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product_row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        product = dict(product_row)
        if product["status"] != "REVIEW":
            raise HTTPException(status_code=409, detail="Chỉ có thể yêu cầu phê duyệt khi sản phẩm ở trạng thái Đang duyệt")
        latest_version = connection.execute(
            "SELECT id FROM product_versions WHERE product_id = ? ORDER BY version_number DESC LIMIT 1",
            (product_id,),
        ).fetchone()
        compliance = connection.execute(
            "SELECT status FROM compliance_reviews WHERE product_id = ? AND version_id = ?",
            (product_id, latest_version["id"]),
        ).fetchone() if latest_version else None
        if compliance is None or compliance["status"] != "READY":
            raise HTTPException(status_code=409, detail="Hoàn tất checklist quyền nội dung, chính sách nền tảng và claim trước khi gửi duyệt")
        pending = connection.execute(
            "SELECT id FROM approvals WHERE product_id = ? AND status = 'PENDING'", (product_id,)
        ).fetchone()
        if pending is not None:
            raise HTTPException(status_code=409, detail="Sản phẩm đã có yêu cầu phê duyệt đang chờ")
        snapshot = current_product_snapshot(product)
        snapshot["request_note"] = payload.note
        payload_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        approval_id = str(uuid.uuid4())
        created_at = utc_now()
        connection.execute(
            """INSERT INTO approvals
               (id, product_id, payload_json, payload_hash, status, decision_note, created_at)
               VALUES (?, ?, ?, ?, 'PENDING', '', ?)""",
            (approval_id, product_id, payload_json, payload_hash, created_at),
        )
        write_audit_event(connection, "approval.requested", "approval", approval_id,
                          {"product_id": product_id, "payload_hash": payload_hash}, created_at)
        row = connection.execute(
            """SELECT approvals.*, products.name AS product_name FROM approvals
               JOIN products ON products.id = approvals.product_id WHERE approvals.id = ?""",
            (approval_id,),
        ).fetchone()
    return row_to_approval(row)


@app.post("/api/approvals/{approval_id}/decision", response_model=Approval, tags=["approvals"])
def decide_approval(approval_id: str, payload: ApprovalDecision) -> dict:
    now = utc_now()
    stale = False
    with connect() as connection:
        approval_row = connection.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)
        ).fetchone()
        if approval_row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy yêu cầu phê duyệt")
        if approval_row["status"] != "PENDING":
            raise HTTPException(status_code=409, detail="Yêu cầu này không còn chờ phê duyệt")
        product_row = connection.execute(
            "SELECT * FROM products WHERE id = ?", (approval_row["product_id"],)
        ).fetchone()
        snapshot = current_product_snapshot(dict(product_row))
        saved_payload = json.loads(approval_row["payload_json"])
        snapshot["request_note"] = saved_payload.get("request_note", "")
        current_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        current_hash = hashlib.sha256(current_json.encode("utf-8")).hexdigest()
        stale = (
            current_hash != approval_row["payload_hash"]
            or product_row["status"] != "REVIEW"
            or product_row["updated_at"] > approval_row["created_at"]
        )
        final_status = "EXPIRED" if stale else payload.status
        connection.execute(
            "UPDATE approvals SET status = ?, decision_note = ?, decided_at = ? WHERE id = ?",
            (final_status, payload.decision_note, now, approval_id),
        )
        if final_status == "APPROVED":
            connection.execute(
                "UPDATE products SET status = 'APPROVED', updated_at = ? WHERE id = ?",
                (now, approval_row["product_id"]),
            )
        write_audit_event(connection, "approval.decided", "approval", approval_id,
                          {"status": final_status, "decision_note": payload.decision_note}, now)
        result_row = connection.execute(
            """SELECT approvals.*, products.name AS product_name FROM approvals
               JOIN products ON products.id = approvals.product_id WHERE approvals.id = ?""",
            (approval_id,),
        ).fetchone()
    if stale:
        raise HTTPException(status_code=409, detail="Product Brief đã thay đổi; yêu cầu phê duyệt được đánh dấu hết hạn")
    return row_to_approval(result_row)


@app.post("/api/products/{product_id}/versions", response_model=ProductVersion, status_code=201, tags=["products"])
def create_product_version(product_id: str, payload: ProductVersionCreate) -> dict:
    now = utc_now()
    version_id = str(uuid.uuid4())
    with connect() as connection:
        product = connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        latest = connection.execute(
            "SELECT COALESCE(MAX(version_number), 0) FROM product_versions WHERE product_id = ?",
            (product_id,),
        ).fetchone()[0]
        version_number = latest + 1
        connection.execute(
            """INSERT INTO product_versions
               (id, product_id, version_number, brief_snapshot, change_note, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (version_id, product_id, version_number, product["brief"], payload.change_note, now),
        )
        connection.execute("UPDATE products SET updated_at = ? WHERE id = ?", (now, product_id))
        write_audit_event(connection, "product.version_created", "product", product_id,
                          {"version_number": version_number, "note": payload.change_note}, now)
        row = connection.execute("SELECT * FROM product_versions WHERE id = ?", (version_id,)).fetchone()
    return dict(row)


@app.get("/api/research/sources", response_model=list[ResearchSource], tags=["research"])
def list_research_sources() -> list[dict]:
    with connect() as connection:
        rows = connection.execute("SELECT * FROM research_sources ORDER BY created_at DESC LIMIT 500").fetchall()
    return [dict(row) for row in rows]


@app.post("/api/research/sources", response_model=ResearchSource, status_code=201, tags=["research"])
def create_research_source(payload: ResearchSourceCreate) -> dict:
    now = utc_now()
    source_id = str(uuid.uuid4())
    accessed_at = payload.accessed_at or now
    with connect() as connection:
        connection.execute(
            """INSERT INTO research_sources
               (id, title, url, source_type, evidence_note, accessed_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (source_id, payload.title.strip(), payload.url.strip(), payload.source_type,
             payload.evidence_note.strip(), accessed_at, now),
        )
        write_audit_event(connection, "research.source_created", "research_source", source_id, {"url": payload.url}, now)
        row = connection.execute("SELECT * FROM research_sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row)


def row_to_opportunity(row) -> dict:
    opportunity = dict(row)
    opportunity["evidence_source_ids"] = json.loads(opportunity["evidence_source_ids"])
    return opportunity


@app.get("/api/research/opportunities", response_model=list[Opportunity], tags=["research"])
def list_opportunities() -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM opportunities ORDER BY weighted_score DESC, created_at DESC LIMIT 500"
        ).fetchall()
    return [row_to_opportunity(row) for row in rows]


@app.post("/api/research/opportunities", response_model=Opportunity, status_code=201, tags=["research"])
def create_opportunity(payload: OpportunityCreate) -> dict:
    source_ids = list(dict.fromkeys(payload.evidence_source_ids))
    score = round(
        payload.demand_score * 0.25
        + payload.competition_score * 0.20
        + payload.profitability_score * 0.25
        + payload.producibility_score * 0.15
        + payload.scalability_score * 0.15,
        2,
    )
    now = utc_now()
    opportunity_id = str(uuid.uuid4())
    with connect() as connection:
        if source_ids:
            placeholders = ",".join("?" for _ in source_ids)
            found = connection.execute(
                f"SELECT COUNT(*) FROM research_sources WHERE id IN ({placeholders})", source_ids
            ).fetchone()[0]
            if found != len(source_ids):
                raise HTTPException(status_code=422, detail="Một hoặc nhiều nguồn bằng chứng không tồn tại")
        connection.execute(
            """INSERT INTO opportunities
               (id, name, hypothesis, demand_score, competition_score, profitability_score,
                producibility_score, scalability_score, weighted_score, evidence_source_ids,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (opportunity_id, payload.name.strip(), payload.hypothesis, payload.demand_score,
             payload.competition_score, payload.profitability_score, payload.producibility_score,
             payload.scalability_score, score, json.dumps(source_ids), now, now),
        )
        write_audit_event(connection, "research.opportunity_scored", "opportunity", opportunity_id, {"weighted_score": score}, now)
        row = connection.execute("SELECT * FROM opportunities WHERE id = ?", (opportunity_id,)).fetchone()
    return row_to_opportunity(row)


@app.get("/api/finance/entries", response_model=list[FinancialEntry], tags=["finance"])
def list_financial_entries(limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM financial_entries ORDER BY occurred_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/finance/entries", response_model=FinancialEntry, status_code=201, tags=["finance"])
def create_financial_entry(payload: FinancialEntryCreate) -> dict:
    now = utc_now()
    entry_id = str(uuid.uuid4())
    occurred_at = payload.occurred_at or now
    amount = format(payload.amount, ".2f")
    with connect() as connection:
        connection.execute(
            """INSERT INTO financial_entries
               (id, entry_type, amount, currency, category, description, occurred_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (entry_id, payload.entry_type, amount, payload.currency, payload.category.strip(),
             payload.description.strip(), occurred_at, now),
        )
        write_audit_event(
            connection, "finance.entry_created", "financial_entry", entry_id,
            {"entry_type": payload.entry_type, "amount": amount, "currency": payload.currency}, now,
        )
        row = connection.execute("SELECT * FROM financial_entries WHERE id = ?", (entry_id,)).fetchone()
    return dict(row)


@app.get("/api/finance/summary", tags=["finance"])
def finance_summary() -> list[dict]:
    from decimal import Decimal

    with connect() as connection:
        rows = connection.execute(
            "SELECT entry_type, currency, amount FROM financial_entries"
        ).fetchall()
    totals: dict[str, dict[str, Decimal]] = {}
    for row in rows:
        currency = row["currency"]
        totals.setdefault(currency, {"REVENUE": Decimal("0"), "EXPENSE": Decimal("0")})
        totals[currency][row["entry_type"]] += Decimal(row["amount"])
    return [
        {
            "currency": currency,
            "revenue": format(values["REVENUE"], ".2f"),
            "expenses": format(values["EXPENSE"], ".2f"),
            "net": format(values["REVENUE"] - values["EXPENSE"], ".2f"),
        }
        for currency, values in sorted(totals.items())
    ]


@app.get("/api/dashboard/summary", tags=["dashboard"])
def dashboard_summary() -> dict:
    with connect() as connection:
        product_count = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        active_workflows = connection.execute(
            "SELECT COUNT(*) FROM products WHERE status NOT IN ('ACTIVE', 'ARCHIVED')"
        ).fetchone()[0]
        approval_count = connection.execute(
            "SELECT COUNT(*) FROM approvals WHERE status = 'PENDING'"
        ).fetchone()[0]
        listing_count = connection.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        latest_products = connection.execute(
            "SELECT id, name, status, updated_at FROM products ORDER BY updated_at DESC LIMIT 5"
        ).fetchall()
    return {
        "products": product_count,
        "active_workflows": active_workflows,
        "pending_approvals": approval_count,
        "listing_drafts": listing_count,
        "recent_products": [dict(row) for row in latest_products],
    }


@app.get("/api/audit", tags=["audit"])
def list_audit_events(limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    events = []
    for row in rows:
        event = dict(row)
        event["payload"] = json.loads(event.pop("payload_json"))
        events.append(event)
    return events


def row_to_sales_record(row) -> dict:
    record = dict(row)
    record["net_revenue"] = format(
        Decimal(record["gross_revenue"]) - Decimal(record["platform_fees"]) - Decimal(record["refunds"]),
        ".2f",
    )
    return record


@app.get("/api/sales/records", response_model=list[SalesRecord], tags=["sales"])
def list_sales_records(limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM sales_records ORDER BY occurred_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [row_to_sales_record(row) for row in rows]


@app.post("/api/sales/records", response_model=SalesRecord, status_code=201, tags=["sales"])
def create_sales_record(payload: SalesRecordCreate) -> dict:
    now = utc_now()
    record_id = str(uuid.uuid4())
    occurred_at = payload.occurred_at or now
    gross = format(payload.gross_revenue, ".2f")
    fees = format(payload.platform_fees, ".2f")
    refunds = format(payload.refunds, ".2f")
    product_id = payload.product_id
    with connect() as connection:
        if product_id:
            product = connection.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
            if product is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
        if payload.listing_id:
            listing = connection.execute("SELECT product_id FROM listings WHERE id = ?", (payload.listing_id,)).fetchone()
            if listing is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy listing")
            if product_id and listing["product_id"] != product_id:
                raise HTTPException(status_code=422, detail="Listing không thuộc sản phẩm đã chọn")
            product_id = listing["product_id"]
        connection.execute(
            """INSERT INTO sales_records
               (id, product_id, listing_id, channel, units, gross_revenue, platform_fees,
                refunds, currency, note, occurred_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (record_id, product_id, payload.listing_id, payload.channel, payload.units,
             gross, fees, refunds, payload.currency, payload.note.strip(), occurred_at, now),
        )
        write_audit_event(connection, "sales.record_imported", "sales_record", record_id,
                          {"channel": payload.channel, "units": payload.units, "currency": payload.currency}, now)
        row = connection.execute("SELECT * FROM sales_records WHERE id = ?", (record_id,)).fetchone()
    return row_to_sales_record(row)


@app.get("/api/analytics/sales", tags=["analytics"])
def sales_analytics() -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT channel, currency, units, gross_revenue, platform_fees, refunds FROM sales_records"
        ).fetchall()
    totals: dict[str, dict[str, Decimal | int]] = {}
    for row in rows:
        currency = row["currency"]
        values = totals.setdefault(currency, {
            "units": 0, "gross_revenue": Decimal("0"),
            "platform_fees": Decimal("0"), "refunds": Decimal("0"),
        })
        values["units"] += row["units"]
        values["gross_revenue"] += Decimal(row["gross_revenue"])
        values["platform_fees"] += Decimal(row["platform_fees"])
        values["refunds"] += Decimal(row["refunds"])
    return [
        {
            "currency": currency,
            "units": values["units"],
            "gross_revenue": format(values["gross_revenue"], ".2f"),
            "platform_fees": format(values["platform_fees"], ".2f"),
            "refunds": format(values["refunds"], ".2f"),
            "net_revenue": format(values["gross_revenue"] - values["platform_fees"] - values["refunds"], ".2f"),
        }
        for currency, values in sorted(totals.items())
    ]


@app.get("/api/marketing/events", response_model=list[MarketingEvent], tags=["marketing"])
def list_marketing_events(limit: int = Query(default=200, ge=1, le=500)) -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM marketing_events ORDER BY scheduled_at LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/marketing/events", response_model=MarketingEvent, status_code=201, tags=["marketing"])
def create_marketing_event(payload: MarketingEventCreate) -> dict:
    now = utc_now()
    event_id = str(uuid.uuid4())
    with connect() as connection:
        connection.execute(
            """INSERT INTO marketing_events
               (id, title, channel, event_type, scheduled_at, status, notes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'PLANNED', ?, ?, ?)""",
            (event_id, payload.title.strip(), payload.channel, payload.event_type,
             payload.scheduled_at, payload.notes.strip(), now, now),
        )
        write_audit_event(connection, "marketing.event_created", "marketing_event", event_id,
                          {"channel": payload.channel, "event_type": payload.event_type}, now)
        row = connection.execute("SELECT * FROM marketing_events WHERE id = ?", (event_id,)).fetchone()
    return dict(row)


@app.patch("/api/marketing/events/{event_id}/status", response_model=MarketingEvent, tags=["marketing"])
def update_marketing_event_status(event_id: str, payload: MarketingEventStatus) -> dict:
    now = utc_now()
    with connect() as connection:
        existing = connection.execute("SELECT * FROM marketing_events WHERE id = ?", (event_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sự kiện marketing")
        connection.execute(
            "UPDATE marketing_events SET status = ?, updated_at = ? WHERE id = ?",
            (payload.status, now, event_id),
        )
        write_audit_event(connection, "marketing.event_status_changed", "marketing_event", event_id,
                          {"from": existing["status"], "to": payload.status}, now)
        row = connection.execute("SELECT * FROM marketing_events WHERE id = ?", (event_id,)).fetchone()
    return dict(row)


@app.get("/api/optimization/recommendations", tags=["optimization"])
def optimization_recommendations() -> list[dict]:
    recommendations = []
    with connect() as connection:
        products = connection.execute("SELECT id, name, status FROM products ORDER BY updated_at DESC").fetchall()
        for product in products:
            if product["status"] == "ARCHIVED":
                continue
            current_version = connection.execute(
                "SELECT id FROM product_versions WHERE product_id = ? ORDER BY version_number DESC LIMIT 1",
                (product["id"],),
            ).fetchone()
            version_id = current_version["id"] if current_version else None
            asset = connection.execute(
                "SELECT id FROM product_assets WHERE product_id = ? AND version_id = ? AND media_type = 'application/pdf' LIMIT 1",
                (product["id"], version_id),
            ).fetchone()
            listing = connection.execute(
                "SELECT id FROM listings WHERE product_id = ? AND version_id = ? LIMIT 1",
                (product["id"], version_id),
            ).fetchone()
            pending_approval = connection.execute(
                "SELECT id FROM approvals WHERE product_id = ? AND status = 'PENDING' LIMIT 1",
                (product["id"],),
            ).fetchone()
            if not asset:
                recommendations.append({
                    "id": f"pdf:{product['id']}", "priority": "HIGH", "rule": "missing_pdf",
                    "title": f"Tạo file PDF cho {product['name']}",
                    "reason": "Sản phẩm chưa có PDF để preview hoặc đưa vào listing draft.",
                    "href": f"/products/{product['id']}",
                })
            if product["status"] == "REVIEW" and not pending_approval:
                recommendations.append({
                    "id": f"approval:{product['id']}", "priority": "MEDIUM", "rule": "review_ready",
                    "title": f"Hoàn tất checklist và gửi duyệt {product['name']}",
                    "reason": "Sản phẩm đang ở trạng thái review nhưng chưa có yêu cầu duyệt chờ.",
                    "href": f"/products/{product['id']}",
                })
            if asset and not listing:
                recommendations.append({
                    "id": f"listing:{product['id']}", "priority": "MEDIUM", "rule": "missing_listing",
                    "title": f"Chuẩn bị listing draft cho {product['name']}",
                    "reason": "Đã có PDF nhưng chưa có adapter listing draft.",
                    "href": "/listings",
                })
    return recommendations
