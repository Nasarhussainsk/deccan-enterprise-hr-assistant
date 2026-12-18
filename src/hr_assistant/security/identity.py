from dataclasses import dataclass
from dataclasses import field

@dataclass(frozen=True)
class Identity:
    user_id: str
    username: str
    employee_id: str
    role: str
    access_tier: str
    # Loaded from employees.manager_id during trusted identity resolution.
    # This lets LangGraph reject unauthorized Manager targets before opening
    # another database connection or constructing tools.
    direct_report_ids: frozenset[str] = field(default_factory=frozenset, repr=False, compare=False)
    direct_reports: tuple[tuple[str, str], ...] = field(default_factory=tuple, repr=False, compare=False)

class AuthorizationError(PermissionError):
    """Raised when a trusted identity lacks the requested scope."""
