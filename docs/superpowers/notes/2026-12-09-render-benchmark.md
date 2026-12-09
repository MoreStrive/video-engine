# Đo tốc độ render (2026-12-09)

Máy: Intel(R) Core(TM) i5-8250U CPU @ 1.60GHz (8 luồng), 16 GB RAM, win32. Mẫu: `studio/fixtures/sample-1min` (60 giây, 1920×1080, 30 fps, H.264 CRF 20).

| concurrency | bundle (giây) | render (giây) | khung/giây | ước tính 20 phút (giờ) |
|---|---|---|---|---|
| 2 | 7.6 | 122.3 | 14.72 | 0.68 |
| 4 | 6.7 | 100.5 | 17.91 | 0.56 |
| 6 | 6.6 | 96.8 | 18.60 | 0.54 |

Nhanh nhất: concurrency 6.

**Kết luận:** Ước tính 0.5 giờ cho video 20 phút, dưới ngưỡng 4 giờ: render trên laptop được.

Ghi chú: ước tính nhân tuyến tính thời gian render của 1 phút; cảnh nặng hơn (nhiều lớp, bản đồ) có thể chậm hơn.
