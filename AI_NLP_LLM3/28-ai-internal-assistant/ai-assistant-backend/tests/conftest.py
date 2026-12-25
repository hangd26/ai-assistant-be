from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
import os
from typing import Any, Dict

os.environ["DATABASE_URL"] = "sqlite:///./test_ai_assistant.db"

import pytest
from fastapi.testclient import TestClient

from app.core.deps import get_db
from app.main import app


@dataclass
class SampleUser:
    """Small in-memory user object for FastAPI and RBAC fixtures."""

    id: str
    role: str
    username: str = "sample-user"


@pytest.fixture
def db_override() -> Generator[Dict[str, Any], None, None]:
    """Yield a simple database-like object and clear it after each test."""

    store: Dict[str, Any] = {}
    yield store
    store.clear()


@pytest.fixture
def client(db_override: Dict[str, Any]) -> Generator[TestClient, None, None]:
    """Create a FastAPI TestClient with get_db overridden."""

    def override_get_db() -> Generator[Dict[str, Any], None, None]:
        yield db_override

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def users() -> Dict[str, SampleUser]:
    """Create representative Sender, Support, Approver, and Admin users."""

    return {
        "sender": SampleUser(id="sender-1", role="Sender", username="sender"),
        "support": SampleUser(id="support-1", role="Support", username="support"),
        "approver": SampleUser(id="approver-1", role="Approver", username="approver"),
        "admin": SampleUser(id="admin-1", role="Admin", username="admin"),
    }


@pytest.fixture
def sample_ticket() -> Dict[str, Any]:
    """Create a representative ticket in PendingApproval state."""

    return {
        "id": "ticket-1",
        "title": "VPN access",
        "description": "Grant VPN access",
        "type": "access_request",
        "priority": "high",
        "status": "PendingApproval",
        "created_by": "sender-1",
        "assigned_to": "support-1",
    }
