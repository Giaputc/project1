# Kịch bản demo — Chatbot tư vấn sinh viên UTC (5–7 phút)

## 0. Chuẩn bị (trước khi demo)
- Chạy backend + frontend:
  - Terminal 1: `cd /home/phamvangiap/Projects/project1 && make dev-api`
  - Terminal 2: `cd /home/phamvangiap/Projects/project1 && make dev-web`
- Kiểm tra: `curl http://localhost:8000/health` → `ollama.ok: true`, `corpus.loaded: true`.
- Mở: http://localhost:3000

**Tài khoản**
- Sinh viên/Khách: bấm “Vào với tư cách Khách” (hoặc tài khoản sinh viên do admin tạo)
- Cán bộ: `canbo / canbo123`
- Admin: `admin / admin123`

**Mẹo demo**
- Dùng 2 trình duyệt/cửa sổ ẩn danh để đăng nhập song song (Sinh viên và Cán bộ/Admin).
- Với luồng feedback, dùng nút **“Đánh giá chi tiết”** (chọn ≥4 sao + nhập nhận xét) để đúng kịch bản rà soát.

---

## 1. Hỏi đáp RAG có nguồn trích dẫn (≈1 phút)
**Người thực hiện:** Sinh viên (Khách)

1. Đăng nhập bằng “Vào với tư cách Khách”.
2. Hỏi: `Điều kiện xét học bổng là gì?`
3. Chỉ ra trên màn hình:
   - Câu trả lời được sinh ra (streaming).
   - Nguồn trích dẫn `[T1] ...` (chunk/trang/tag).
   - Chip `#tag` / quyết định router và lý do (`why`).
4. (Tuỳ chọn) Bật “Hiện ngữ cảnh RAG” để show prompt/context gửi cho LLM.

**Kỳ vọng:** Trả lời đúng nội dung sổ tay, có nguồn.

---

## 2. Câu hỏi mơ hồ → ASK_BACK chọn chủ đề (≈45 giây)
**Người thực hiện:** Sinh viên

1. Hỏi: `Học bổng thì sao?`
2. Khi hệ thống hỏi lại (ASK_BACK), chỉ ra các chip hashtag gợi ý.
3. Bấm một chip (ví dụ `#hoc-bong`).
4. Hệ thống hỏi lại với chủ đề đã chọn và trả lời có trọng tâm hơn.

**Kỳ vọng:** Router nhận diện mơ hồ, người dùng chọn tag để làm rõ.

---

## 3. Đánh giá câu trả lời → vào hàng rà soát (≈1 phút)
**Người thực hiện:** Sinh viên

1. Ở câu trả lời vừa nhận (có answer), bấm **“✎ Đánh giá chi tiết”**.
2. Chọn **4–5 sao**, nhập nhận xét (vd: `Câu trả lời đúng và dễ hiểu`).
3. Bấm gửi.

**Kỳ vọng:** Hiện “Cảm ơn phản hồi…”; feedback vote up + ≥4 sao được đưa vào hàng rà soát.

> Không dùng 👍 nhanh cho kịch bản này vì nút 👍 gửi ngay 5 sao và khóa form, không nhập được nhận xét.

---

## 4. Cán bộ rà soát phản hồi (≈1 phút)
**Người thực hiện:** Cán bộ (`canbo / canbo123`)

1. Đăng nhập cán bộ.
2. Mở panel **Tri thức & phê duyệt**.
3. Tab **Phản hồi SV**: chỉ ra sao/nhận xét sinh viên vừa gửi.
4. Tab **Đáp án rà soát** → lọc “Chờ rà soát”.
5. Mở item, kiểm tra câu hỏi/câu trả lời/feedback.
6. (Tuỳ chọn) Sửa lại câu trả lời cho chuẩn.
7. Chọn **“✓ Hữu ích — trình quản trị”**.

**Kỳ vọng:** Item chuyển sang trạng thái `da_rasoat` (chờ admin phê duyệt).

---

## 5. Admin phê duyệt → đưa vào tri thức (≈1 phút)
**Người thực hiện:** Admin (`admin / admin123`)

1. Đăng nhập admin.
2. Mở **Tri thức & phê duyệt** → tab **Đáp án rà soát** → lọc “Chờ phê duyệt”.
3. Bấm **Phê duyệt & đưa vào tri thức**.
4. Chỉ ra kết quả reload corpus (nếu UI hiển thị).

**Kỳ vọng:** Đáp án được duyệt, hệ thống thêm vào tri thức và reload corpus.

---

## 6. Hỏi lại để thấy “AI học từ phản hồi” (≈30 giây)
**Người thực hiện:** Sinh viên

1. Quay lại phiên sinh viên.
2. Hỏi lại: `Điều kiện xét học bổng là gì?`
3. Kiểm tra nguồn trích dẫn.

**Kỳ vọng:** Có thể xuất hiện nguồn tri thức đã duyệt dạng `TL-...` (ngoài chunk sổ tay).

---

## 7. Câu ngoài phạm vi → tự chuyển cán bộ → trả lời (≈1–2 phút)
**Người thực hiện:** Sinh viên → Cán bộ → Sinh viên

1. **Sinh viên** hỏi: `Thời tiết Hà Nội hôm nay?`
2. Chỉ ra: badge `NGOÀI TÀI LIỆU` và trạng thái `ĐÃ CHUYỂN CÁN BỘ`.
3. **Cán bộ** mở **Hàng chờ câu hỏi** → thấy câu mới `cho_xu_ly`.
4. Cán bộ nhập câu trả lời và gửi.
5. **Sinh viên** mở chuông **Thông báo 🔔**.

**Kỳ vọng:** Câu ngoài phạm vi được chuyển cán bộ; cán bộ trả lời xong sinh viên nhận thông báo có nội dung.

---

## 8. Quản trị & báo cáo (≈45 giây, nếu còn thời gian)
**Người thực hiện:** Admin

1. Mở **Báo cáo hệ thống** (panel admin, hoặc API `GET /api/admin/reports?days=7`).
2. Chỉ ra nhanh:
   - Số tin nhắn/phiên/người dùng/feedback.
   - Hàng chờ đang chờ/đã trả lời.
   - Quyết định router (ANSWER/ASK_BACK/OUT_OF_SCOPE).
   - Câu hỏi phổ biến, hiệu suất cán bộ, pending review.
3. (Tuỳ chọn) Mở **Người dùng & phân quyền** hoặc **Chủ đề/phòng ban** để show quản trị D5/D6.
4. (Tuỳ chọn) Mở tab tham số/tag để show admin chỉnh RAG.

---

## Kết thúc demo (1 câu chốt)
> Hệ thống trả lời theo tài liệu sổ tay UTC (có nguồn), xử lý được câu mơ hồ/câu ngoài phạm vi, và có vòng lặp nghiệp vụ: sinh viên đánh giá → cán bộ rà soát → admin phê duyệt → tri thức được nạp lại để AI dùng cho các câu sau.
