"""Seed data cho workflow_knowledge.

Thêm vào scripts/seed_data.py hoặc seed_loader.py.
"""
from __future__ import annotations

WORKFLOW_KNOWLEDGE = [
    # software_support
    {
        "id": "wk-sw-01",
        "ticket_type": "software_support",
        "step_order": 1,
        "step_name": "Tiếp nhận và phân loại",
        "description": "Support tiếp nhận ticket, xác nhận hệ thống bị ảnh hưởng và mức độ ưu tiên.",
        "related_policies": "pol-07,pol-08",
        "conditions": "Ticket type = software_support",
        "owner_role": "support",
    },
    {
        "id": "wk-sw-02",
        "ticket_type": "software_support",
        "step_order": 2,
        "step_name": "Tái hiện và chẩn đoán",
        "description": "Yêu cầu user cung cấp các bước tái hiện. Support thử tái hiện trên môi trường test.",
        "related_policies": "pol-07,pol-12",
        "conditions": None,
        "owner_role": "support",
    },
    {
        "id": "wk-sw-03",
        "ticket_type": "software_support",
        "step_order": 3,
        "step_name": "Xử lý / Escalation",
        "description": "Nếu trong SLA thì xử lý trực tiếp. Nếu vượt SLA hoặc cần quyền cao hơn thì escalate lên approver.",
        "related_policies": "pol-08,pol-10",
        "conditions": "priority in (high, urgent) hoặc vượt SLA",
        "owner_role": "support",
    },
    # device_request
    {
        "id": "wk-dv-01",
        "ticket_type": "device_request",
        "step_order": 1,
        "step_name": "Kiểm tra tồn kho",
        "description": "Support kiểm tra tài sản available trong kho trước khi đề xuất cấp.",
        "related_policies": "pol-01,pol-02,pol-11",
        "conditions": None,
        "owner_role": "support",
    },
    {
        "id": "wk-dv-02",
        "ticket_type": "device_request",
        "step_order": 2,
        "step_name": "Xin phê duyệt chi phí",
        "description": "Gửi yêu cầu phê duyệt đến approver / trung tâm chi phí. Không được tự duyệt.",
        "related_policies": "pol-01,pol-10",
        "conditions": "Bắt buộc với mọi device request",
        "owner_role": "approver",
    },
    {
        "id": "wk-dv-03",
        "ticket_type": "device_request",
        "step_order": 3,
        "step_name": "Giao thiết bị",
        "description": "Sau khi được duyệt, support giao thiết bị và cập nhật trạng thái tài sản.",
        "related_policies": "pol-01,pol-11",
        "conditions": "approval_status = approved",
        "owner_role": "support",
    },
    # access_request
    {
        "id": "wk-ac-01",
        "ticket_type": "access_request",
        "step_order": 1,
        "step_name": "Xác định hệ thống và vai trò",
        "description": "Support xác nhận hệ thống (Jira, Salesforce, AWS, VPN...) và vai trò user cần.",
        "related_policies": "pol-03,pol-04,pol-05,pol-06",
        "conditions": None,
        "owner_role": "support",
    },
    {
        "id": "wk-ac-02",
        "ticket_type": "access_request",
        "step_order": 2,
        "step_name": "Phê duyệt quản lý",
        "description": "Approver (quản lý trực tiếp hoặc admin) phê duyệt trước khi cấp quyền.",
        "related_policies": "pol-03,pol-04,pol-05,pol-10",
        "conditions": "Bắt buộc",
        "owner_role": "approver",
    },
    {
        "id": "wk-ac-03",
        "ticket_type": "access_request",
        "step_order": 3,
        "step_name": "Cấp quyền",
        "description": "Sau khi duyệt, support hoặc admin thực hiện cấp quyền trên hệ thống đích.",
        "related_policies": "pol-03,pol-04,pol-05,pol-06",
        "conditions": "approval_status = approved",
        "owner_role": "support",
    },
]
