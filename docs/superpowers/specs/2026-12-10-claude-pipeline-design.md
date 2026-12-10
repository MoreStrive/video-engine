# Sub-project 4: Pipeline Claude

**Ngày:** 2026-12-10
**Trạng thái:** thiết kế đã duyệt từng phần, chờ duyệt spec
**Spec tổng:** `docs/superpowers/specs/2026-12-08-video-engine-design.md` (mục 7, 10, 11, 14)
**Phụ thuộc:** sub-project 1 (backend, đã xong), sub-project 3 (Remotion studio, đã xong). Sub-project 2 (TTS) chưa làm; spec này dùng giọng nháp tạm.

---

## 1. Mục tiêu

Thay các worker giả bằng worker thật để một episode đi từ ý tưởng tới `FINAL_REVIEW`. Kết quả có kịch bản có nguồn, cảnh dựng bằng 14 component sẵn có, video dài, Shorts, tiêu đề, thumbnail và phụ đề. Upload và dashboard thuộc sub-project 5.

## 2. Phạm vi

**Trong:**
- Lõi backend:
  - Sản phẩm dạng thư mục kèm manifest.
  - Ghi chi phí theo model.
- Các adapter:
  - Claude: SDK `anthropic`, API key.
  - Remotion CLI.
  - YouTube Data API với API key: chỉ đọc, để tìm ý tưởng.
  - Reddit: JSON công khai.
- Worker:
  - IdeaWorker.
  - ScriptWorker.
  - VoiceWorker nháp: im lặng kèm timestamp ước tính.
  - SceneWorker.
  - RenderWorker.
  - ShortsWorker.
  - PackagingWorker.
- Prompt template trong Format Pack.
- Lệnh `engine ideas`, `engine smoke claude`, `engine dry-run [--render]`.
- Format thử `explainer-test`: 2–3 phút, dùng cho nghiệm thu với Claude thật.

**Ngoài (để sau):**
- ComponentAuthor: SceneWorker chỉ dùng component có trong registry. Cảnh không diễn tả được thì ghi vào `missing.json`.
- TTS thật: sub-project 2 sẽ thay VoiceWorker nháp mà không đổi interface.
- Upload, OAuth YouTube, dashboard, n8n và Telegram: sub-project 5.

## 3. Thay đổi ở lõi backend

### 3.1. Sản phẩm dạng thư mục

- `WorkerResult` có hai dạng:
  - **File đơn:** `data: bytes`, `ext: str`, như hiện nay.
  - **Thư mục:** `dir: Path`, là thư mục tạm do worker tạo trong `storage/tmp/`.
- `ArtifactStore.put_dir(episode, kind, src_dir, now)`:
  1. Tính sha256 của từng file và ghi `manifest.json` vào thư mục: `{"files": {"<tên>": "<sha256>"}}`, khóa sắp xếp.
  2. Đổi tên thư mục sang `<channel>/<episode>/<kind>.v<n>/` bằng `os.replace`.
  3. Ghi một dòng vào bảng `artifacts`. Trường `sha256` là hash của nội dung `manifest.json`.
- `Artifact.path` trỏ tới thư mục; với file đơn thì trỏ tới file như cũ.
- Approval theo hash, đánh dấu stale và `WorkerContext.inputs` chạy giống nhau cho cả hai dạng.
- Nếu tạo thư mục thất bại, thư mục tạm bị xóa. Khi khởi động, `storage/tmp/` được dọn sạch.

### 3.2. Usage và chi phí

- `Usage` giữ hai kind `claude_tokens` và `gpu_minutes`. Ngân sách vẫn tính bằng token, như `budgets.claude_tokens_per_episode`.
- Thêm bảng `costs (episode_id, worker, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, web_searches, usd, created_at)`, chỉ để báo cáo.
- `usd` tính từ `engine/config/pricing.yaml`, giá mỗi 1M token:

  | Model | Input | Output | Cache read |
  |---|---|---|---|
  | `claude-opus-5-5` | 4,00 | 20,00 | 0,20 |
  | `claude-sonnet-5-5` | 2,00 | 10,00 | 0,10 |
  | `claude-haiku-5-5` | 0,10 | 0,50 | 0,01 |

  Ghi cache tính bằng 1,25 lần giá input. Web search tính theo `web_search_per_1k` trong file. Giá là cấu hình, sửa được mà không cần sửa code.
- `engine costs <episode>` in bảng chi phí theo worker.

### 3.3. Model mặc định

`engine/config/models.yaml`; Profile ghi đè qua `models`:

| Worker | Model | Effort |
|---|---|---|
| idea | `claude-sonnet-5-5` | medium |
| script.research, script.write | `claude-opus-5-5` | high |
| script.factcheck | `claude-sonnet-5-5` | medium |
| scenes | `claude-sonnet-5-5` | medium |
| shorts | `claude-sonnet-5-5` | medium |
| packaging | `claude-sonnet-5-5` | medium |

Model mặc định lấy theo spec tổng: Opus cho kịch bản, Sonnet cho phần còn lại.

## 4. Adapter (`backend/engine/adapters/`)

### 4.1. `claude.py`: `ClaudeClient`

- `structured(task, system, prompt, schema: type[BaseModel]) -> BaseModel`:
  - Dùng `client.messages.parse` với `output_config.format` theo schema Pydantic.
  - Nếu parse lỗi, gửi lại kèm lỗi để Claude sửa, tối đa 2 lần. Vẫn lỗi thì `PermanentError`, output thô ghi vào `storage/episodes/<channel>/<episode>/failed/<task>.<ts>.txt`.
- `research(task, system, prompt, schema)`: như trên, kèm tool server `web_search_20260318` (`max_uses` theo Format, mặc định 20). Kết quả phải có danh sách nguồn có URL.
- `text(task, system, prompt) -> str`: dùng cho kịch bản Markdown, gọi qua streaming với `.get_final_message()`.
- **Chung cho cả ba hàm:**
  - Thinking adaptive; `output_config.effort` lấy theo bảng 3.3.
  - System prompt cố định và registry được đánh dấu `cache_control`.
  - `max_tokens` là 64000 khi stream, 16000 khi không stream.
- **Ánh xạ lỗi:**
  - `RateLimitError`, `APIStatusError` ≥ 500, `APIConnectionError` và `APITimeoutError` thành `TransientError`.
  - `AuthenticationError`, `PermissionDeniedError`, `BadRequestError` và `NotFoundError` thành `PermanentError`.
  - `stop_reason == "refusal"` thành `PermanentError` kèm `stop_details.category`.
  - `stop_reason == "max_tokens"` thành `PermanentError`. Lỗi này nghĩa là prompt hoặc giới hạn cần sửa.
- Mỗi lần gọi trả về `Usage("claude_tokens", input + output)`, cộng một dòng `costs`.
- Ước lượng trước khi gọi, dùng cho `BudgetGuard`: lấy số token ước tính trong `models.yaml` của từng task.
- `FakeClaude`:
  - Cùng interface với `ClaudeClient`.
  - Đọc phản hồi mẫu từ `backend/tests/fixtures/claude/<task>.json` (hoặc `.md`).
  - Ghi lại các prompt đã nhận, để test kiểm tra được ghi chú từ chối có đi vào prompt.

### 4.2. `remotion.py`: `RemotionRenderer`

- Hàm:
  - `render_episode(episode_json, out)`.
  - `render_short(episode_json, start, end, hook, out)`.
  - `render_thumbnail(props_json, out)`.
  - `render_contact_sheet(episode_json, out)`.
- Chạy `npm run render -- ...` trong `studio/`, không qua shell; lệnh `npm` được tìm bằng `shutil.which`. Tìm dòng `OK:` trong stdout.
- Trước khi render video, kiểm tra ổ đĩa còn ít nhất 5 GB, nếu không thì `PermanentError`. Lỗi render retry 1 lần rồi mới `TransientError`.
- File media của episode (narration, music) được sao vào thư mục làm việc tạm cùng `episode.json`, vì CLI của studio đọc đường dẫn tương đối.
- `FakeRenderer` ghi file giả có kích thước nhỏ.

### 4.3. `youtube.py` và `reddit.py`

- **`YouTubeSearch` (API key `YOUTUBE_API_KEY`):**
  - `channel_uploads(handle, limit=50)` trả về video gồm id, tiêu đề, lượt xem, ngày đăng.
  - `search(keyword, limit=25)`.
  - Lỗi `quotaExceeded` thành `TransientError`.
- **`RedditTop`:** `top(subreddit, period="week", limit=25)` qua `https://www.reddit.com/r/<sub>/top.json`, dùng User-Agent chung `video-engine/0.1`.
- Có bản giả của cả hai cho test.

## 5. Prompt

- Đặt tại `packs/formats/<format>/prompts/*.md.j2` (Jinja2, `StrictUndefined`).
- **Biến chung:**
  - `profile`: positioning, audience, tone, banned_topics, title_patterns.
  - `format`: thời lượng, số từ, cấu trúc.
  - `note`: ghi chú từ chối, rỗng nếu không có.
  - `episode`: id, tiêu đề đã chọn.
- **`explainer-long`:**
  - `research.md.j2`
  - `outline.md.j2`
  - `script.md.j2`
  - `factcheck.md.j2`
  - `scenes.md.j2`: nhận registry và các câu của chương.
  - `packaging.md.j2`
- **`shorts-cutdown`:** `pick.md.j2`.
- **`explainer-test`:** dùng chung prompt với `explainer-long` (`prompts_from: explainer-long`); chỉ khác `target_minutes: [2, 3]`, `target_words: [300, 450]`, 2 chương.
- Prompt idea dùng chung cho mọi format: `packs/ideas/idea.md.j2`.

## 6. Worker

Interface không đổi: `estimate(ctx) -> list[Usage]` và `run(ctx) -> WorkerResult`. Worker không đổi trạng thái episode.

### 6.1. IdeaWorker (`engine ideas <channel> [--dry] [--limit N]`)

Không phải một bước trong state machine; được gọi bằng tay hoặc qua n8n.

1. **Thu thập:**
   - Với mỗi `youtube_seed_channels`, lấy 50 upload gần nhất. Video là outlier khi `views ≥ outlier_ratio × trung vị views của kênh` (mặc định 3).
   - Với mỗi subreddit, lấy top tuần.
   - Với mỗi keyword, lấy 25 kết quả tìm kiếm.
2. **Claude (`structured`):**
   - Đầu vào: các mục đã thu thập, tiêu đề của các episode đã có trên kênh, và positioning.
   - Đầu ra cho mỗi ý tưởng:
     - `title`
     - `angle` (3 góc tiêu đề theo `title_patterns`)
     - `score` (0–100)
     - `why`
     - `evidence` (URL lấy từ danh sách đầu vào)
   - Claude loại chủ đề trùng hoặc nằm trong `banned_topics`.
3. Tạo tối đa `ideas.per_run` episode (mặc định 5), sắp xếp theo điểm, ở `IDEA_PROPOSED`. Mỗi episode có `topic.json`. Với `--dry`, chỉ in ra, không tạo episode.
4. Một nguồn lỗi thì ghi cảnh báo và chạy tiếp với các nguồn còn lại. Tất cả nguồn lỗi thì thoát với mã 1.

Profile thêm khóa `ideas: {per_run: 5, outlier_ratio: 3}`, có giá trị mặc định nên không bắt buộc.

### 6.2. ScriptWorker: `topic` thành thư mục `script`

1. `research`: Opus kèm web search, trả về `Research {notes[], sources[{id, url, title, quote}]}`. Bắt buộc có ít nhất 5 nguồn.
2. `outline`: Opus, trả về `Outline {hook, chapters[{title, beats[]}], recap, cta}`. Số chương lấy theo Format.
3. `write`: Opus `text`, ra Markdown.
   - Mỗi chương là `## <title>`. Câu nào chứa dữ kiện thì gắn `[s<id>]`.
   - Kiểm tra sau khi viết:
     - Số từ (không tính thẻ nguồn) nằm trong `target_words ± 15%`.
     - Mọi `[s<id>]` đều có trong `sources`.
   - Không đạt thì gửi lại kèm lỗi, tối đa 2 lần.
4. `factcheck`: Sonnet `structured`. Đầu vào là các câu và nguồn; đầu ra là `flags[{sentence_index, reason}]`.
5. Sản phẩm: thư mục `script.v<n>/` gồm `script.md`, `sources.json`, `factcheck.json`.

Nếu kịch bản bị từ chối, `note` đi vào prompt `write`, và kịch bản trước (`inputs["previous"]`) được đưa kèm để sửa thay vì viết lại từ đầu.

### 6.3. VoiceWorker nháp: `script` thành thư mục `voice`

1. Chuyển `script.md` thành văn bản đọc: bỏ `[s<id>]` và các dấu Markdown, giữ tiêu đề chương làm câu.
2. Ước thời gian: 150 từ mỗi phút. Thêm 0,35 giây sau dấu chấm, chấm hỏi và chấm than; 0,15 giây sau dấu phẩy; 0,8 giây trước mỗi chương.
3. Ghi `narration.wav` im lặng (48 kHz, mono, đúng độ dài) và `words.json` (`[{word, start, end}]`).
4. Không gọi API, không tốn GPU. Interface và tên file đúng như VoiceWorker thật của sub-project 2.

### 6.4. SceneWorker: `script` và `voice` thành thư mục `scenes`

1. Đọc `studio/packs/styles/<style>/registry.json` và `studio/schema/episode.schema.json`.
2. Gọi Claude riêng cho từng chương:
   - Đầu vào: registry (cache), các câu của chương kèm thời gian bắt đầu và kết thúc, cùng ghi chú sửa cảnh nếu có.
   - Đầu ra: `ChapterScenes {scenes[{start_sentence, end_sentence, transition, layers[{component, props}], missing?}]}`.
3. Ghép thành `episode.json`:
   - Thời gian từng cảnh lấy từ timestamp của câu đầu và câu cuối, nên các cảnh nối liền nhau.
   - `chapters` lấy từ đầu mỗi chương. Bật `captions: true`.
   - Nhạc nền lấy từ `music` của Style Pack nếu có, không có thì bỏ.
4. Kiểm tra:
   - Chạy `npx tsx scripts/validate-episode.ts <episode.json>` trong studio. Đây là lệnh mới, mỏng, gọi `validateEpisode` có sẵn.
   - Nếu có lỗi ở một chương, gửi lại chương đó kèm lỗi, tối đa 2 lần.
5. Render contact sheet.
6. Sản phẩm: thư mục `scenes.v<n>/` gồm `episode.json`, `contact-sheet.png`, `missing.json`.

### 6.5. RenderWorker: `scenes` và `voice` thành thư mục `render`

Gọi `render_episode` ra `long.mp4`. Studio đã kiểm tra thời lượng và độ phân giải bằng ffprobe; worker chỉ chuyển lỗi.

### 6.6. ShortsWorker: `script`, `voice`, `scenes` thành thư mục `shorts`

1. Sonnet `structured`:
   - Đầu vào: kịch bản theo câu, kèm thời gian và quy tắc của `shorts-cutdown`.
   - Đầu ra: `Picks [{start_sentence, end_sentence, hook, why}]`, đủ `count` đoạn.
2. Kiểm tra từng đoạn:
   - Dài từ `min_seconds` tới `max_seconds`.
   - Các đoạn không chồng nhau.
   - Hook không quá 80 ký tự.

   Sai thì gửi lại kèm lỗi, tối đa 2 lần.
3. Render từng đoạn ra `short_<n>.mp4`, ghi thêm `picks.json`.

### 6.7. PackagingWorker: các sản phẩm trên thành thư mục `packaging`

1. Sonnet `structured`. Đầu ra là `Packaging`:
   - `titles[10]`
   - `thumbnails[5]{headline ≤ 40, object ∈ danh sách Fluent}`
   - `description`
   - `tags[]`
2. Description được ghép thêm mốc chương (tính từ `chapters`) và danh sách nguồn.
3. Render 5 thumbnail ra `thumb_<n>.png`. Tạo `captions.srt` từ `words.json`, mỗi dòng tối đa 6 từ, tách dòng khi khoảng lặng dài hơn 0,6 giây.
4. Sản phẩm: thư mục `packaging.v<n>/` gồm `packaging.json`, `thumb_1..5.png`, `captions.srt`.

### 6.8. Đăng ký worker

`engine/workers/registry.py`: `build_workers(settings, mode)` với `mode ∈ {real, dry, dry-render}`.

| Thành phần | `real` | `dry` | `dry-render` |
|---|---|---|---|
| Claude | `ClaudeClient` | `FakeClaude` | `FakeClaude` |
| Renderer | `RemotionRenderer` | `FakeRenderer` | `RemotionRenderer` |
| YouTube, Reddit | thật | giả | giả |

Upload vẫn dùng `FakeWorker` cho tới sub-project 5.

## 7. Xử lý lỗi

| Tình huống | Cách xử lý |
|---|---|
| 429, 5xx, mạng, timeout, quota YouTube | `TransientError`, retry theo backoff của orchestrator |
| Xác thực, cấu hình, `BadRequest` | `PermanentError`, episode `FAILED` |
| JSON sai schema, kịch bản sai số từ hoặc thẻ nguồn, episode không qua validate, Shorts sai độ dài | Gửi lại kèm lỗi tối đa 2 lần; vẫn sai thì `PermanentError` và lưu output thô |
| Claude từ chối | `PermanentError` kèm category |
| Thiếu ổ đĩa (< 5 GB) | `PermanentError` trước khi render |
| Render lỗi | Retry 1 lần trong adapter, sau đó `TransientError` |
| Vượt ngân sách | `BudgetGuard` có sẵn, episode `BLOCKED` |
| Bí mật | `ANTHROPIC_API_KEY` và `YOUTUBE_API_KEY` lấy từ `.env` hoặc biến môi trường; không ghi log, không vào prompt hay sản phẩm |

## 8. Kiểm thử

- **Unit**, dùng `FakeClaude`, `FakeRenderer` và YouTube/Reddit giả, không gọi mạng:
  - `put_dir`: đổi tên trong một bước, hash manifest ổn định, stale và approval chạy với thư mục, dọn `tmp` khi lỗi.
  - Tính `usd` theo `pricing.yaml`.
  - `ClaudeClient` (dùng client SDK giả):
    - Ánh xạ từng loại lỗi.
    - Vòng sửa schema 2 lần.
    - `refusal` và `max_tokens`.
  - Từng worker:
    - Đúng file trong thư mục sản phẩm.
    - `note` có trong prompt.
    - Kiểm tra số từ và thẻ nguồn.
    - Ước timestamp: tổng thời lượng và thứ tự chữ.
    - Cảnh nối liền nhau.
    - Shorts đúng ranh giới câu, độ dài và không chồng nhau.
    - SRT đúng định dạng.
    - Lọc ý tưởng theo outlier và `--dry`.
- **Dry run:**
  - `engine dry-run`: tạo episode rồi chạy hết pipeline tới `FINAL_REVIEW` (các cổng được tự duyệt cho dry run). Xong trong vài giây.
  - `engine dry-run --render`: dùng format `explainer-test` và render thật video khoảng 1 phút cùng Shorts.
- **Smoke test thật** (chạy tay):
  - `engine smoke claude`: 1 lần gọi Haiku, in token và usd.
  - `engine ideas example-channel --dry`.

## 9. Tiêu chí xong

1. Toàn bộ `pytest` pass, gồm 96 test cũ. Studio `npm test` vẫn pass.
2. `engine dry-run` đi hết tới `FINAL_REVIEW`. `engine dry-run --render` ra `long.mp4` và Shorts mở xem được.
3. **Episode thật:** một episode `explainer-test` dùng Claude thật đi qua script, voice nháp, scenes, render, shorts và packaging, ra video, 3 Shorts, 5 thumbnail và SRT.
   - Ghi token và usd theo worker vào `docs/superpowers/notes/2026-12-10-first-real-episode.md`.
   - Ghi thêm số mục trong `missing.json`, để biết cần component gì.
4. `engine ideas example-channel --dry` với API thật trả về ít nhất 5 ý tưởng có bằng chứng.

## 10. Người dùng cần chuẩn bị

Chỉ cần ở bước 3–4 của tiêu chí xong:
- `ANTHROPIC_API_KEY` trong `.env`.
- YouTube Data API key: tạo trong Google Cloud Console, bật YouTube Data API v3. README backend sẽ có hướng dẫn.

## 11. Rủi ro và quyết định đã chốt

- **Timestamp nháp lệch so với giọng thật.** SceneWorker chỉ dựa vào ranh giới câu, nên khi có TTS thật chỉ cần chạy lại từ bước voice. Các bước sau tự stale theo cơ chế có sẵn.
- **Chất lượng cảnh khi chỉ có 14 component.** Chấp nhận cho v1. `missing.json` gom nhu cầu để quyết định làm ComponentAuthor.
- **Reddit có thể chặn hoặc giới hạn tần suất truy cập.** Một nguồn lỗi không làm hỏng lần chạy (6.1 bước 4).
- **Giá model có thể đổi.** Giá nằm trong `pricing.yaml`; ngân sách vẫn tính bằng token nên không phụ thuộc giá.
