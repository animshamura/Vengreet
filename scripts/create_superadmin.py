"""Usage: python scripts/create_superadmin.py EMAIL "Full Name"  (password read from SUPERADMIN_PASSWORD env)"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.core.db import SessionLocal  # noqa: E402
from app.core.permissions import Role  # noqa: E402
from app.core.security import MIN_PASSWORD_LENGTH, hash_password  # noqa: E402
from app.models import User  # noqa: E402
from app.services import audit  # noqa: E402

email, name = sys.argv[1].lower(), sys.argv[2]
pw = os.environ.get("SUPERADMIN_PASSWORD", "")
if len(pw) < MIN_PASSWORD_LENGTH:
    sys.exit(f"Set SUPERADMIN_PASSWORD (>= {MIN_PASSWORD_LENGTH} chars)")
with SessionLocal() as db:
    u = User(org_id=None, email=email, full_name=name, password_hash=hash_password(pw), role=Role.SUPER_ADMIN)
    db.add(u)
    db.flush()
    audit.record(db, org_id=None, actor_type="system", action="user.created", entity_type="user",
                 entity_id=u.id, details={"role": "super_admin", "via": "cli"})
    db.commit()
    print("Created super admin", u.id)
