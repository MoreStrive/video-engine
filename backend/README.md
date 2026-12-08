# Video Engine backend

Lõi Python điều phối pipeline video: cấu hình kênh, state machine, cổng duyệt, hàng đợi job, ngân sách và audit. Thiết kế: `docs/superpowers/specs/2026-12-08-video-engine-design.md`.

## Cài đặt

```bash
cd backend
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
```

## Kiểm thử

```bash
cd backend && .venv/Scripts/python -m pytest -v
```

## Dùng

Kiểm tra mọi Profile và Pack trong repo:

```bash
cd backend && .venv/Scripts/python -m engine validate
```

Chạy thử trọn một episode bằng worker giả (không tốn tiền, không gọi mạng; mọi cổng được tự duyệt với `decided_by=dry-run`):

```bash
cd backend && .venv/Scripts/python -m engine dry-run --channel example-channel
```

Dữ liệu dry run nằm ở `storage/dry-run/` (đã gitignore). Dry run luôn dùng `storage/dry-run/` trừ khi truyền `--storage <thư mục>`; biến môi trường `ENGINE_STORAGE_DIR` không ảnh hưởng đến lệnh này.

## Thêm kênh mới

1. Tạo `channels/<slug>/profile.yaml` (chép từ `channels/example-channel/`; `id` phải trùng tên thư mục).
2. Chạy `validate`, rồi `dry-run --channel <slug>`.

Không cần sửa code engine.
