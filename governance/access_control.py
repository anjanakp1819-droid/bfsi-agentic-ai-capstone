"""Access Control — role-based permission matrix for the BFSI workflow."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class Permission(str, Enum):
    INITIATE_WORKFLOW   = "initiate_workflow"
    VIEW_DECISION       = "view_decision"
    VIEW_PII            = "view_pii"
    VIEW_RISK_SCORES    = "view_risk_scores"
    OVERRIDE_DECISION   = "override_decision"
    VIEW_AUDIT_LOGS     = "view_audit_logs"
    MANAGE_POLICIES     = "manage_policies"
    RUN_LOAD_TESTS      = "run_load_tests"


# Role → set of permitted actions
_ROLE_PERMISSIONS: dict[str, set[Permission]] = {
    "analyst": {
        Permission.INITIATE_WORKFLOW,
        Permission.VIEW_DECISION,
        Permission.VIEW_RISK_SCORES,
    },
    "underwriter": {
        Permission.INITIATE_WORKFLOW,
        Permission.VIEW_DECISION,
        Permission.VIEW_PII,
        Permission.VIEW_RISK_SCORES,
        Permission.OVERRIDE_DECISION,
        Permission.VIEW_AUDIT_LOGS,
    },
    "auditor": {
        Permission.VIEW_DECISION,
        Permission.VIEW_AUDIT_LOGS,
        Permission.VIEW_RISK_SCORES,
    },
    "admin": set(Permission),   # all permissions
    "system": {
        Permission.INITIATE_WORKFLOW,
        Permission.VIEW_DECISION,
        Permission.VIEW_RISK_SCORES,
        Permission.VIEW_AUDIT_LOGS,
    },
}


@dataclass
class AccessDecision:
    granted: bool
    role: str
    permission: Permission
    reason: str


class AccessController:
    """Evaluates whether a role may perform a given action."""

    def check(self, role: str, permission: Permission) -> AccessDecision:
        role_lower = role.lower()
        allowed = _ROLE_PERMISSIONS.get(role_lower, set())
        granted = permission in allowed
        reason  = (
            f"Role '{role_lower}' is permitted to '{permission}'."
            if granted
            else f"Role '{role_lower}' lacks '{permission}' — access denied."
        )
        return AccessDecision(granted=granted, role=role_lower,
                              permission=permission, reason=reason)

    def require(self, role: str, permission: Permission) -> None:
        """Raise PermissionError if access is denied."""
        decision = self.check(role, permission)
        if not decision.granted:
            raise PermissionError(decision.reason)

    def permissions_for(self, role: str) -> set[Permission]:
        return _ROLE_PERMISSIONS.get(role.lower(), set())

    def filter_state(self, state: dict[str, Any], role: str) -> dict[str, Any]:
        """Remove fields the role is not permitted to see."""
        can_see_pii    = Permission.VIEW_PII in self.permissions_for(role)
        can_see_scores = Permission.VIEW_RISK_SCORES in self.permissions_for(role)

        _PII_KEYS    = {"name", "pan", "aadhaar", "phone", "email", "address", "dob"}
        _SCORE_KEYS  = {"risk_score", "fraud_score", "combined_risk",
                        "approval_score", "compliance_score", "affordability_score"}

        return {
            k: v for k, v in state.items()
            if not (k in _PII_KEYS and not can_see_pii)
            and not (k in _SCORE_KEYS and not can_see_scores)
        }
