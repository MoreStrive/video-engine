# Bàn giao sub-project 4 (Claude pipeline) — 13/12/2026

Tài liệu này để tiếp tục công việc trên máy khác. Đọc cùng:
- Spec: `docs/superpowers/specs/2026-12-10-claude-pipeline-design.md`
- Plan: `docs/superpowers/plans/2026-12-10-claude-pipeline.md`
- Hướng dẫn chạy: `backend/README.md`

## 1. Trạng thái

- Nhánh `feat/claude-pipeline` (từ `master` ở `70d26e6`). Đã đẩy lên `github.com/MoreStrive/video-engine`. Chủ repo tự tạo PR và merge.
- Task 1–14 của plan đã xong. Mỗi task đã qua review riêng. Review tổng (Opus) và đợt sửa cuối đã qua review lại.
- Test: backend **215 pass**, studio **81 pass**. Không test nào gọi mạng.
- `dry-run --render` (Claude giả, render thật) chạy hết tới `UPLOADED_PRIVATE`:
  - Ra 1 video dài khoảng 2,5 phút, 3 Shorts, 5 thumbnail và ảnh tổng hợp cảnh.
  - Trên laptop i5-8250U mất **12 phút 44 giây**.
  - Lần chạy này dùng code trước đợt sửa cuối; phần sửa đã có test riêng.
- **Chưa làm:** Task 15, tức nghiệm thu bằng key thật (`smoke claude`, `ideas --dry`, `run-episode --format explainer-test`). Lý do: chưa có Anthropic API key, và chủ dự án muốn để dành lượt Claude cho công việc ở công ty.

## 2. Hướng mới: generate bằng Antigravity CLI (`agy`) thay cho Claude

Quyết định của chủ dự án:
- Toàn bộ phần generate (ý tưởng, kịch bản, cảnh, Shorts, packaging) chạy bằng Antigravity CLI qua gói Google AI Pro.
- Không dùng Claude. Không dán thủ công, vì pipeline vẫn là bán tự động.
- **Test khả năng trước**: việc nào `agy` không làm được thì ghi lại để tìm cách xử lý.

### 2.1. Những gì đã biết về `agy`

Nguồn là tài liệu chính thức và diễn đàn. Cần xác minh lại bằng `agy --help` trên máy thật.

- Cài trên Windows: `curl -fsSL https://antigravity.google/cli/install.cmd -o install.cmd && install.cmd && del install.cmd`.
  - Trên máy của chủ dự án, file chạy nằm ở `C:\Users\minhn\AppData\Local\agy\bin\agy.exe`.
  - Model mặc định hiện là "Gemini 4 Neon · high".
- Chế độ headless:
  - `agy -p "<prompt>"` chạy không tương tác.
  - `--output-format text|json|stream-json`. Với `json`, kết quả có `response` và `usage`.
  - `--json-schema <schema|file>` ép đầu ra theo schema; kết quả nằm ở `structured_output`.
- Lần đầu chạy trong một thư mục, `agy` hỏi có tin thư mục đó không. **Chỉ tin thư mục dự án, không tin `C:\`.**
- Rủi ro đã biết:
  - Có báo lỗi `agy -p` bị treo trên Windows khi chuyển hướng output ra file (issue #318, phiên bản 1.0.6).
  - Hạn mức gói Pro không xem được và hay bị báo hết lượt. Lượt headless dùng chung hạn mức 5 giờ và hạn mức tuần với lúc dùng tay.
  - Gói cá nhân chỉ dành cho chính người đăng ký dùng.
- Gemini CLI đã bị thay bằng `agy` cho tài khoản cá nhân từ 18/6/2026.

### 2.2. Bộ test khả năng cần chạy (trên máy đã cài và đăng nhập `agy`)

| # | Bài test | Đối chiếu bước pipeline | Kết quả |
|---|---|---|---|
| 1 | Prompt đơn giản; đo thời gian; đọc `usage` | `smoke` | chưa chạy |
| 2 | Gọi từ Python `subprocess` trên Windows (lỗi treo #318) | mọi bước | chưa chạy |
| 3 | `--json-schema` với schema `Outline` (backend/engine/workers/script.py) | outline, factcheck, scenes, shorts, packaging, ideas | chưa chạy |
| 4 | Viết kịch bản khoảng 400 từ có thẻ `[s1]`; kiểm tra bằng `script_errors` | write | chưa chạy |
| 5 | Tìm web, trả về ít nhất 5 nguồn có URL thật | research | chưa chạy |
| 6 | Prompt dài với danh sách component và cảnh (prompt `scenes.md.j2`) | scenes | chưa chạy |
| 7 | Chọn model (bản mạnh và bản nhanh) | mọi bước | chưa chạy |
| 8 | Thông báo hết lượt có dạng gì, có giờ reset không | chờ và thử lại | chưa chạy |

Ghi kết quả vào `docs/superpowers/notes/2026-12-13-antigravity-capability-test.md`: mỗi bài ghi đạt hay không, bằng chứng (lệnh, output rút gọn, thời gian) và hướng xử lý nếu không đạt.

### 2.3. Thiết kế dự kiến (làm sau khi test xong)

- Thêm adapter `AgyCLI` trong `backend/engine/adapters/`.
  - Kế thừa `ClaudeBase`, để dùng lại vòng kiểm tra và tự sửa lỗi (`_loop`, `MAX_REPAIRS=2`).
  - Gọi `agy -p ... --output-format json [--json-schema ...]` qua `subprocess`, không dùng shell.
- Chọn nguồn trong cấu hình bằng `provider: agy`. Model chọn theo từng task trong `models.yaml`. Code Claude API giữ nguyên, mặc định không gọi.
- Khi gặp lỗi hết lượt: đọc giờ reset rồi ném `TransientError`. Job được xếp lại theo cơ chế chờ có sẵn (`run-episode` đã tự chờ), không thử lại dồn dập.
- Bảng `costs` ghi `model=agy`, số token nếu `usage` có, và USD = 0.
- Thêm lệnh `engine smoke agy`.
- Test dùng tiến trình giả, không gọi thật.
- Nếu `agy` headless không tìm web được: engine tự lấy nguồn (tìm và đọc trang), rồi đưa nội dung cho Gemini tóm tắt.

## 3. Việc còn lại sau đó

1. Sub-project 2: giọng đọc thật (TTS trên GPU RunPod). Hiện voice chỉ là WAV im lặng có mốc thời gian từng chữ, nên video chưa đăng được.
2. Sub-project 5: dashboard, upload YouTube, n8n. Cần brainstorm và viết spec riêng.
   - Dashboard phải hiển thị `factcheck.json` ở cổng duyệt kịch bản.
3. Nghiệm thu Task 15 nếu sau này có API key.

## 4. Quyết định đã chốt trong lúc làm (rulings)

- Không bật server-side fallback beta của Claude API.
- Kịch bản chỉ có hai bước kiểm tra như spec 6.2: số từ ±15% và thẻ nguồn có trong `sources`. Không kiểm tra số thẻ hay số chương.
- Fact-check chỉ để tham khảo; người duyệt xem ở cổng duyệt kịch bản.
- Chủ đề cấm (banned topics) chỉ nằm trong prompt. Ý tưởng luôn dừng ở cổng duyệt chủ đề để người quyết.
- Không kiểm tra luật chương của YouTube (ít nhất 3 chương, mỗi chương ít nhất 10 giây). `explainer-long` có 5 chương.
- Tiêu đề lấy từ YouTube và Reddit được coi là dữ liệu không tin cậy: gộp khoảng trắng, cắt ở 200 ký tự, và đặt trong khối `<candidates>`.
- Mô tả video cuối cùng, sau khi ghép chương và nguồn, phải ≤ 5000 ký tự. Việc này được kiểm tra trong vòng tự sửa lỗi.
- Key API không được truyền sang tiến trình Remotion hay Chromium.

## 5. Điểm nhỏ đã ghi lại, chưa sửa (tồn đọng)

- `put_dir` có thể để lại thư mục mồ côi nếu lỗi khi ghi DB, làm lần thử lại bị kẹt.
- `input_path` báo "None" khi `name=None`.
- Thư mục tmp giả định chỉ có một tiến trình worker.
- `Pricing.load` và `ModelTable.load` báo lỗi khó hiểu khi YAML sai. Key override model sai trong profile bị bỏ qua mà không báo.
- Claude adapter: các `stop_reason` khác chưa xử lý; bước research không dùng streaming; output thô trước đó không được lưu khi lỗi xảy ra giữa vòng sửa.
- Remotion adapter:
  - Lỗi cố định (do input sai) vẫn bị thử lại.
  - `OSError` khi chạy `node` chưa được chuyển thành lỗi của engine.
  - Tên file media có thể trùng `episode.json`.
  - Kiểm tra dung lượng đĩa chỉ xét ổ chứa output.
- Nguồn ý tưởng:
  - Chưa xử lý `IncompleteRead`.
  - `limit` của Reddit không bị chặn trên.
  - Danh sách ứng viên bị cắt theo thứ tự nguồn.
  - Chưa loại URL trùng giữa các nguồn.
  - Chi phí bước ý tưởng chỉ in ra, không lưu vào DB.
- Narration:
  - Dấu `#`, `_`, `>`, `*` bị xoá cả khi nằm trong câu.
  - Dòng tiêu đề không phải `##` bị bỏ.
  - Tách câu sai với `."` và `U.S.`.
- Script: bản sửa kịch bản lỗi `FileNotFoundError` khi bản trước thiếu `sources.json`. Chỉ số câu trong fact-check có thể lệch.
- Scenes: lỗi studio báo chương `c<N>` ngoài phạm vi gây `IndexError`; chương không có câu nào thì không lên cảnh được.
- Shorts: hook vẫn bị kiểm tra dù `allow_hook_line=false`.
- Packaging: `build_srt` giả định danh sách từ đã sắp xếp; chưa kiểm tra tiêu đề trùng.
- Orchestrator: `_record_spend` nằm trong `finally`, nên nếu chính nó lỗi sẽ che mất lỗi của worker.
