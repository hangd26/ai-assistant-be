"""
seed_loader.py
Nạp toàn bộ dữ liệu seed vào database.

Cách chạy (từ thư mục backend/):
    python scripts/seed_loader.py
"""

import sys
from pathlib import Path


backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine, Base
from app.models.user import User
from app.models.ticket import Ticket
from app.models.asset import Asset
from app.models.policy import Policy
from app.models.approval import Approval
from app.models.log import ToolCallLog
from app.models.workflow_knowledge import WorkflowKnowledge

# Import dữ liệu seed
try:
    from scripts.seed_data import USERS, ASSETS, POLICIES, TICKETS, print_summary
    from scripts.workflow_knowledge_seed import WORKFLOW_KNOWLEDGE
except ImportError:
    from seed_data import USERS, ASSETS, POLICIES, TICKETS, print_summary
    from workflow_knowledge_seed import WORKFLOW_KNOWLEDGE


def create_tables():
    """Tạo tất cả bảng từ models đã import."""
    print("Đang tạo bảng...")
    Base.metadata.create_all(bind=engine)
    print("Tạo bảng xong.")


def seed_users(db: Session):
    print(f"\n→ Seed {len(USERS)} users...")
    for u in USERS:
        existing = db.query(User).filter(User.username == u["username"]).first()
        if existing:
            print(f"  - Bỏ qua (đã có): {u['username']}")
            continue

        user = User(
            id=u["id"],
            username=u["username"],
            email=u["email"],
            full_name=u.get("full_name"),
            role=u["role"],
            department=u.get("department"),
            hashed_password=u["hashed_password"],
        )
        db.add(user)
        print(f"  + {u['username']} ({u['role']})")
    db.commit()


def seed_assets(db: Session):
    print(f"\n→ Seed {len(ASSETS)} assets...")
    for a in ASSETS:
        existing = db.query(Asset).filter(Asset.id == a["id"]).first()
        if existing:
            continue
        asset = Asset(
            id=a["id"],
            name=a["name"],
            type=a["type"],
            category=a.get("category"),
            status=a.get("status", "available"),
            assigned_to=a.get("assigned_to"),
        )
        db.add(asset)
    db.commit()
    print("  + Assets done")


def seed_policies(db: Session):
    print(f"\n→ Seed {len(POLICIES)} policies...")
    for p in POLICIES:
        existing = db.query(Policy).filter(Policy.id == p["id"]).first()
        if existing:
            continue
        policy = Policy(
            id=p["id"],
            title=p["title"],
            category=p.get("category"),
            content=p["content"],
        )
        db.add(policy)
    db.commit()
    print("  + Policies done")


from datetime import datetime
from zoneinfo import ZoneInfo

HANOI_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

def seed_tickets(db: Session):
    print(f"\n→ Seed {len(TICKETS)} tickets...")
    for t in TICKETS:
        existing = db.query(Ticket).filter(Ticket.id == t["id"]).first()
        if existing:
            continue
        created = datetime.fromisoformat(t["created_at"])
        updated = datetime.fromisoformat(t["updated_at"])

        if created.tzinfo is None:
            created = created.replace(tzinfo=HANOI_TZ)
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=HANOI_TZ)

        ticket = Ticket(
            id=t["id"],
            title=t["title"],
            description=t["description"],
            type=t["type"],
            priority=t["priority"],
            status=t["status"],
            created_by=t["created_by"],
            assigned_to=t.get("assigned_to"),
            created_at=created,
            updated_at=updated,
        )
        db.add(ticket)
    db.commit()
    print("  + Tickets done")


def seed_workflow_knowledge(db: Session):
    print(f"\n→ Seed {len(WORKFLOW_KNOWLEDGE)} workflow knowledge entries...")
    for item in WORKFLOW_KNOWLEDGE:
        existing = db.query(WorkflowKnowledge).filter(WorkflowKnowledge.id == item["id"]).first()
        if existing:
            continue
        row = WorkflowKnowledge(
            id=item["id"],
            ticket_type=item["ticket_type"],
            step_order=item["step_order"],
            step_name=item["step_name"],
            description=item["description"],
            related_policies=item.get("related_policies"),
            conditions=item.get("conditions"),
            owner_role=item.get("owner_role"),
        )
        db.add(row)
    db.commit()
    print("  + Workflow knowledge done")


def seed_all():
    print("=" * 60)
    print("BẮT ĐẦU SEED DỮ LIỆU")
    print("=" * 60)

    # Tạo bảng trước
    create_tables()

    db = SessionLocal()
    try:
        seed_users(db)
        seed_assets(db)
        seed_policies(db)
        seed_tickets(db)
        seed_workflow_knowledge(db)

        print("\n" + "=" * 60)
        print("SEED HOÀN TẤT")
        print("=" * 60)
        print_summary()

    except Exception as e:
        db.rollback()
        print(f"\nLỖI: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()

