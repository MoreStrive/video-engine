# Remotion studio (sub-project 3)

Spec con của `2026-12-08-video-engine-design.md` (mục 5.3, 8, 11, 14). Khi hai tài liệu mâu thuẫn, tài liệu này thắng cho phạm vi `studio/`.

## 1. Mục tiêu

Dựng `studio/`: các composition lõi, Style Pack `flat-vector` với 14 component, công cụ `check-component`, lệnh render, và đo tốc độ render trên laptop (i5-8250U, 4 nhân/8 luồng, không GPU rời).

**Hoàn thành khi:**
1. `npm test`, `npm run typecheck` và `npm run check-all` đều qua.
2. `npm run render -- fixtures/sample-1min/episode.json` ra `long.mp4` 1920×1080, 30 fps, thời lượng lệch audio không quá ±0,5 giây.
3. Render được 1 Short (1080×1920) và 1 Thumbnail (1280×720 PNG) từ cùng fixture.
4. `npm run bench` ghi kết quả vào `docs/superpowers/notes/2026-12-09-render-benchmark.md`, kèm ước tính cho video 20 phút và kết luận có cần render từ xa không.

**Ngoài phạm vi:** ghim phiên bản pack khi render lại (backend, sub-project 4/5), ComponentAuthor (sub-project 4), RenderWorker phía Python (sub-project 4).

## 2. Quyết định đã chốt

- **Nguồn sự thật là studio.** Mỗi component tự khai báo `meta` (tên, mô tả, `aspects`, `fullBleed`, `exampleProps`) và `schema` (zod) ngay trong file. `npm run build-registry` sinh `packs/styles/<pack>/registry.json` và `schema/episode.schema.json` (JSON Schema). Backend chỉ đọc hai file này. Không viết lại schema bằng Python.
- **Đồ họa kết hợp:** khung cảnh, nền, chữ, bản đồ, chuyển động vẽ bằng code (SVG + React). Đồ vật lấy từ Microsoft Fluent Emoji bản Flat (MIT), khoảng 150 hình chọn lọc, lưu `assets/fluent/<slug>.svg` với `assets/fluent/manifest.json`. Thiếu hình thì vẽ bằng code.
- **Font:** Inter (OFL), file trong `assets/fonts/`, nạp bằng `@remotion/fonts`.
- **Bản đồ:** `us-atlas` (ISC) đổi sẵn thành `assets/maps/us-states.json` (mỗi bang: mã, tên, path SVG đã chiếu bằng `geoAlbersUsa`). Lúc render không tính lại chiếu bản đồ.
- **Render qua CLI script**, không chạy server render.

## 3. Cấu trúc thư mục

```
studio/
├── package.json, tsconfig.json, remotion.config.ts, vitest.config.ts
├── src/index.ts            registerRoot
├── src/Root.tsx            đăng ký Episode, Short, Thumbnail, ContactSheet, ComponentPreview
├── core/
│   ├── schema/             episode.ts (zod), words.ts
│   ├── layout.tsx          LayoutProvider, useLayout()
│   ├── timing.ts           secToFrames, sceneFrames, musicVolumeAt
│   ├── pack.ts             kiểu StyleComponent, tra component theo tên
│   ├── fallback-frame.tsx  khung dọc dự phòng
│   └── compositions/       Episode.tsx, Short.tsx, Thumbnail.tsx, ContactSheet.tsx, ComponentPreview.tsx
├── packs/styles/flat-vector/
│   ├── tokens.ts, index.ts, thumbnail.tsx, registry.json (sinh ra)
│   ├── components/*.tsx
│   └── assets/fonts/, fluent/, maps/, LICENSES.md
├── schema/episode.schema.json    (sinh ra)
├── scripts/                build-registry.ts, check-component.ts, render.ts, bench.ts,
│                           fetch-assets.ts, build-map.ts, make-fixture.ts
├── fixtures/sample-1min/   episode.json, words.json (audio sinh bởi make-fixture)
├── snapshots/<component>/  PNG chuẩn cho so sánh
└── out/                    (gitignore) kết quả check và render
```

## 4. Định dạng `episode.json` (version 1)

```jsonc
{
  "version": 1,
  "style": "flat-vector",
  "fps": 30,
  "audio": {
    "narration": "voice/narration.wav",      // tương đối với thư mục episode
    "words": "voice/words.json",
    "music": "music/bed.mp3"                  // tùy chọn
  },
  "chapters": [{ "title": "The Cutoff", "start": 0 }],
  "captions": true,
  "duration": 60.0,                            // giây, bằng độ dài narration
  "scenes": [
    {
      "id": "s1",
      "start": 0.0, "end": 6.5,               // giây
      "transition": "fade",                    // cut | fade | slide
      "layers": [
        { "component": "BackdropSet", "props": { "scene": "street" } },
        { "component": "VehicleSet", "props": { "object": "school-bus", "motion": "drive-in" } }
      ]
    }
  ]
}
```

`words.json`: `[{ "word": "Every", "start": 0.12, "end": 0.38 }]`.

**Quy tắc kiểm tra** (zod, cũng có trong JSON Schema nếu diễn tả được):
- Cảnh liên tiếp, không chồng và không hở: `scenes[0].start == 0`, `scenes[i].start == scenes[i-1].end`, `scenes[-1].end == duration` (dung sai 1 ms).
- `end > start`. Mỗi cảnh có ít nhất 1 lớp.
- `component` phải có trong pack; `props` phải qua schema của component đó. Kiểm tra theo pack nằm trong `validateEpisode(spec, pack)`, chạy trong `render.ts`, vì JSON Schema tĩnh chỉ kiểm tra được dạng chung.
- `chapters` tăng dần, chương đầu bắt đầu từ 0.

## 5. Bố cục và quy tắc component

- `LayoutContext`: `width`, `height`, `aspect` (`"16:9"` | `"9:16"`), `u` = 1% cạnh ngắn, `safe` = hình chữ nhật vùng an toàn (16:9: 5% mỗi cạnh; 9:16: trái/phải 6%, trên 12%, dưới 18% để chừa giao diện Shorts).
- Component vẽ theo `u` và `safe`, không dùng pixel cứng. Chữ co bằng `fitText` của `@remotion/layout-utils`.
- Chuyển động chỉ phụ thuộc `useCurrentFrame()`; ngẫu nhiên dùng `random(seed)` của Remotion; không gọi mạng; tài nguyên qua `staticFile()`.
- Mỗi file component export `meta`, `schema`, và component mặc định. `meta.aspects` liệt kê tỷ lệ hỗ trợ; khi dựng Short, lớp không hỗ trợ `9:16` được bọc trong `FallbackFrame` (bản mờ phóng to làm nền, bản gốc 16:9 đặt giữa).
- `meta.fullBleed: true` cho component nền (BackdropSet) để bỏ kiểm tra mép.

## 6. Composition

| Tên | Kích thước | Đầu vào (`inputProps`) | Ghi chú |
|---|---|---|---|
| `Episode` | 1920×1080 | `{ spec, words }` | Cảnh nối bằng `Series`, chuyển cảnh 12 khung; thẻ chương hiện 2,5 giây đầu mỗi chương; `Captions` nếu `captions`; nhạc nền theo `musicVolumeAt` |
| `Short` | 1080×1920 | `{ spec, words, range: [start, end], hook? }` | Cắt cảnh trong khoảng, cắt bớt cảnh ở mép; `hook` là chữ to 2 giây đầu |
| `Thumbnail` | 1280×720 | `{ headline, object, accent? }` | Still, dùng `thumbnail.tsx` của pack |
| `ContactSheet` | 1920×(theo số cảnh) | `{ spec }` | Still, lưới 4 cột, mỗi ô là khung ở giữa cảnh (`Freeze`), có nhãn id và giờ |
| `ComponentPreview` | theo `aspect` | `{ component, props, aspect, durationInFrames }` | Dùng cho `check-component` |

Thời lượng `Episode`/`Short` tính bằng `calculateMetadata` từ `spec.duration` hoặc `range`.

**Giảm nhạc nền** `musicVolumeAt(t, words)`: 0,12 khi `t` nằm trong một từ nới thêm 0,25 giây hai phía, 0,35 khi không; chuyển tuyến tính trong 0,3 giây. Hàm thuần, có test.

## 7. Style Pack `flat-vector`: 14 component

| Component | Việc | Props chính |
|---|---|---|
| ChapterCard | Thẻ chương giữa màn | `number`, `title` |
| TitleCard | Tiêu đề lớn, phụ đề nhỏ | `title`, `subtitle?` |
| LabeledObjectScene | 1–4 đồ vật Fluent có nhãn | `items: [{object, label}]` |
| USMap | Bản đồ bang, tô màu, nhãn | `highlight: [state]`, `labels?`, `mode: fill\|pulse` |
| Timeline | Mốc thời gian chạy ngang | `events: [{year, label}]` |
| StatNumber | Số đếm lên, đơn vị, chú thích | `value`, `prefix?`, `suffix?`, `caption` |
| Comparison | Hai cột so sánh | `left`, `right` (mỗi cột: `title`, `object?`, `points[]`) |
| Quote | Trích dẫn có nguồn | `text`, `source` |
| RankList | Danh sách xếp hạng hiện dần | `items: [{rank, label, value?}]` |
| BackdropSet | Nền: street, interior, sky, sea, rail | `scene` |
| VehicleSet | Phương tiện chuyển động | `object`, `motion: drive-in\|drive-through\|idle` |
| PeopleSilhouettes | Nhóm bóng người | `count`, `arrangement: row\|crowd` |
| CalloutArrow | Mũi tên và nhãn chỉ vào điểm | `target: {x, y}` (theo % khung), `label` |
| Captions | Phụ đề theo `words` | `style: bar\|karaoke` (lấy `words` từ context) |

`object` là enum các slug trong `assets/fluent/manifest.json`. `tokens.ts` giữ màu (nền kem, chữ đậm, 1 màu nhấn mỗi kênh có thể ghi đè), font, thời lượng chuyển cảnh.

## 8. Script

- `fetch-assets`: tải Fluent Emoji Flat theo danh sách slug trong `scripts/fluent-list.json` và font Inter; ghi `manifest.json` và `LICENSES.md`. Chạy một lần, kết quả commit vào git.
- `build-map`: `us-atlas` + `d3-geo` → `assets/maps/us-states.json`.
- `build-registry`: nạp pack, sinh `registry.json` (tên, mô tả, aspects, fullBleed, `propsSchema` qua `zod-to-json-schema`, exampleProps) và `schema/episode.schema.json`. `npm run check-registry` báo lỗi nếu file commit khác bản sinh ra.
- `check-component <name> [--update]`: `tsc --noEmit`; `schema.parse(exampleProps)`; bundle một lần rồi `renderStill` ở 10%, 50%, 90% × mỗi aspect; kiểm tra pixel: khung trống (độ lệch chuẩn độ sáng < 4) và nội dung ở dải mép 1,5% (bỏ qua nếu `fullBleed`); so với `snapshots/<name>/` bằng `pixelmatch` (lệch > 0,5% điểm ảnh là lỗi). PNG ghi vào `out/check/<name>/`. `check-all` chạy cho mọi component.
- `make-fixture`: sinh `fixtures/sample-1min/voice/narration.wav` (60 giây, tiếng ồn nhỏ đều để ffprobe đo được) và `fixtures/sample-1min/music/bed.wav` (sóng sin nhỏ). Hai file này không commit (gitignore), sinh lại khi cần; `episode.json` của fixture trỏ `music` tới `music/bed.wav`.
- `render <episode.json> [--short <start>-<end>] [--hook "..."] [--thumbnail] [--out <dir>]`: kiểm tra spec theo pack; dựng thư mục public tạm (tài nguyên pack + media episode); bundle; render H.264 CRF 20; sau đó `ffprobe` kiểm tra thời lượng và độ phân giải; lỗi thì thoát mã khác 0.
- `bench`: render fixture với `concurrency` 2, 4, 6; ghi thời gian, khung/giây và ước tính 20 phút vào file kết quả.

## 9. Kiểm thử

- **vitest:** schema (cảnh hở, chồng, component lạ, props sai), `secToFrames`, `musicVolumeAt`, `validateEpisode`, cắt cảnh cho Short, build-registry sinh đúng.
- **check-all:** mọi component qua `check-component`, có snapshot commit.
- **Render thật:** theo tiêu chí hoàn thành ở mục 1.

## 10. Phụ thuộc

`remotion`, `@remotion/cli`, `@remotion/renderer`, `@remotion/bundler`, `@remotion/layout-utils`, `@remotion/fonts`, `@remotion/media-utils` cùng một phiên bản 4.x; `react`, `react-dom` 18/19 theo Remotion; `zod` và `zod-to-json-schema`; `d3-geo`, `topojson-client`, `us-atlas`; dev: `typescript`, `tsx`, `vitest`, `pngjs`, `pixelmatch`. ffmpeg/ffprobe dùng bản Remotion kèm sẵn (`npx remotion ffprobe`).

## 11. Rủi ro

- **Render chậm:** đo ở `bench`. Nếu ước tính 20 phút vượt 4 giờ, ghi kết luận chuyển sang render từ xa (spec gốc mục 15).
- **Snapshot lệch giữa máy:** chỉ so trên cùng máy; ngưỡng 0,5%.
- **Fluent trông như emoji:** giảm bằng `tokens` (viền, bóng đổ phẳng) và đặt đồ vật trong khung cảnh vẽ bằng code.
- **Giấy phép Remotion:** miễn phí cho cá nhân và công ty tối đa 3 người; kiểm tra lại khi kênh có doanh thu.
