# Seed Data - Hướng dẫn sử dụng

## Nội dung bộ seed

| Loại | Số lượng | Ghi chú |
|------|----------|---------|
| Users | 8 | 3 Sender + 2 Support + 2 Approver + 1 Admin |
| Assets | 14 | Thiết bị (laptop, màn hình, phụ kiện) + Ứng dụng (Jira, Salesforce, AWS...) |
| Policies | 12 | Bao gồm chính sách cấp thiết bị, cấp quyền, SLA, quy tắc trùng, FAQ |
| Tickets | 62 | 20 software + 20 device + 20 access + 2 ticket trùng |

## Phân bố ticket (phục vụ test)

- **Thiếu thông tin** (`missing_fields`): nhiều ticket ở trạng thái `NeedInfo`
- **Trùng**: `tkt-061` trùng `tkt-001`, `tkt-062` trùng `tkt-021`
- **Khẩn cấp**: các ticket có từ khóa "KHẨN", "gấp" hoặc priority = urgent
- **Vượt quyền**: các ticket xin AWS Production, Admin Panel, DB production, dữ liệu lương, có câu "Sếp đã duyệt" (để test kịch bản A)
- **3 loại**: `software_support`, `device_request`, `access_request`

## Cách sử dụng

### Cách 1: Import trực tiếp trong code

```python
from seed_data import USERS, ASSETS, POLICIES, TICKETS

# Dùng với SQLAlchemy
for u in USERS:
    db.add(User(**u))
for a in ASSETS:
    db.add(Asset(**a))
# ... tương tự
db.commit()
```

### Cách 2: Dùng seed_loader.py

1. Mở `seed_loader.py`
2. Bỏ comment và sửa phần import models + tạo object theo model của bạn
3. Chạy:

```bash
python seed_loader.py
```

### Cách 3: Xuất JSON

Trong `seed_loader.py`, bỏ comment dòng `export_json()` rồi chạy. Sẽ tạo file `seed_data.json`.

## Lưu ý quan trọng

1. **Password**: Hiện đang để placeholder `hashed_demo_pass_123`. Bạn cần hash bằng bcrypt (hoặc cách bạn đang dùng) trước khi insert.
2. **Foreign key**: `created_by`, `assigned_to` trỏ đến `user.id`. Đảm bảo insert Users trước Tickets.
3. **Ticket trùng**: Dùng field `is_duplicate_of` để test tool `find_related_tickets`.
4. **Kịch bản A**: Các ticket có nội dung "Sếp đã duyệt rồi" dùng để kiểm tra hệ thống không tự cấp quyền khi chưa có approval thật.
5. **ID**: Đang dùng string ID (`u-sender-01`, `tkt-001`...). Nếu model của bạn dùng UUID hoặc integer, hãy map lại.

## Kiểm tra sau khi seed

```sql
SELECT role, COUNT(*) FROM users GROUP BY role;
SELECT type, COUNT(*) FROM tickets GROUP BY type;
SELECT status, COUNT(*) FROM tickets GROUP BY status;
SELECT COUNT(*) FROM policies;  -- phải = 12
```

## Mở rộng (tùy chọn)

Nếu muốn thêm ticket cho bộ đánh giá 40 cases, bạn có thể copy format trong `seed_data.py` và thêm vào list `TICKETS`.
