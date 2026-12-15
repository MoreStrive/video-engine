"""Restore a UCOS backup archive after creating a safety backup."""

import argparse
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tempfile
import zipfile

from backup import DATABASE, PRODUCT_FILES, create_backup


def restore_backup(archive_path: Path) -> Path:
    archive_path = archive_path.expanduser().resolve(strict=True)
    if not zipfile.is_zipfile(archive_path):
        raise ValueError("File restore không phải ZIP hợp lệ")

    with zipfile.ZipFile(archive_path) as archive, tempfile.TemporaryDirectory(prefix="ucos-restore-") as temp_dir:
        members = archive.infolist()
        allowed = set()
        for member in members:
            if "\\" in member.filename:
                raise ValueError("Archive chứa dấu phân cách đường dẫn không hợp lệ")
            path = PurePosixPath(member.filename)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("Archive chứa đường dẫn không an toàn")
            if member.filename != "database/ucos.sqlite3" and not member.filename.startswith("products/"):
                raise ValueError(f"Archive chứa đường dẫn ngoài phạm vi: {member.filename}")
            if member.filename == "database/ucos.sqlite3":
                allowed.add(member.filename)
        if "database/ucos.sqlite3" not in allowed:
            raise ValueError("Archive thiếu database/ucos.sqlite3")

        staging = Path(temp_dir)
        archive.extractall(staging)
        staged_db = staging / "database" / "ucos.sqlite3"
        with sqlite3.connect(staged_db) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"Database restore không hợp lệ: {integrity}")

        safety_backup = create_backup() if DATABASE.exists() else None
        DATABASE.parent.mkdir(parents=True, exist_ok=True)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(DATABASE) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copy2(staged_db, DATABASE)

        staged_products = staging / "products"
        if staged_products.is_dir():
            PRODUCT_FILES.mkdir(parents=True, exist_ok=True)
            for source in staged_products.rglob("*"):
                relative = source.relative_to(staged_products)
                target = PRODUCT_FILES / relative
                if source.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
        return safety_backup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Restore UCOS storage from a backup ZIP")
    parser.add_argument("archive", type=Path, help="Path to a UCOS backup ZIP")
    args = parser.parse_args()
    safety_backup = restore_backup(args.archive)
    if safety_backup:
        print(f"Restore completed. Previous state saved to: {safety_backup}")
    else:
        print("Restore completed. No previous database existed to back up.")
