
# Cập nhật một số ticket sang PendingApproval và tạo bản ghi trong bảng approvals

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import SessionLocal
from app.models.ticket import Ticket
from app.models.approval import Approval
from datetime import datetime
import hashlib
import json

def seed_pending_approvals():
    db = SessionLocal()
    try:
        # Lấy một số ticket đang ở trạng thái Planned hoặc New
        tickets = db.query(Ticket).filter(
            Ticket.status.in_(["Planned", "New", "Triage"])
        ).limit(8).all()

        print(f"Tìm thấy {len(tickets)} ticket để chuyển sang PendingApproval")

        for ticket in tickets:
            
            ticket.status = "PendingApproval"
            
            # Tạo payload mẫu
            payload = {
                "ticket_id": ticket.id,
                "title": ticket.title,
                "type": ticket.type,
                "priority": ticket.priority,
                "descriptions": ticket.description,
            }
            payload_hash = hashlib.sha256(
                json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()

            # Tạo bản ghi approval
            approval = Approval(
                id=f"appr-{ticket.id}",
                ticket_id=ticket.id,
                #approver_id=None,  # chưa có người duyệt
                approver_id='u-approver-01',  # giả lập approver
                payload_hash=payload_hash,
                decision="pending",
                decided_at=None,
                notes=None,
            )
            db.add(approval)
            print(f"  + {ticket.id} → PendingApproval")

        db.commit()
        print("Hoàn tất. Một số ticket đã ở trạng thái PendingApproval.")

    except Exception as e:
        db.rollback()
        print(f"Lỗi: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    seed_pending_approvals()
