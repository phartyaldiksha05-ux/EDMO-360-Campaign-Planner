"""Register all ORM models so SQLAlchemy metadata discovers every table."""

from app.models.access_request import AccessRequest, AccessRequestStatus
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.audit_log import AuditLog
from app.models.campaign import CampaignRecommendation
from app.models.event_brief import EventBrief, PlanStatus
from app.models.launch import LaunchItem, LaunchRecord
from app.models.user import User, UserRole, UserSession

__all__ = [
    "AccessRequest",
    "AccessRequestStatus",
    "Asset",
    "AssetStatus",
    "AssetType",
    "AuditLog",
    "CampaignRecommendation",
    "EventBrief",
    "LaunchItem",
    "LaunchRecord",
    "PlanStatus",
    "User",
    "UserRole",
    "UserSession",
]
