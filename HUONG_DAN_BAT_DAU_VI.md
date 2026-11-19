# HƯỚNG DẪN SỬ DỤNG — InternPilot AI Build-Ready Kit

**Kit này là bộ đặc tả và prompt để Claude Code xây ứng dụng, CHƯA PHẢI website hay agent đang chạy.**

## Bạn cần chuẩn bị
1. Tạo repository **Private** tên `internpilot-ai` trên GitHub; giải nén ZIP rồi upload các file/folder vào root repo. Không upload cả ZIP thành một file đơn lẻ.
2. Mở Claude Code trong folder repo. Cho Claude đọc `README.md`, `CLAUDE.md` và `00_START_WITH_P0.md`.
3. Gửi **Prompt 0** để Claude review kiến trúc, database/security và tạo decision docs. Prompt 0 **không code**; kiểm tra/duyệt rồi mới sang P1.
4. Chạy lần lượt P1–P7; mỗi lần kiểm tra tests, demo thực tế, file đã sửa và phase gate (`checklists/PHASE_GATE.md`).
5. Kết nối Supabase, Gmail, Claude API, Vercel khi đúng phase và khi bạn sẵn sàng cung cấp quyền qua giao diện chính thức. Không paste token hoặc file CV thật vào prompt hoặc repo public.

## Tám prompts
- **P0:** Architecture / plan review (chưa code).
- **P1:** Foundation + Supabase Auth + private master CV và verified facts.
- **P2:** Read-only Job Scout Greenhouse + Lever, dedupe, dashboard.
- **P3:** Hard eligibility + matching score + evidence gaps.
- **P4:** Tailored DOCX/PDF CV + factual QA.
- **P5:** Dashboard duyệt từng job/package; revision và history.
- **P6:** Assisted apply + safe mock executor + tracking; live auto-apply mặc định TẮT.
- **P7:** Deploy, security tests, daily schedule, UAT và runbook.

## Input cá nhân chưa được cung cấp/kiểm chứng
- Master CV bản gốc, mốc employment và con số KPI có bằng chứng.
- Thời gian internship chính xác, điều kiện work authorization, quy định của university, thông tin email/phone.
- Những nội dung trên phải được cung cấp qua ứng dụng riêng tư và được bạn duyệt; Claude không được tự tạo.

## Bản đầu tiên nên dùng
Sau **P4**, bạn đã có shortlist + tailored CV. Sau **P5**, bạn có thể duyệt CV rồi tự submit trên trang của công ty. P6/P7 mới xử lý luồng assisted automation và deploy hoàn chỉnh.

## Các file nên đọc trước
- `docs/01_PRD.md` — logic sản phẩm
- `docs/02_ARCHITECTURE.md` — hệ thống
- `docs/05_TEST_PLAN.md` — test cases
- `docs/06_SECURITY_AND_POLICY.md` — data privacy, approval, auto-apply
- `prompts/P0_Architecture_and_Contract_Freeze.md` — prompt bắt đầu

**Không bật live submission cho đến khi có per-job human approval, và không gửi hàng loạt vào ATS không cho phép automation.**
