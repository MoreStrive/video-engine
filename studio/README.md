# Studio (Remotion)

Dựng video từ `episode.json`: composition `Episode` (16:9), `Short` (9:16), still `Thumbnail` và `ContactSheet`, cùng Style Pack `flat-vector` (14 component). Thiết kế: `docs/superpowers/specs/2026-12-09-remotion-studio-design.md`.

## Cài đặt

```bash
cd studio
npm install
npm run make-fixture   # sinh audio giả cho fixture mẫu 1 phút
```

## Lệnh thường dùng

| Lệnh | Việc |
|---|---|
| `npm test` | test vitest (schema, thời gian, cắt Short, phụ đề, registry, pixel) |
| `npm run typecheck` | kiểm tra TypeScript |
| `npm run studio` | mở Remotion Studio để xem fixture và từng component |
| `npm run check-component -- <Tên>` | kiểm tra một component (tsc, props mẫu, ảnh tĩnh, pixel, snapshot) |
| `npm run check-all` | kiểm tra cả 14 component; thêm `-- --update` để ghi lại snapshot khi cố ý đổi hình |
| `npm run build-registry` | sinh `registry.json` và `schema/episode.schema.json` cho backend |
| `npm run check-registry` | báo lỗi nếu hai file trên chưa sinh lại |
| `npm run render -- <episode.json>` | render `renders/long.mp4` trong thư mục episode |
| `npm run render -- <episode.json> --short 6-37 --hook "..."` | render một Short |
| `npm run render -- <episode.json> --thumbnail <thumb.json>` | render thumbnail PNG |
| `npm run render -- <episode.json> --contact-sheet` | render lưới ảnh các cảnh |
| `npm run bench` | đo tốc độ render, ghi `docs/superpowers/notes/2026-12-09-render-benchmark.md` |

## Thêm component mới

1. Tạo `packs/styles/flat-vector/components/<Tên>.tsx`: export default `defineComponent({ meta, schema, Component })`. Dùng `useLayout()` (đơn vị `u`, vùng `safe`), không dùng pixel cứng; chuyển động chỉ theo số khung hình; ngẫu nhiên dùng `random(seed)`.
2. Thêm vào mảng `components` trong `packs/styles/flat-vector/index.ts`.
3. `npm run build-registry`, rồi `npm run check-component -- <Tên>` hai lần (lần đầu ghi snapshot).
4. Commit component, `registry.json` và snapshot.

## Tài nguyên và giấy phép

Đồ vật lấy từ Microsoft Fluent Emoji (MIT), font Inter (OFL), bản đồ us-atlas (ISC): xem `packs/styles/flat-vector/assets/LICENSES.md`. Muốn thêm đồ vật: thêm tên vào `scripts/fluent-list.json`, chạy `npm run fetch-assets` rồi `npm run build-registry`.
Remotion miễn phí cho cá nhân và công ty tối đa 3 người; kiểm tra lại điều khoản khi kênh có doanh thu.
