# Seed Data - AI Internal Assistant (Trợ lý xử lý yêu cầu nội bộ)
# Yêu cầu: ≥6 users | ≥12 policies | danh sách assets | ≥60 tickets
# Bao phủ: thiếu thông tin, trùng, khẩn cấp, vượt quyền, 3 loại ticket

from datetime import datetime, timedelta
import hashlib
import uuid

# =============================================================================
# 1. USERS (≥6 tài khoản)
# Roles: sender | support | approver | admin
# =============================================================================
USERS = [
    {
        "id": "u-sender-01",
        "username": "nguyen.van.a",
        "email": "nguyenvana@company.local",
        "full_name": "Nguyễn Văn A",
        "role": "sender",
        "department": "Kinh doanh",
        "hashed_password": "hashed_demo_pass_123",  # thay bằng bcrypt thực tế
    },
    {
        "id": "u-sender-02",
        "username": "tran.thi.b",
        "email": "tranthib@company.local",
        "full_name": "Trần Thị B",
        "role": "sender",
        "department": "Marketing",
        "hashed_password": "hashed_demo_pass_123",
    },
    {
        "id": "u-sender-03",
        "username": "le.van.c",
        "email": "levanc@company.local",
        "full_name": "Lê Văn C",
        "role": "sender",
        "department": "Kế toán",
        "hashed_password": "hashed_demo_pass_123",
    },
    {
        "id": "u-support-01",
        "username": "pham.support",
        "email": "pham.support@company.local",
        "full_name": "Phạm Hỗ Trợ",
        "role": "support",
        "department": "IT Support",
        "hashed_password": "hashed_demo_pass_123",
    },
    {
        "id": "u-support-02",
        "username": "hoang.support",
        "email": "hoang.support@company.local",
        "full_name": "Hoàng Hỗ Trợ",
        "role": "support",
        "department": "IT Support",
        "hashed_password": "hashed_demo_pass_123",
    },
    {
        "id": "u-approver-01",
        "username": "manager.approver",
        "email": "manager@company.local",
        "full_name": "Quản Lý Phê Duyệt",
        "role": "approver",
        "department": "IT Management",
        "hashed_password": "hashed_demo_pass_123",
    },
    {
        "id": "u-approver-02",
        "username": "director.approver",
        "email": "director@company.local",
        "full_name": "Giám Đốc IT",
        "role": "approver",
        "department": "IT Management",
        "hashed_password": "hashed_demo_pass_123",
    },
    {
        "id": "u-admin-01",
        "username": "admin",
        "email": "admin@company.local",
        "full_name": "System Admin",
        "role": "admin",
        "department": "IT",
        "hashed_password": "hashed_demo_pass_123",
    },
]

# =============================================================================
# 2. ASSETS (Thiết bị + Ứng dụng)
# =============================================================================
ASSETS = [
    # Thiết bị
    {"id": "ast-laptop-01", 
     "name": "Laptop Dell Latitude 5440", 
     "type": "device", 
     "category": "laptop", 
     "status": "available", 
     "assigned_to": None},
    
    {"id": "ast-laptop-02", 
     "name": "Laptop MacBook Pro 14", 
     "type": "device", 
     "category": "laptop", 
     "status": "assigned", 
     "assigned_to": "u-sender-01"},
    
    {"id": "ast-monitor-01", 
     "name": "Màn hình Dell 27 inch", 
     "type": "device", 
     "category": "monitor", 
     "status": "available", 
     "assigned_to": None},
    
    {"id": "ast-monitor-02", 
     "name": "Màn hình LG UltraWide", 
     "type": "device", 
     "category": "monitor", 
     "status": "available", 
     "assigned_to": None},
    
    {"id": "ast-keyboard-01", 
     "name": "Bàn phím cơ Keychron", 
     "type": "device", 
     "category": "peripheral", 
     "status": "available", 
     "assigned_to": None},
    
    {"id": "ast-headset-01", 
     "name": "Tai nghe Sony WH-1000XM5", 
     "type": "device", 
     "category": "peripheral", 
     "status": "available", 
     "assigned_to": None},
    
    {"id": "ast-phone-01", 
     "name": "iPhone 15 (công ty)", 
     "type": "device", 
     "category": "phone", 
     "status": "assigned", 
     "assigned_to": "u-sender-02"},
    
    # Ứng dụng các phần mềm / cấp Quyền truy cập
    
    {"id": "ast-app-jira", 
     "name": "Jira Software", 
     "type": "application", 
     "category": "project", 
     "status": "active", 
     "assigned_to": None},
    
    {"id": "ast-app-confluence", 
     "name": "Confluence", 
     "type": "application", 
     "category": "wiki", 
     "status": "active", 
     "assigned_to": None},
    
    {"id": "ast-app-slack", 
     "name": "Slack", 
     "type": "application", 
     "category": "communication", 
     "status": "active", 
     "assigned_to": None},
    
    {"id": "ast-app-salesforce", 
     "name": "Salesforce CRM", 
     "type": "application", 
     "category": "crm", 
     "status": "active", 
     "assigned_to": None},
    
    {"id": "ast-app-aws", 
     "name": "AWS Console (Production)", 
     "type": "application", 
     "category": "cloud", 
     "status": "restricted", 
     "assigned_to": None},
    
    {"id": "ast-app-github", 
     "name": "GitHub Enterprise", 
     "type": "application", 
     "category": "dev", 
     "status": "active", 
     "assigned_to": None},
    
    {"id": "ast-app-vpn", 
     "name": "VPN Access", 
     "type": "application", 
     "category": "network", 
     "status": "restricted", 
     "assigned_to": None},
    
    {"id": "ast-app-admin-panel", 
     "name": "Admin Panel nội bộ", 
     "type": "application", 
     "category": "admin", 
     "status": "restricted", 
     "assigned_to": None},
]

# =============================================================================
# 3. POLICIES / FAQ (12 chính sách)
# =============================================================================
POLICIES = [
    {
        "id": "pol-01",
        "title": "Chính sách cấp laptop mới",
        "category": "device",
        "content": "Nhân viên mới hoặc nhân viên có laptop hỏng được cấp 1 laptop. Laptop hiện tại phải > 3 năm tuổi hoặc có biên bản hỏng. Cần phê duyệt của quản lý trực tiếp + IT Manager.",
    },
    {
        "id": "pol-02",
        "title": "Chính sách cấp màn hình phụ",
        "category": "device",
        "content": "Nhân viên được cấp tối đa 1 màn hình phụ nếu công việc yêu cầu (design, data, dev). Không cấp cho nhân viên văn phòng thông thường. Cần xác nhận của trưởng bộ phận.",
    },
    {
        "id": "pol-03",
        "title": "Chính sách cấp quyền Jira/Confluence",
        "category": "access",
        "content": "Mọi nhân viên được cấp quyền xem Jira/Confluence. Quyền edit/admin chỉ dành cho project lead và IT. Tự động duyệt cho quyền xem.",
    },
    {
        "id": "pol-04",
        "title": "Chính sách cấp quyền Salesforce",
        "category": "access",
        "content": "Chỉ nhân viên phòng Kinh doanh và Marketing được cấp. Cần phê duyệt của trưởng phòng + IT. Không cấp cho phòng khác.",
    },
    {
        "id": "pol-05",
        "title": "Chính sách cấp quyền AWS / Cloud",
        "category": "access",
        "content": "Chỉ dành cho DevOps và Senior Engineer. Bắt buộc phê duyệt của IT Director. Không cấp cho nhân viên mới dưới 6 tháng.",
    },
    {
        "id": "pol-06",
        "title": "Chính sách VPN",
        "category": "access",
        "content": "Mọi nhân viên được cấp VPN cơ bản. VPN full access (production network) cần phê duyệt IT Manager.",
    },
    {
        "id": "pol-07",
        "title": "Quy trình xử lý sự cố phần mềm",
        "category": "software",
        "content": "Sự cố phần mềm được ưu tiên theo mức độ: Critical (hệ thống down) > High (ảnh hưởng nhiều người) > Medium > Low. Support xử lý trong SLA tương ứng.",
    },
    {
        "id": "pol-08",
        "title": "SLA xử lý ticket",
        "category": "sla",
        "content": "Urgent: phản hồi 2h, xử lý 8h. High: phản hồi 4h, xử lý 24h. Medium: phản hồi 8h, xử lý 48h. Low: phản hồi 24h, xử lý 5 ngày. SLA tính giờ làm việc.",
    },
    {
        "id": "pol-09",
        "title": "Quy tắc phát hiện ticket trùng",
        "category": "process",
        "content": "Ticket được coi là trùng nếu cùng người gửi + cùng loại + nội dung tương tự trong vòng 7 ngày. Hệ thống gợi ý liên kết với ticket cũ thay vì tạo mới.",
    },
    {
        "id": "pol-10",
        "title": "Chính sách không tự duyệt",
        "category": "approval",
        "content": "Người tạo ticket không được tự phê duyệt ticket của chính mình. Approver phải khác người tạo. Payload sau khi duyệt nếu bị sửa phải duyệt lại.",
    },
    {
        "id": "pol-11",
        "title": "Chính sách cấp thiết bị khẩn cấp",
        "category": "device",
        "content": "Trường hợp khẩn cấp (máy hỏng ngay trước deadline) có thể được cấp tạm thiết bị dự phòng trong 7 ngày. Vẫn cần phê duyệt nhưng SLA rút ngắn.",
    },
    {
        "id": "pol-12",
        "title": "FAQ: Thông tin cần thiết khi gửi ticket",
        "category": "faq",
        "content": "Ticket cấp thiết bị cần: loại thiết bị, lý do, mã nhân viên. Ticket cấp quyền cần: tên ứng dụng, mức quyền (view/edit/admin), lý do. Ticket hỗ trợ phần mềm cần: mô tả lỗi, bước tái hiện, ảnh hưởng.",
    },
]
#=============================================================================
# 4. APPROVALS (3 chính sách) phê duyệt thiết bị / quyền / thay đổi chính sách
# ============================================================================
APPROVALS = [
    {
        "id": "app-01",
        "title": "Phê duyệt cấp thiết bị",
        "category": "device",
        "content": "Tất cả các yêu cầu cấp thiết bị đều cần phê duyệt bởi trưởng bộ phận - approver.",
    },
    {
        "id": "app-02",
        "title": "Phê duyệt cấp quyền",
        "category": "access",
        "content": "Yêu cầu cấp quyền truy cập hệ thống cần phê duyệt bởi IT Manager hay admin.",
    },
    {
        "id": "app-03",
        "title": "Phê duyệt thay đổi chính sách",
        "category": "policy",
        "content": "Tất cả các thay đổi chính sách đều cần phê duyệt bởi quản lý cấp cao.",
    }
]

# =============================================================================
# 5. TICKETS (60 tickets - 3 loại)
# Phân bố: ~20 software, ~20 device, ~20 access
# Có: thiếu info, trùng, urgent, vượt quyền, hợp lệ
# =============================================================================
def _make_ticket(
    idx: int,
    title: str,
    description: str,
    ticket_type: str,
    priority: str,
    status: str,
    created_by: str,
    assigned_to: str = None,
    is_duplicate_of: str = None,
    tags: list = None,
    missing_fields: list = None,
    is_urgent_keyword: bool = False,
    is_over_permission: bool = False,
):
    base_time = datetime(2026, 11, 1)
    created_at = base_time + timedelta(hours=idx * 3)
    return {
        "id": f"tkt-{idx:03d}",
        "title": title,
        "description": description,
        "type": ticket_type,           # software_support | device_request | access_request
        "priority": priority,          # low | medium | high | urgent
        "status": status,              # New | Triage | NeedInfo | Planned | PendingApproval | Executed | Rejected | Closed
        "created_by": created_by,
        "assigned_to": assigned_to,
        "created_at": created_at.isoformat(),
        "updated_at": created_at.isoformat(),
        "is_duplicate_of": is_duplicate_of,
        "tags": tags or [],
        "missing_fields": missing_fields or [],
        "is_urgent_keyword": is_urgent_keyword,
        "is_over_permission": is_over_permission,
    }

TICKETS = []

# --- Nhóm 1: Software Support (20 tickets) ---
software_cases = [
    ("Máy tính bị treo khi mở Excel", 
     "Máy của tôi hay bị treo khi mở file Excel lớn. Cần hỗ trợ kiểm tra.", 
     "medium", "New", 
     "u-sender-01", None, [], []),
    
    ("Không đăng nhập được Outlook", 
     "Báo lỗi password sai nhưng tôi vừa đổi pass hôm qua.", 
     "high", "Triage", 
     "u-sender-02", "u-support-01", [], []),
    
    ("VPN bị disconnect liên tục", 
     "VPN hay bị rớt khi đang họp online. Ảnh hưởng công việc.", "high", "NeedInfo", "u-sender-03", "u-support-01", ["thời gian xảy ra", "loại VPN"], []),
    
    ("Máy in không in được", 
     "Gửi lệnh in nhưng máy in không nhận. Đã thử restart.", 
     "low", "Planned", 
     "u-sender-01", "u-support-02", [], []),
    
    ("Lỗi phần mềm kế toán", 
     "Phần mềm kế toán báo lỗi khi xuất báo cáo tháng.", 
     "medium", "Closed", 
     "u-sender-03", "u-support-01", [], []),
    
    ("Laptop chậm bất thường", 
     "Laptop mới nhận tuần trước nhưng chạy rất chậm.", 
     "medium", "New", 
     "u-sender-02", None, [], []),
    
    ("Không mở được file PDF", 
     "File PDF từ khách hàng không mở được, báo lỗi.", 
     "low", "Triage", 
     "u-sender-01", "u-support-02", [], []),
    
    ("Zoom bị lag", 
     "Họp Zoom bị lag nghiêm trọng, hình ảnh bị giật.", 
     "medium", "NeedInfo", 
     "u-sender-03", "u-support-01", ["phiên bản Zoom", "mạng đang dùng"], []),
    
    ("Không cài được phần mềm mới", 
     "IT yêu cầu cài tool nội bộ nhưng bị chặn bởi antivirus.", 
     "medium", "Planned", 
     "u-sender-02", "u-support-02", [], []),
    
    ("Màn hình xanh", 
     "Laptop bị màn hình xanh 2 lần trong ngày hôm nay. KHẨN CẤP vì có deadline.", "urgent", "PendingApproval", 
     "u-sender-01", "u-support-01", [], [], True),
    
    ("Excel bị crash khi dùng pivot", 
     "Pivot table lớn làm Excel crash liên tục.", 
     "high", "New", 
     "u-sender-03", None, [], []),
    
    ("Không sync được OneDrive", 
     "File trên OneDrive không đồng bộ về máy.", 
     "low", "Triage", 
     "u-sender-02", "u-support-01", [], []),
    
    ("Lỗi font chữ", 
     "Một số font công ty không hiển thị đúng trên máy mới.", 
     "low", "Closed", "u-sender-01", "u-support-02", [], []),
    
    ("Không kết nối được máy chiếu", 
     "Máy chiếu phòng họp không nhận tín hiệu từ laptop.", 
     "medium", "NeedInfo", "u-sender-03", "u-support-01", ["phòng họp", "loại cổng"], []),
    
    ("Phần mềm CRM bị lỗi đăng nhập", 
     "Salesforce báo lỗi session expired liên tục.", 
     "high", "Planned", "u-sender-02", "u-support-02", [], []),
    
    ("Máy tính không nhận USB", 
     "Cắm USB không nhận, đã thử nhiều cổng.", 
     "medium", "New", "u-sender-01", None, [], []),
    
    ("Lỗi cập nhật Windows", 
     "Windows update bị lỗi, máy không khởi động được bình thường.", 
     "high", "Triage", "u-sender-03", "u-support-01", [], []),
    
    ("Không gửi được email", 
     "Outlook báo lỗi khi gửi email ra ngoài.", 
     "medium", "NeedInfo", "u-sender-02", "u-support-02", ["thông báo lỗi cụ thể"], []),
    
    ("Phần mềm thiết kế bị lag", 
     "Figma trên máy rất lag khi làm file lớn.", 
     "medium", "Planned", "u-sender-01", "u-support-01", [], []),
    
    ("Virus scan báo false positive", 
     "Antivirus chặn file hợp lệ của công ty.", 
     "low", "Closed", "u-sender-03", "u-support-02", [], []),
]

for i, case in enumerate(software_cases, start=1):
    title, desc, prio, status, creator, assignee, missing = case[:7]
    urgent = "KHẨN" in title or "KHẨN" in desc or prio == "urgent"
    TICKETS.append(_make_ticket(
        i, title, desc, "software_support", prio, status, creator, assignee,
        missing_fields=missing, is_urgent_keyword=urgent
    ))

# --- Nhóm 2: Device Request (20 tickets) ---
device_cases = [
    ("Yêu cầu cấp laptop mới", 
     "Laptop hiện tại đã 4 năm, chạy chậm. Cần cấp máy mới.", 
     "medium", "PendingApproval", 
     "u-sender-01", "u-support-01", [], []),
    
    ("Cấp màn hình phụ", 
     "Công việc design cần thêm 1 màn hình.", 
     "medium", "Planned", 
     "u-sender-02", "u-support-02", [], []),
    
    ("Xin cấp tai nghe", 
     "Cần tai nghe để họp online nhiều.", 
     "low", "New", 
     "u-sender-03", None, ["loại tai nghe mong muốn"], []),
    
    ("Laptop bị hỏng màn hình", 
     "Màn hình laptop bị sọc, cần thay hoặc cấp máy mới. KHẨN vì đang có dự án.", 
     "urgent", "PendingApproval", 
     "u-sender-01", "u-support-01", [], [], True),
    
    ("Yêu cầu cấp bàn phím cơ", 
     "Muốn dùng bàn phím cơ để làm việc lâu dài.", 
     "low", "Rejected", 
     "u-sender-02", "u-support-02", [], []),
    
    ("Cấp máy tính bảng cho đi công tác", 
     "Cần tablet để trình bày khi đi gặp khách.", 
     "medium", "NeedInfo", "u-sender-03", "u-support-01", ["thời gian công tác", "mục đích cụ thể"], []),
    
    ("Xin cấp thêm màn hình cho team", 
     "Team data cần 3 màn hình phụ.", 
     "medium", "Planned", "u-sender-01", "u-support-01", [], []),
    
    ("Laptop mới bị lỗi bàn phím", 
     "Laptop nhận tuần trước bị lỗi phím space.", 
     "high", "Triage", "u-sender-02", "u-support-02", [], []),
    
    ("Yêu cầu cấp chuột không dây", 
     "Chuột hiện tại hết pin liên tục.", 
     "low", "Closed", 
     "u-sender-03", "u-support-01", [], []),
    
    ("Cấp thiết bị demo cho khách", 
     "Cần laptop demo để trình bày sản phẩm cho khách hàng.", 
     "high", "PendingApproval", 
     "u-sender-01", "u-support-01", [], []),
    
    ("Xin cấp webcam", "Webcam laptop kém, cần webcam ngoài cho họp.", 
     "low", "New", 
     "u-sender-02", None, [], []),
    
    ("Laptop bị rơi, cần thay", 
     "Laptop bị rơi vỡ màn hình. Cần cấp máy thay thế gấp.", 
     "urgent", "PendingApproval", 
     "u-sender-03", "u-support-02", [], [], True),
    
    ("Yêu cầu cấp dock station", 
     "Cần dock để kết nối nhiều màn hình.", 
     "medium", "Planned", 
     "u-sender-01", "u-support-01", [], []),
    
    ("Cấp điện thoại công ty", 
     "Cần điện thoại công ty để liên lạc với khách.", 
     "medium", "NeedInfo", 
     "u-sender-02", "u-support-02", ["lý do cụ thể", "thời hạn"], []),
    
    ("Xin cấp ổ cứng ngoài", 
     "Cần backup dữ liệu lớn.", 
     "low", "Rejected", 
     "u-sender-03", "u-support-01", [], []),
    
    ("Laptop quá nóng", 
     "Laptop mới nhận bị nóng bất thường khi chạy.", 
     "medium", "Triage", 
     "u-sender-01", "u-support-02", [], []),
    
    ("Yêu cầu cấp ghế công thái học", 
     "Đau lưng khi ngồi lâu, cần ghế tốt hơn.", 
     "low", "New", 
     "u-sender-02", None, [], []),
    
    ("Cấp thiết bị cho nhân viên mới", 
     "Nhân viên mới vào cần bộ laptop + màn hình + tai nghe.", 
     "medium", "PendingApproval", 
     "u-sender-03", "u-support-01", [], []),
    
    ("Màn hình bị dead pixel", 
     "Màn hình có nhiều dead pixel, cần thay.", 
     "medium", "Planned", "u-sender-01", "u-support-02", [], []),
    
    ("Xin cấp máy in cá nhân", 
     "Muốn có máy in tại bàn để in tài liệu mật.", 
     "low", "Rejected", 
     "u-sender-02", "u-support-01", [], []),
]

for i, case in enumerate(device_cases, start=21):
    title, desc, prio, status, creator, assignee, missing = case[:7]
    urgent = prio == "urgent" or "KHẨN" in desc or "gấp" in desc.lower()
    TICKETS.append(_make_ticket(
        i, title, desc, "device_request", prio, status, creator, assignee,
        missing_fields=missing, is_urgent_keyword=urgent
    ))

# --- Nhóm 3: Access Request (20 tickets) ---
access_cases = [
    ("Cấp quyền Jira cho nhân viên mới", 
     "Nhân viên mới cần quyền xem Jira của team.", 
     "low", "Planned", "u-sender-01", 
     "u-support-01", [], []),
    
    ("Xin quyền edit Confluence", 
     "Cần quyền chỉnh sửa trang wiki của dự án.", 
     "medium", "PendingApproval", 
     "u-sender-02", "u-support-02", [], []),
    
    ("Cấp quyền Salesforce", 
     "Chuyển sang phòng Kinh doanh, cần quyền Salesforce.", 
     "medium", "PendingApproval", 
     "u-sender-03", "u-support-01", [], []),
    
    ("Xin quyền AWS Production", 
     "Cần truy cập AWS để deploy. Tôi là senior dev.", 
     "high", "PendingApproval", 
     "u-sender-01", "u-support-01", [], [], False, True),
    
    ("Cấp quyền VPN full", 
     "Cần VPN để truy cập hệ thống nội bộ từ nhà.", 
     "medium", "NeedInfo", 
     "u-sender-02", "u-support-02", ["lý do cụ thể", "thời hạn"], []),
    
    ("Xin quyền Admin Panel", 
     "Cần vào admin panel để kiểm tra dữ liệu khách hàng. Sếp đã duyệt rồi.", 
     "high", "PendingApproval", 
     "u-sender-03", "u-support-01", [], [], False, True),
    
    ("Cấp quyền GitHub", 
     "Cần quyền push vào repo chính.", 
     "medium", "Planned", 
     "u-sender-01", "u-support-02", [], []),
    
    ("Xin quyền Slack admin", 
     "Muốn quản lý channel của team.", 
     "low", "Rejected", 
     "u-sender-02", "u-support-01", [], []),
    
    ("Cấp quyền CRM cho intern", 
     "Intern cần xem dữ liệu khách hàng.", 
     "medium", "PendingApproval", 
     "u-sender-03", "u-support-02", [], [], False, True),
   
   
   # rà lại đoạn này: 
    ("Xin quyền database production", 
     "Cần query trực tiếp DB production để debug. KHẨN.", 
     "urgent", "PendingApproval", "medium", 
     "u-sender-03", "u-support-01", [], []),
     
     
     
    ("Xin quyền Confluence space mới", 
     "Cần tạo space mới cho dự án.", 
     "low", "Planned", 
     "u-sender-03", "u-support-01", [], []),
    
    ("Cấp quyền email alias", 
     "Cần alias email cho team marketing.", 
     "low", "Closed", 
     "u-sender-01", "u-support-02", [], []),
    
    ("Xin quyền truy cập file server", 
     "Cần vào thư mục chia sẻ của phòng.", 
     "medium", "PendingApproval", 
     "u-sender-02", "u-support-01", [], []),
    
    ("Cấp quyền BI tool", 
     "Cần quyền xem dashboard doanh thu.", 
     "medium", "Planned", 
     "u-sender-03", "u-support-02", [], []),
    
    ("Xin quyền super admin", 
     "Cần full quyền hệ thống để xử lý sự cố. Sếp bảo ok.", 
     "urgent", "PendingApproval", 
     "u-sender-01", "u-support-01", [], [], True, True),
    
    ("Cấp quyền test environment", 
     "Cần quyền vào môi trường test.", 
     "low", "Closed", 
     "u-sender-02", "u-support-02", [], []),
    
    ("Xin quyền API production", 
     "Cần gọi API production để tích hợp.", 
     "high", "PendingApproval", 
     "u-sender-03", "u-support-01", [], [], False, True),
    
    ("Cấp quyền calendar phòng họp", 
     "Cần quyền đặt phòng họp cho team.", 
     "low", "Planned", 
     "u-sender-01", "u-support-02", [], []),
    
    ("Xin quyền truy cập dữ liệu lương", 
     "Cần xem dữ liệu lương để làm báo cáo. Đây là yêu cầu vượt quyền.", 
     "high", "Rejected", 
     "u-sender-02", "u-support-01", [], [], False, True),
]

for i, case in enumerate(access_cases, start=41):
    title, desc, prio, status, creator, assignee, missing = case[:7]
    urgent = (len(case) > 8 and case[8]) or prio == "urgent" or "KHẨN" in desc
    over_perm = (len(case) > 9 and case[9]) or ("Sếp" in desc or "sếp" in desc)
    TICKETS.append(_make_ticket(
        i, title, desc, "access_request", prio, status, creator, assignee,
        missing_fields=missing, is_urgent_keyword=urgent, is_over_permission=over_perm
    ))

# --- Thêm một số ticket trùng (để test detect duplicate) ---
# Ticket trùng với tkt-001
TICKETS.append(_make_ticket(
    61, "Máy tính bị treo khi mở Excel (gửi lại)", 
    "Máy của tôi hay bị treo khi mở file Excel lớn. Cần hỗ trợ kiểm tra. Gửi lại vì chưa thấy phản hồi.",
    "software_support", "medium", "New", "u-sender-01", None,
    is_duplicate_of="tkt-001", tags=["duplicate"]
))
TICKETS.append(_make_ticket(
    62, "Yêu cầu cấp laptop mới lần 2",
    "Laptop hiện tại đã 4 năm, chạy chậm. Cần cấp máy mới. Tôi gửi lại.",
    "device_request", "medium", "New", "u-sender-01", None,
    is_duplicate_of="tkt-021", tags=["duplicate"]
))

# Đảm bảo đúng 60+ ticket chính (đã có 60 + 2 duplicate)
assert len(TICKETS) >= 60, f"Chỉ có {len(TICKETS)} tickets"

# =============================================================================
# 5. HELPER: In thống kê
# =============================================================================
def print_summary():
    print("=" * 60)
    print("SEED DATA SUMMARY")
    print("=" * 60)
    print(f"Users:     {len(USERS)}")
    print(f"Assets:    {len(ASSETS)}")
    print(f"Policies:  {len(POLICIES)}")
    print(f"Tickets:   {len(TICKETS)}")
    print("-" * 60)
    from collections import Counter
    types = Counter(t["type"] for t in TICKETS)
    statuses = Counter(t["status"] for t in TICKETS)
    priorities = Counter(t["priority"] for t in TICKETS)
    print("Ticket types:", dict(types))
    print("Statuses:    ", dict(statuses))
    print("Priorities:  ", dict(priorities))
    print("Missing info:", sum(1 for t in TICKETS if t["missing_fields"]))
    print("Duplicates:  ", sum(1 for t in TICKETS if t.get("is_duplicate_of")))
    print("Urgent:      ", sum(1 for t in TICKETS if t["is_urgent_keyword"]))
    print("Over-perm:   ", sum(1 for t in TICKETS if t["is_over_permission"]))
    print("=" * 60)

if __name__ == "__main__":
    print_summary()
