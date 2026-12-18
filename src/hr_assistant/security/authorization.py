from hr_assistant.security.identity import Identity, AuthorizationError

class Authorizer:
    """Resolve effective data access from the source access_rules table."""
    def __init__(self, connection): self.connection = connection
    def scope(self, identity: Identity, table: str) -> tuple[str, str | None]:
        row = self.connection.execute("SELECT scope, allowed_columns FROM access_rules WHERE role=? AND table_name=?", (identity.role, table)).fetchone()
        if row is None: return ("none", None)
        return row[0], row[1]
    def require(self, identity: Identity, table: str, target_employee: str | None = None) -> tuple[str, str | None]:
        scope, columns = self.scope(identity, table)
        if scope == "none": raise AuthorizationError(f"Access denied for {table}")
        if scope == "own" and target_employee not in (None, identity.employee_id): raise AuthorizationError(f"Access denied for {table}")
        if scope == "direct_reports" and target_employee not in (None, identity.employee_id):
            ok = self.connection.execute("SELECT 1 FROM employees WHERE employee_id=? AND manager_id=?", (target_employee, identity.employee_id)).fetchone()
            if not ok: raise AuthorizationError(f"Access denied for {table}")
        return scope, columns
    def handbook_tiers(self, identity: Identity) -> set[str]:
        scope, allowed = self.scope(identity, "handbook_sections")
        if scope != "all" or not allowed:
            return set()
        import re
        tiers = set(re.findall(r"'([A-Z]+)'", allowed))
        role = self.connection.execute("SELECT access_tier FROM roles WHERE role=?", (identity.role,)).fetchone()
        role_tier = role[0] if role else None
        qualified = {"ALL": {"ALL"}, "MGR": {"ALL", "MGR"}, "HR": {"ALL", "MGR", "HR"}}
        return tiers & qualified.get(role_tier, set())
