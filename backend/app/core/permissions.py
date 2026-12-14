"""Role -> permission matrix. Deterministic; never decided by an LLM."""
from enum import StrEnum


class Role(StrEnum):
    SUPER_ADMIN = "super_admin"
    COMPANY_ADMIN = "company_admin"
    VENDOR_MANAGER = "vendor_manager"
    OPERATIONS_MANAGER = "operations_manager"
    FINANCE_MANAGER = "finance_manager"
    QC_INSPECTOR = "qc_inspector"
    COMPLIANCE_OFFICER = "compliance_officer"
    VENDOR = "vendor"
    AUDITOR = "auditor"


ALL_PERMISSIONS = {
    "org:manage", "org:read",
    "user:manage", "user:read",
    "audit:read",
    "vendor:read", "vendor:manage", "vendor:suspend",
    "compliance:read", "compliance:manage",
    "workorder:read", "workorder:manage",
    "quote:manage", "assignment:manage",
    "inspection:read", "inspection:review",
    "invoice:read", "invoice:manage", "payment:approve",
    "dispute:manage",
    "automation:manage", "approval:decide",
    "report:read", "integration:manage",
    "communication:read", "communication:send",
    "monitoring:read", "monitoring:manage",
    "portal:use",
}

_READ = {p for p in ALL_PERMISSIONS if p.endswith(":read")}
_COMMS = {"communication:send", "monitoring:manage"}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    Role.SUPER_ADMIN: set(ALL_PERMISSIONS),
    Role.COMPANY_ADMIN: ALL_PERMISSIONS - {"org:manage"},
    Role.VENDOR_MANAGER: (_READ | {"vendor:manage", "vendor:suspend", "quote:manage", "assignment:manage", "workorder:manage"} | _COMMS) - {"audit:read"},
    Role.OPERATIONS_MANAGER: (_READ | {"workorder:manage", "assignment:manage", "quote:manage", "dispute:manage", "approval:decide"} | _COMMS) - {"audit:read"},
    Role.FINANCE_MANAGER: (_READ | {"invoice:manage", "payment:approve", "approval:decide"}) - {"audit:read"},
    Role.QC_INSPECTOR: {"org:read", "workorder:read", "inspection:read", "inspection:review", "vendor:read", "monitoring:read"},
    Role.COMPLIANCE_OFFICER: _READ | {"compliance:manage", "vendor:suspend", "monitoring:manage"},
    Role.VENDOR: {"portal:use"},  # portal endpoints scope everything to the vendor linked to this user
    Role.AUDITOR: _READ,
}
