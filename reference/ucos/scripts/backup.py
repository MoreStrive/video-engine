"""Create a consistent SQLite and product-file backup archive."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / "storage"
DATABASE = STORAGE / "ucos.sqlite3"
PRODUCT_FILES = STORAGE / "products"
BACKUPS = STORAGE / "backups"


def create_backup() -> Path:
    if not DATABASE.is_file():
        raise FileNotFoundError(f"Không tìm thấy database: {DATABASE}")
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archive_path = BACKUPS / f"ucos-backup-{stamp}.zip"
    with tempfile.TemporaryDirectory(prefix="ucos-backup-") as temp_dir:
        snapshot_db = Path(temp_dir) / "ucos.sqlite3"
        with sqlite3.connect(DATABASE) as source, sqlite3.connect(snapshot_db) as target:
            source.backup(target)
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(snapshot_db, "database/ucos.sqlite3")
            if PRODUCT_FILES.exists():
                for path in PRODUCT_FILES.rglob("*"):
                    if path.is_file():
                        archive.write(path, Path("products") / path.relative_to(PRODUCT_FILES))
    return archive_path


if __name__ == "__main__":
    output = create_backup()
    print(f"Backup created: {output}")
