# Backend foundation: việc cần làm tiếp cho các sub-project sau

Rút ra từ review cuối của nhánh `feat/backend-foundation`.

## SP5 (API + worker dùng chung DB)

- `ApprovalService.decide`: thêm `AND status='PENDING'` vào UPDATE và kiểm tra rowcount.
- Thêm partial unique index cho job đang mở: `jobs(episode_id) WHERE status IN ('QUEUED','RUNNING')`.
- Whitelist `kind` / `ext` ở biên API (chống path traversal).
- Đặt `busy_timeout` rõ ràng; mỗi request một connection (`check_same_thread`).
- Ghi audit event cho job retry, job cancel và approval hết hạn.
- `load_config` với root sai nên báo lỗi, không in "OK: 0 channel(s)".
- UI: bắt buộc nhập note khi reject script/final.
- Cho sửa riêng packaging ở final gate (chọn title/thumbnail không cần render lại), ví dụ cho `packaging` revisable và quay về FINAL_REVIEW.
- Thông báo rõ hơn khi revise script đang ở SCRIPT_DRAFTING sau một lần reject.
- Chuyển trạng thái nhiều bước chưa atomic; UploadWorker cần idempotency key.
- Upload: "BLOCKED đến khi YouTube reset quota rồi tự resume" (spec mục 10) cần exception riêng và timestamp blocked-until.

## SP2

- `recover_running` tiêu một lượt retry khi reboot (quan trọng với job GPU dài).

## SP3

- FormatPack: ràng buộc aspect theo kind; kiểm tra khoảng min < max.

## SP4

- Budget check nên cộng dồn các estimate trùng kind.
- Validate JSON của topic khi revise.

## Khác

- Pack pin dùng HEAD của repo (bỏ qua thay đổi chưa commit); sau này pin hash theo từng pack.

## Còn lại sau review cuối (SP5)

- Trong `run_once`, các nhánh "job không còn hiện hành" (thành công, vượt ngân sách, lỗi tạm thời) thoát ra mà không đóng job. Nếu episode bị chuyển trạng thái mà job không bị hủy trước, job sẽ kẹt ở RUNNING. Hiện chưa xảy ra được (`revise` luôn hủy job trước), nhưng khi có API chạy song song thì nên `cancel` job ở các nhánh này.
- Nếu `advance()` lỗi sau khi job đã `complete`, lỗi bị nuốt và episode đứng yên tới lần `startup()` kế tiếp. Nên ghi audit hoặc đánh dấu FAILED.
