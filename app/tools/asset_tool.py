from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.asset import Asset
from app.tools.base import (
    ToolBase,
    ToolValidationError,
    normalize_user_context,
)


class AssetTool(ToolBase):
    """Xem lại các tài sản và quyền hạn liên quan."""

    name = "lookup_asset_permission"
    allowed_roles = {"support", "approver", "admin"}

    _FALLBACK_ASSETS: List[Dict[str, Any]] = [
        {
            "id": "asset-1001",
            "name": "MacBook Pro 14",
            "type": "laptop",
            "category": "device",
            "status": "assigned",
            "assigned_to": "user-123",
            "permissions": ["developer_tools", "vpn"],
        },
        {
            "id": "asset-2002",
            "name": "Dell Monitor",
            "type": "monitor",
            "category": "device",
            "status": "available",
            "assigned_to": None,
            "permissions": ["display"],
        },
        {
            "id": "asset-3003",
            "name": "Slack Workspace",
            "type": "software",
            "category": "application",
            "status": "active",
            "assigned_to": "team-ops",
            "permissions": ["member_access"],
        },
    ]

    def _derive_permissions(self, asset: Asset) -> List[str]:
        """Sinh permissions đơn giản từ type/status (vì DB không có cột permissions)."""
        perms: List[str] = []
        asset_type = (asset.type or "").lower()
        status = (asset.status or "").lower()

        if asset_type in {"application", "software"}:
            perms.append("access")
            if status == "restricted":
                perms.append("restricted")
            elif status == "active":
                perms.append("standard")
        elif asset_type == "device":
            perms.append("hardware")
            if status == "assigned":
                perms.append("in_use")
            elif status == "available":
                perms.append("available")

        if asset.category:
            perms.append(asset.category.lower())

        return perms or ["basic"]

    def _query_assets(
        self,
        db: Session,
        *,
        asset_id: Optional[str] = None,
        asset_name: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = db.query(Asset)

        if asset_id:
            query = query.filter(Asset.id == asset_id)

        if asset_name:
            query = query.filter(Asset.name.ilike(f"%{asset_name}%"))

        if user_id:
            query = query.filter(Asset.assigned_to == user_id)

        results = query.order_by(Asset.type, Asset.name).all()

        return [
            {
                "id": a.id,
                "name": a.name,
                "type": a.type,
                "category": a.category,
                "status": a.status,
                "assigned_to": a.assigned_to,
                "permissions": self._derive_permissions(a),
            }
            for a in results
        ]

    def lookup_asset_permission(
        self,
        *,
        state: Dict[str, Any],
        asset_id: Optional[str] = None,
        asset_name: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.state = state
        self.user_role, self.user_id = normalize_user_context(
            state,
            user_role=self.user_role or state.get("current_user_role"),
            user_id=self.user_id or state.get("current_user_id"),
        )

        if not asset_id and not asset_name and not user_id:
            raise ToolValidationError(
                "It nhất có một asset_id, asset_name, hay user_id is được yêu cầu."
            )

        self.ensure_allowed_role(self.allowed_roles)

        source = "database"
        assets: List[Dict[str, Any]] = []

        db: Optional[Session] = None
        try:
            db = SessionLocal()
            assets = self._query_assets(
                db,
                asset_id=asset_id,
                asset_name=asset_name,
                user_id=user_id,
            )
        except Exception:
            source = "fallback_mock"
            assets = self._fallback_filter(
                asset_id=asset_id, asset_name=asset_name, user_id=user_id
            )
        finally:
            if db is not None:
                db.close()

        # Fallback nếu DB trả về rỗng
        if not assets and source == "database":
            source = "fallback_mock"
            assets = self._fallback_filter(
                asset_id=asset_id, asset_name=asset_name, user_id=user_id
            )

        result = {
            "source": source,
            "assets": assets,
            "count": len(assets),
            "requested_user_id": user_id or self.user_id,
            "filters": {
                "asset_id": asset_id,
                "asset_name": asset_name,
                "user_id": user_id,
            },
        }

        self.log_call(
            input_data={
                "asset_id": asset_id,
                "asset_name": asset_name,
                "user_id": user_id,
            },
            output=result,
        )
        return result

    def _fallback_filter(
        self,
        *,
        asset_id: Optional[str] = None,
        asset_name: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        filtered = self._FALLBACK_ASSETS[:]
        if asset_id:
            filtered = [a for a in filtered if a["id"] == asset_id]
        if asset_name:
            name_lower = asset_name.lower()
            filtered = [a for a in filtered if name_lower in a["name"].lower()]
        if user_id:
            filtered = [a for a in filtered if a.get("assigned_to") == user_id]
        return filtered


def lookup_asset_permission(
    state: Dict[str, Any],
    *,
    asset_id: Optional[str] = None,
    asset_name: Optional[str] = None,
    user_role: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Xem lại các tài sản và quyền hạn liên quan."""

    final_role, final_user_id = normalize_user_context(
        state, user_role=user_role, user_id=user_id
    )
    tool = AssetTool(state=state, user_role=final_role, user_id=final_user_id)
    return tool.lookup_asset_permission(
        state=state,
        asset_id=asset_id,
        asset_name=asset_name,
        user_id=user_id or final_user_id,
    )