# Video Engine: nền tảng sản xuất video YouTube bán tự động nhiều kênh

**Ngày:** 2026-12-08
**Trạng thái:** Thiết kế đã duyệt từng phần, chờ duyệt spec
**Phạm vi spec:** kiến trúc tổng thể và v1 của engine. Các sub-project kỹ thuật (mục 14) sẽ có kế hoạch triển khai riêng.

---

## 1. Mục tiêu và bối cảnh

Xây một **nền tảng sản xuất video dùng chung** cho các kênh YouTube faceless nhắm thị trường US/UK. Kênh đầu tiên theo format explainer dài kiểu "Every X Explained" (tham chiếu: kênh Averdict, video `bHTfMmx41x4`: animation vector phẳng viết bằng code, giọng đọc AI).

Yêu cầu cốt lõi:

- **Tổng quát hóa:** đổi kiểu nội dung, hoặc chạy song song 2–3 kênh, chỉ bằng cấu hình. Không sửa engine.
- **Bán tự động:** AI làm phần lớn công việc. Con người duyệt tại các cổng cấu hình được. Không bao giờ tự công khai video.
- **Chi phí thấp:** Claude qua API (khoảng 50M token mỗi tháng, đã có sẵn). TTS mã nguồn mở chạy trên GPU thuê theo giờ, không dùng ElevenLabs.
- **Ràng buộc vận hành:** một người, khoảng 4 giờ mỗi tối. Laptop Windows (i5-8250U, RAM 16 GB, không có GPU rời). n8n tự host trên cùng laptop.

## 2. Phạm vi

### Trong v1

- Format **explainer dài 16:9** (15–20 phút), có giọng kể và animation vector viết bằng code.
- Format **Shorts 9:16 dựng lại từ video dài** (2–3 Shorts mỗi video).
- Một Style Pack: `flat-vector`.
- Nhiều Channel Profile dùng chung engine. Kênh thứ hai được kiểm chứng bằng một Profile thử.
- 3 cổng duyệt cấu hình được (`topic`, `script`, `final`). Cổng `final` là bắt buộc.
- Dashboard local và bot Telegram (qua n8n).
- Upload YouTube ở chế độ private.

### Ngoài v1 (kiến trúc phải cho phép thêm sau mà không sửa engine)

- Format truyện kể dùng ảnh AI kèm chuyển động máy quay.
- Format Shorts slideshow ranking độc lập.
- Sinh thumbnail bằng model ảnh AI.
- Tự công khai hoặc hẹn giờ đăng (chỉ làm khi project Google đã qua audit và bạn cho phép).
- Render trên máy thuê (interface có sẵn, v1 render local).
- Sửa Profile trên dashboard (v1 sửa file YAML).

## 3. Tiêu chí hoàn thành v1

1. Chạy trọn một episode cho kênh đầu tiên, từ chủ đề đến upload private: explainer 15–20 phút cùng 2–3 Shorts, qua đủ 3 cổng duyệt trên dashboard.
2. Thời gian người làm cho mỗi video không quá 4 giờ, tính từ video thứ 3.
3. Thêm kênh thứ 2 chỉ bằng cấu hình (Profile mới cộng Format và Style sẵn có), không sửa code engine. Kiểm chứng: một Profile thử chạy dry run và render được 1 phút thật.
4. Chi phí vận hành mỗi video, không tính token Claude, dưới $1 (GPU cho TTS).
5. v1 chạy được trong khoảng 4–5 tuần làm việc buổi tối.

## 4. Kiến trúc tổng thể

**Phương án đã chọn:** backend Python là bộ điều phối chính; n8n chỉ lo phần ngoại vi.

```
                ┌──────────── Dashboard (Next.js, localhost) ────────────┐
                │  Ý tưởng · Kịch bản · Giọng · Cảnh · Bản cuối · Jobs   │
                └──────────────────────────┬──────────────────────────────┘
                                           │ HTTP (127.0.0.1)
 n8n (localhost) ── webhook + secret ──►  Backend FastAPI
  · cron Idea                              ├─ Config loader (Profile / Format / Style)
  · bot Telegram                           ├─ State machine + cổng duyệt (hash)
  · báo cáo tuần                           ├─ Hàng đợi job (SQLite) + giới hạn tài nguyên
                                           ├─ Kiểm soát ngân sách + audit log
                                           └─ Workers ──┬─ Claude API / Claude Agent SDK
                                                        ├─ RunPod (TTS worker)
                                                        ├─ Remotion CLI (studio/)
                                                        └─ YouTube Data API
 Dữ liệu: storage/ (SQLite, episodes/, secrets/). File là dữ liệu gốc; SQLite lưu trạng thái.
```

**Công nghệ:** Python 3.12, FastAPI, SQLite (WAL). Next.js 15, Tailwind 4, shadcn/ui (dùng lại từ UCOS). Remotion (TypeScript). TTS worker: Docker, FastAPI, Chatterbox (mặc định, giấy phép MIT), faster-whisper. n8n tự host.

## 5. Mô hình cấu hình

**Episode = Channel Profile × Format Pack × Style Pack.** Engine không chứa thông tin nội dung.

### 5.1. Channel Profile (`channels/<slug>/profile.yaml`)

```yaml
id: example-channel
name: "Example Channel"
language: en-US
youtube_credential: yt_example_channel   # khóa tham chiếu tới storage/secrets, không phải token
positioning:
  niche: "Disasters, accidents and the rules written after them; plus Americana"
  audience: "US adults 18-45, curiosity-driven"
  tone: "calm, precise, lightly dry humor; no sensationalism"
  banned_topics: ["graphic violence detail", "medical advice"]
voice:
  model: chatterbox
  reference_sample: voices/narrator.wav
  speed: 1.0
  pronunciations: { "Tenerife": "ten-uh-REEF" }
formats: [explainer-long, shorts-cutdown]
style: flat-vector
approval_gates: [topic, script, final]    # bắt buộc phải có 'final'
cadence: { videos_per_week: 2, publish_slots_us_eastern: ["Tue 12:00", "Fri 18:00"] }
idea_sources:
  youtube_seed_channels: ["@AverdictYt", "@InkFrameYT"]
  subreddits: ["todayilearned", "CatastrophicFailure"]
  keywords: ["written in blood", "every state"]
packaging:
  title_patterns: ["Every {X} Explained", "The Worst {X} From Every US State"]
  thumbnail_template: bold-object-label
budgets: { claude_tokens_per_episode: 5000000, gpu_minutes_per_episode: 60 }
models: { }   # ghi đè model mặc định của từng worker, nếu cần
```

Profile được kiểm tra hợp lệ khi nạp (schema, sự tồn tại của Format và Style, cổng `final`). Profile sai thì engine không nạp và dashboard hiện lỗi.

### 5.2. Format Pack (`packs/formats/<name>/`)

- `format.yaml`: thời lượng mục tiêu, tỷ lệ khung hình, cấu trúc (hook, số chương, recap, CTA), số từ mục tiêu.
- `prompts/`: prompt template cho viết kịch bản, tự kiểm tra fact, tách cảnh, đóng gói.
- Riêng `shorts-cutdown`: quy tắc chọn đoạn (số Shorts, 30–59 giây, phải đứng được một mình, có thể thêm câu hook).

### 5.3. Style Pack (`studio/packs/styles/<name>/`)

- `tokens.ts` (màu, font, nhịp chuyển cảnh), `components/*.tsx`, `thumbnail.tsx`, `assets/` (font, SFX, nhạc, kèm `LICENSES.md`).
- `registry.json`: mỗi component có `name`, `description` (để Claude hiểu khi nào dùng), `propsSchema` (JSON Schema), `aspects` (`["16:9","9:16"]`) và `exampleProps`.

### 5.4. Episode (`storage/episodes/<channel>/<episode-id>/`)

- File có version: `topic.json`, `script.v{n}.md`, `sources.json`, `voice/narration.wav`, `voice/words.json`, `episode.json`, `contact-sheet.png`, `renders/long.mp4`, `shorts/short_{n}.mp4`, `packaging.json`.
- Mỗi episode **ghim version của pack** (commit hash của Format và Style) để render lại luôn cho cùng kết quả.

## 6. State machine và cổng duyệt

```
IDEA_PROPOSED ─◆topic─► SCRIPT_DRAFTING ► SCRIPT_REVIEW ─◆script─► SCRIPT_LOCKED
 ► VOICING ► SCENE_PLANNING ► RENDERING ► SHORTS_CUTTING ► PACKAGING
 ► FINAL_REVIEW ─◆final─► UPLOADING ► UPLOADED_PRIVATE ► PUBLISHED
Trạng thái phụ: FAILED · BLOCKED · CANCELLED
```

- **Cổng tắt trong Profile** thì engine tự duyệt và ghi audit với `decided_by=auto`. Cổng `final` không tắt được.
- **Approval gắn với hash** của sản phẩm được duyệt (cơ chế lấy từ UCOS).
- **Sửa sau khi đã duyệt:** sản phẩm phía sau bị đánh dấu `stale` và episode lùi về cổng tương ứng. Ví dụ sửa kịch bản khi đã có voice thì voice, cảnh và render đều stale, episode quay về `SCRIPT_REVIEW`. Engine không bao giờ dùng sản phẩm stale.
- **Từ chối kèm ghi chú:** episode quay về bước soạn trước đó; ghi chú được đưa vào prompt cho lần sinh tiếp theo.
- **Cổng final:** chọn hoặc sửa tiêu đề và thumbnail từ các phương án đã gợi ý; xem video dài, Shorts và contact sheet. Ghi chú sửa một cảnh tại đây đưa episode về `SCENE_PLANNING` cho riêng cảnh đó; render và Shorts thành stale rồi chạy lại. Kịch bản và voice giữ nguyên.
- `UPLOADED_PRIVATE` → `PUBLISHED` do người làm. v1 bấm trong YouTube Studio rồi đánh dấu trên dashboard.
- **Hàng đợi job** trong SQLite, một tiến trình worker chạy nền. Giới hạn đồng thời theo tài nguyên: `gpu=1`, `render=1`, `claude=2`. Mọi kênh dùng chung hàng đợi.

## 7. Workers

Interface chung: `run(episode, job) -> WorkerResult(artifacts, usage)`. Worker không tự chuyển trạng thái. Mỗi lần gọi Claude hoặc GPU đều ghi `usage` (token, phút GPU) để kiểm soát ngân sách.

| Worker | Đầu vào → đầu ra | Logic và kiểm tra |
|---|---|---|
| IdeaWorker | `idea_sources` → episode `IDEA_PROPOSED` | Video outlier qua YouTube Data API (view cao bất thường so với subscriber), bài top Reddit, từ khóa. Claude (Haiku/Sonnet) loại trùng với episode cũ, chấm điểm, đề xuất 3 góc tiêu đề. Được n8n gọi theo cron |
| ScriptWorker | chủ đề → `script.vN.md`, `sources.json` | Claude (Opus, có web search): ghi chú nghiên cứu có nguồn, dàn ý theo Format, kịch bản có đánh dấu chương. Lượt tự kiểm tra (Sonnet) đánh dấu câu không có nguồn hỗ trợ |
| VoiceWorker | kịch bản đã khóa → `narration.wav`, `words.json` | Chia đoạn 1–3 câu. Bật pod, chờ health check, đọc từng đoạn. QA từng đoạn bằng Whisper (sai lệch chữ, tỷ lệ thời lượng trên số từ); đọc lại tối đa 3 lần. Ghép, loudnorm, timestamp từng chữ. Tắt pod trong `finally` |
| SceneWorker | kịch bản, timestamp, registry → `episode.json`, `contact-sheet.png` | Claude (Sonnet) gán câu vào cảnh: component, props, thời gian. Kiểm tra theo schema. Thiếu component thì gọi ComponentAuthor (Claude Agent SDK, Opus) viết component vào Style Pack, phải qua `check-component`. Có giới hạn số component mới mỗi episode |
| RenderWorker | `episode.json`, audio → `long.mp4` | Remotion CLI 1080p30, nhạc nền tự giảm khi có giọng. Kiểm tra bằng ffprobe (thời lượng khớp audio ±0,5 giây, độ phân giải, độ to). Interface cho phép backend render từ xa |
| ShortsWorker | episode → `short_N.mp4` | Claude chọn đoạn 30–59 giây đứng được một mình. Render lại ở 9:16 bằng cùng component. Có thể thêm câu hook (TTS) |
| PackagingWorker | episode → `packaging.json`, thumbnail | 10 tiêu đề theo `title_patterns`; 5 thumbnail render bằng Remotion từ template; description có nguồn và mốc chương; tags; SRT tạo từ `words.json` |
| UploadWorker | bản đã duyệt final → video private | YouTube Data API, upload nối lại được (resumable), OAuth riêng mỗi kênh. Đặt metadata, thumbnail, phụ đề; upload cả Shorts. Khóa idempotency cho từng file |

Model mặc định: Opus cho ScriptWorker và ComponentAuthor; Sonnet hoặc Haiku cho các worker còn lại. Profile có thể ghi đè qua `models`.

## 8. Remotion studio (`studio/`)

- **`core/`:** composition `Episode` (đọc `episode.json` qua `inputProps`, dựng cảnh nối tiếp, audio, thẻ chương, lớp phụ đề tùy Style, nhạc nền tự giảm theo `words.json`); composition `Short` (cùng cảnh, bố cục 9:16); still `Thumbnail`; still `ContactSheet`.
- **Bố cục:** component nhận `layout` (kích thước, tỷ lệ, vùng an toàn) qua context, vẽ theo đơn vị tương đối, chữ tự co nhờ `@remotion/layout-utils`. Component chỉ hỗ trợ 16:9 thì trong Shorts được bọc bằng khung dọc dự phòng (nền mờ, cảnh đặt giữa).
- **Quy tắc bắt buộc:** chuyển động chỉ phụ thuộc số khung hình (tất định); số ngẫu nhiên phải có seed; không gọi mạng khi render; mọi tài nguyên local trong pack.
- **`npm run check-component <name>`:** chạy `tsc`, kiểm tra `exampleProps` theo schema, render khung tĩnh ở 3 thời điểm × 2 tỷ lệ, phát hiện khung trống hoặc chữ tràn bằng kiểm tra pixel, xuất PNG.
- **Style Pack `flat-vector` khởi đầu (khoảng 15 component):** ChapterCard, TitleCard, LabeledObjectScene, USMap, Timeline, StatNumber, Comparison, Quote, RankList, BackdropSet (đường phố, nội thất, bầu trời, biển, đường ray), VehicleSet, PeopleSilhouettes, CalloutArrow, Captions.

## 9. Dashboard và Telegram

**Dashboard** (`dashboard/`, dựng lại từ khung UCOS), gọi backend ở `127.0.0.1`:

- **Tổng quan:** hàng đợi theo kênh, số mục chờ duyệt, job đang chạy, mức dùng ngân sách tháng, cảnh báo `FAILED` và `BLOCKED`.
- **Kênh:** danh sách Profile và trạng thái hợp lệ (chỉ đọc ở v1).
- **Hộp ý tưởng** (cổng topic): điểm, bằng chứng outlier, góc tiêu đề; Duyệt, Bỏ, Để sau; thêm ý tưởng tay.
- **Chi tiết episode:** dòng thời gian trạng thái và các tab Kịch bản (trình sửa, tô câu không có nguồn, danh sách nguồn, Duyệt hoặc Từ chối kèm ghi chú), Giọng (nghe và đọc lại từng đoạn), Cảnh (contact sheet, xem khung tĩnh và props, gửi ghi chú sửa từng cảnh), Bản cuối (video và Shorts, chọn hoặc sửa tiêu đề và thumbnail, duyệt final).
- **Jobs:** hàng đợi, log, Retry, Hủy.
- **Cài đặt:** trạng thái thông tin đăng nhập (Claude, RunPod, OAuth YouTube từng kênh), hạn mức ngân sách.
- Video phục vụ qua backend, có hỗ trợ range request.

**Telegram** (n8n trên cùng laptop):

- Backend phát sự kiện, gửi webhook sang n8n (shared secret), n8n gửi tin Telegram: ý tưởng mới, kịch bản sẵn sàng, bản cuối sẵn sàng (kèm thumbnail và Shorts), job lỗi, bị chặn vì ngân sách.
- **Chỉ cổng topic được duyệt trên Telegram.** Kịch bản và bản cuối chỉ duyệt trên dashboard.
- Nút bấm mang theo `approval_id` và hash. API duyệt có tính idempotent và từ chối hash cũ.

## 10. Xử lý lỗi

| Tình huống | Cách xử lý |
|---|---|
| Lỗi tạm thời (mạng, 429, 5xx, RunPod hết GPU) | Retry theo backoff, có giới hạn theo từng worker; RunPod có danh sách loại GPU dự phòng |
| Lỗi vĩnh viễn (xác thực, cấu hình) | `FAILED` kèm thông báo, báo Telegram |
| LLM trả JSON sai schema | Gửi lại để sửa tối đa 2 lần; vẫn sai thì `FAILED`, lưu output thô |
| Pod GPU bị bỏ quên | `try/finally` trong VoiceWorker; watchdog 10 phút một lần tắt pod có tag engine chạy quá giới hạn mà không có job |
| Render lỗi hoặc thiếu ổ đĩa | Kiểm tra dung lượng trống trước khi render; retry 1 lần |
| Hết quota YouTube API | `BLOCKED` tới khi quota reset, tự chạy lại |
| Laptop khởi động lại | Job `RUNNING` được đưa lại hàng đợi; worker ghi vào thư mục tạm rồi đổi tên (atomic) |
| Vượt ngân sách | Kiểm tra trước mỗi lần gọi Claude hoặc GPU; vượt thì `BLOCKED`, nâng hạn mức bằng tay |
| Bí mật | `.env` và `storage/secrets/`; không vào git, không ghi log, không đưa vào prompt |
| Backup | Mỗi ngày sao lưu SQLite và metadata episode (không gồm file render), dùng lại script của UCOS |

## 11. Kiểm thử

- **Unit:** chuyển trạng thái theo bảng (gồm stale, cổng tắt thì tự duyệt, cổng final không tắt được), hash của approval, kiểm soát ngân sách, kiểm tra hợp lệ Profile và Pack.
- **Dry run end-to-end:** bản giả của Claude (fixture), TTS (audio im lặng kèm timestamp giả), render (tùy chọn render thật 1 phút) và YouTube. Chạy hết pipeline trong vài phút, không tốn tiền. Dùng để nghiệm thu tiêu chí 3.
- **Studio:** `check-component` cho mọi component; so sánh ảnh tĩnh với snapshot.
- **Smoke test thật** (chạy tay): đọc thử 1 đoạn trên RunPod, gọi Claude 1 lần, upload video private 5 giây lên kênh thử.
- **Nghiệm thu:** theo 5 tiêu chí ở mục 3.

## 12. Cấu trúc thư mục

```
shorts/
├── backend/            FastAPI: api/, core/ (state_machine, approvals, jobs, budget, events, audit),
│                       config/ (loader + schemas), workers/, adapters/ (claude, runpod, remotion, youtube), tests/
├── dashboard/          Next.js (từ khung UCOS)
├── studio/             Remotion: core/, packs/styles/flat-vector/, scripts/check-component
├── packs/formats/      explainer-long/, shorts-cutdown/  (format.yaml + prompts/)
├── channels/           <slug>/profile.yaml, voices/
├── tts-worker/         Dockerfile, server.py (Chatterbox + faster-whisper)
├── n8n/                workflow xuất ra JSON (idea cron, Telegram, báo cáo, watchdog)
├── scripts/            backup / restore
├── storage/            (gitignore) app.sqlite3, episodes/, secrets/, backups/
├── reference/ucos/     mã nguồn UCOS để tham khảo và dùng lại; xóa sau khi đã chuyển xong
└── docs/
```

## 13. Tận dụng từ UCOS (`reference/ucos/`)

- **Dùng lại:** khung dashboard (cấu hình Next/Tailwind, `components/ui/*`, `lib/utils.ts`, `globals.css`, font Be Vietnam Pro, mẫu layout `workspace-shell`); cơ chế approval theo hash và tự hết hạn khi payload đổi; `write_audit_event`; helper `connect()` của SQLite (WAL, foreign keys); script backup và restore (đổi đường dẫn).
- **Không dùng:** nghiệp vụ products, listings, Etsy/Gumroad, PDF, finance, sales, marketing.

## 14. Phân rã sub-project và thứ tự

Mỗi sub-project có kế hoạch triển khai riêng:

1. **Nền backend:** config loader và schemas, SQLite, state machine, approvals, job queue, budget, audit, dry run với bản giả.
2. **TTS worker:** Docker image, API, vòng đời pod RunPod, QA từng đoạn, watchdog. Chốt giọng bằng một đoạn nghe thử.
3. **Remotion studio:** core compositions, `check-component`, Style Pack `flat-vector` (khoảng 15 component), render 1 phút mẫu và đo tốc độ render.
4. **Pipeline Claude:** Script, Scene (kèm ComponentAuthor), Shorts, Packaging, Idea.
5. **Dashboard, Upload và n8n:** các trang duyệt, OAuth YouTube, UploadWorker, workflow n8n và Telegram.

Thứ tự đề xuất: 1, 2, 3, 4, 5. Phần 2 và 3 có thể đan xen.

## 15. Giả định, rủi ro và quyết định còn mở

**Giả định:**
- Có khoảng 50M token Claude mỗi tháng qua API (dùng được cho tự động hóa).
- n8n chạy trên laptop này.
- Có tài khoản RunPod (hoặc Vast) và từ 1 kênh YouTube trở lên với OAuth.

**Rủi ro:**
- **Tốc độ render trên laptop:** ước tính vài giờ cho video 20 phút; phải đo ở sub-project 3. Phương án dự phòng là backend render từ xa.
- **Chất lượng TTS mã nguồn mở** với giọng kể dài: chốt bằng nghe thử ở sub-project 2; có thể đổi model mà không sửa engine.
- **Chất lượng component do ComponentAuthor viết:** giảm bằng registry có sẵn khoảng 15 component, cộng `check-component`, cộng cổng final.
- **Chính sách inauthentic content của YouTube:** giảm bằng nghiên cứu thật có nguồn, người biên tập kịch bản, và đa dạng chủ đề.
- **Project Google chưa qua audit:** video bị khóa ở private, nên việc công khai làm tay (đã nằm trong thiết kế).
- **Giấy phép:** Remotion, model TTS và nhạc phải kiểm tra lại điều khoản tại thời điểm triển khai.

**Quyết định còn mở (không chặn việc xây engine):**
- Định vị chi tiết của kênh đầu tiên. Đề xuất hiện tại: khoảng 70% "Written in Blood" (thảm họa, an toàn, luật ra đời sau bi kịch) và 30% "Americana". Sẽ chốt khi viết `profile.yaml` đầu tiên.
- Chọn model TTS cuối cùng (Chatterbox là mặc định) sau khi nghe thử.
