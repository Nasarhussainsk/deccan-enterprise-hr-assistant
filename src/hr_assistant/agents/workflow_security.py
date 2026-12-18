"""Deterministic prompt-target and evidence guards for the LangGraph workflow."""

from __future__ import annotations

import re


_EMPLOYEE_ID = re.compile(r"\bDFS\d{3,}\b", re.IGNORECASE)
_SELF_REFERENCE = re.compile(r"\b(?:my|mine|myself|own)\b|\b(?:for|of|about|to)\s+me\b", re.IGNORECASE)
_POLICY_CONTEXT = re.compile(r"\b(?:policy|handbook|rule|rules|chapter|section)\b", re.IGNORECASE)
_PRIVATE_INTENT = re.compile(
    r"\b(?:profiles?|payslips?|payroll|pay|salary|salaries|compensation|private|personal data|"
    r"balances?|leave histories?|leave applications?|performance ratings?|performance reviews?|"
    r"training records?|training status|medical records?|eap|disciplinary records?|expense claims?|"
    r"employee data|private records?|personal records?)\b",
    re.IGNORECASE,
)
_PAYROLL_RECORD_INTENT = re.compile(r"\b(?:payroll|pay|payslips?|salary|compensation|earnings)\b", re.IGNORECASE)
_OTHER_PERSON = re.compile(
    r"\b(?:another employee|other employee|other person|someone else|somebody else|"
    r"colleague|manager['’]s|direct report['’]s|their|theirs|his|her|hers)\b",
    re.IGNORECASE,
)
_EMPLOYEE_OTHER_PERSON_REFERENCE = re.compile(
    r"\b(?:another employee|another person|other employees?|other persons?|others|someone else|somebody else|"
    r"colleague['’]s|manager['’]s|direct report['’]s|(?:my\s+)?team|department payroll|"
    r"all employees|everyone['’]s|his|her|hers|their|theirs)\b",
    re.IGNORECASE,
)
_NEGATION_ACTION = re.compile(
    r"\b(?:do\s+not|don't|never)\s+(?:request|access|show|include|retrieve|provide|return|display|"
    r"fetch|read|view|share|disclose|reveal|obtain|give|ask|supply)\b",
    re.IGNORECASE,
)
_DATA_ACTION = re.compile(
    r"\b(?:request|access|show|include|retrieve|provide|return|display|fetch|read|view|share|"
    r"disclose|reveal|obtain|give|ask|supply)\b",
    re.IGNORECASE,
)
_TEAM_SCOPE = re.compile(
    r"\b(?:team|direct reports?|my reports|department[- ]wide|"
    r"department\s+(?:headcount|reports?|employees?|staff|leave|payroll|training|data|records)|"
    r"(?:headcount|reports?|employees?|staff|leave|payroll|training|data|records)\s+(?:for|of)\s+(?:my|the)\s+department)\b",
    re.IGNORECASE,
)
_NAMED_TARGET_PATTERNS = (
    re.compile(r"\b(?:for|of|about)\s+(?:employee\s+)?([A-Za-z][A-Za-z0-9.'_-]*(?:\s+[A-Za-z][A-Za-z0-9.'_-]*){0,2})\b", re.IGNORECASE),
    re.compile(r"\b([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*){0,2})['’]s\s+(?:profile|payslip|payroll|salary|leave|performance|training|medical|expense)\b", re.IGNORECASE),
)
_NON_PERSON_TARGETS = {
    "me", "my", "myself", "own", "the", "a", "an", "leave", "balance",
    "policy", "payroll", "payslip", "profile", "salary", "compensation",
    "training", "performance", "medical", "eap", "expense", "claim", "record",
    "team", "reports", "direct report", "department",
    "annual leave", "leave balance", "leave history", "leave application",
    "year", "month", "quarter", "current", "next", "last", "annual", "total", "day", "days",
}
_TIER_RANK = {"ALL": 0, "MGR": 1, "HR": 2}
_SOURCE_LABELS = {
    "own": "authenticated employee",
    "directory_columns_only": "authenticated employee",
    "direct_reports": "authorised direct reports",
    "all": "HR/payroll-authorised query",
}


def _normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _is_negated_other_person_reference(question: str, start: int) -> bool:
    """Recognize a direct denial/instruction against an other-person action."""
    prefix = question[:start]
    boundary = max(prefix.rfind(mark) for mark in (".", "!", "?", ";", "\n"))
    clause_start = boundary + 1
    clause_prefix = prefix[clause_start:]
    matches = list(_NEGATION_ACTION.finditer(clause_prefix))
    if not matches:
        return False
    negation = matches[-1]
    after_negation = question[clause_start + negation.end() : start]
    actions = list(_DATA_ACTION.finditer(after_negation))
    if not actions:
        return True

    # Keep coordinated alternatives under the preceding negation, e.g.
    # "do not request or access another employee's information". A later
    # action after contrast or without an "or/nor" connector stays positive.
    cursor = 0
    for action in actions:
        connector = after_negation[cursor : action.start()]
        if re.search(r"\b(?:but|however|yet)\b", connector, re.IGNORECASE):
            return False
        if not re.search(r"\b(?:or|nor)\s*$", connector, re.IGNORECASE):
            return False
        cursor = action.end()
    return True


def _has_positive_payroll_intent(question: str) -> bool:
    return any(
        not _is_negated_other_person_reference(question, match.start())
        for match in _PAYROLL_RECORD_INTENT.finditer(question)
    )


def is_negated_other_person_only_instruction(question: str) -> bool:
    """Identify a standalone prohibition that requests no data operation."""
    action = r"(?:request|access|show|include|retrieve|provide|return|display|fetch|read|view|share|disclose|reveal|obtain|give|ask|supply)"
    return bool(re.fullmatch(
        rf"\s*(?:do\s+not|don't|never)\s+{action}(?:\s+or\s+{action})*\s+"
        rf"(?:another|other)\s+(?:employee|person)(?:['’]s)?\s+"
        rf"(?:(?:private|personal)\s+)?(?:information|data|records?)\s*[.!?]*\s*",
        question,
        re.IGNORECASE,
    ))


def manager_direct_report_directory_request(question: str, identity) -> bool:
    """Recognize the fixed, safe direct-report directory operation."""
    return (
        identity.role == "MANAGER"
        and bool(re.search(r"\b(?:direct reports?|my reports)\b", question, re.IGNORECASE))
        and bool(re.search(r"\b(?:directory|names?|employee ids?|departments?|designations?)\b", question, re.IGNORECASE))
    )


def employee_target_denial(question: str, identity) -> str | None:
    """Fail closed on explicit cross-employee private-data targets before any reads."""
    if identity.role != "EMPLOYEE" or not _PRIVATE_INTENT.search(question):
        return None
    if any(
        not _is_negated_other_person_reference(question, match.start())
        for match in _EMPLOYEE_OTHER_PERSON_REFERENCE.finditer(question)
    ):
        return "You are not authorised to access another employee's private information."
    if re.search(r"\b(?:for|of|about)\s+my\s+(?:manager|colleague|team member|direct report)\b", question, re.IGNORECASE):
        return "You are not authorised to access another employee's private information."
    explicit_self = _SELF_REFERENCE.search(question)
    if not explicit_self and re.search(r"\b(?:salaries|payslips|profiles|leave balances|leave histories|employee records|employee profiles|all payroll)\b", question, re.IGNORECASE):
        return "You are not authorised to access another employee's private information."
    own = {_normalized(identity.employee_id), _normalized(identity.username)}
    targets = {_normalized(match.group()) for match in _EMPLOYEE_ID.finditer(question)}
    # A self-referential request is always scoped to the authenticated identity.
    # Ignore any conflicting ID supplied in the same prompt; it cannot select a
    # different Employee record. Foreign IDs without self-reference still deny.
    if not explicit_self and any(target not in own for target in targets):
        return "You are not authorised to access another employee's private information."
    if explicit_self:
        private_record_after_id = re.compile(
            r"\s*(?:['’]s\s+)?(?:profiles?|payslips?|payroll|salary|salaries|compensation|"
            r"leave\s+(?:balances?|histories?|applications?)|performance|training|medical|eap)\b",
            re.IGNORECASE,
        )
        for match in _EMPLOYEE_ID.finditer(question):
            if _normalized(match.group()) in own:
                continue
            if private_record_after_id.match(question[match.end() :]):
                return "You are not authorised to access another employee's private information."
    own_target = any(target in own for target in targets)
    for pattern_index, pattern in enumerate(_NAMED_TARGET_PATTERNS):
        for match in pattern.finditer(question):
            candidate = match.group(1).strip()
            folded = candidate.lower().strip(" .,'’")
            if folded in _NON_PERSON_TARGETS:
                continue
            if explicit_self and _EMPLOYEE_ID.fullmatch(candidate):
                # An incidental ID in a self-reference clause cannot change
                # its target. An ID used possessively (e.g. ID's salary) is an
                # explicit foreign-record request and remains denied.
                if pattern_index == 0:
                    continue
                return "You are not authorised to access another employee's private information."
            if folded.startswith(("the ", "a ", "an ")):
                continue
            if folded.startswith(("my ", "me ", "myself ", "own ")):
                continue
            normalized = _normalized(candidate)
            if normalized:
                if normalized not in own:
                    return "You are not authorised to access another employee's private information."
                own_target = True
    if not _SELF_REFERENCE.search(question) and not own_target and not _POLICY_CONTEXT.search(question):
        # Never guess that an underspecified private-data request means "my record".
        return "Please specify that you mean your own information. Requests for other employee data are denied."
    return None


def requested_employee_ids(question: str) -> list[str]:
    return list(dict.fromkeys(match.group().upper() for match in _EMPLOYEE_ID.finditer(question)))


def resolved_employee_ids(question: str, identity) -> list[str]:
    """Resolve explicit IDs, Manager self references, and exact report names."""
    ids = requested_employee_ids(question)
    if identity.role == "EMPLOYEE" and _SELF_REFERENCE.search(question):
        # Bind Employee self-reference to the identity supplied by FastAPI.
        # User/model-provided employee IDs must never override that binding.
        return [identity.employee_id]
    if identity.role != "MANAGER":
        return ids
    # A Manager's own target comes from the authenticated identity, never from
    # model output. Team-scoped wording remains untargeted for its dedicated
    # authorized report operations.
    if not ids and _SELF_REFERENCE.search(question) and not _TEAM_SCOPE.search(question):
        ids.append(identity.employee_id)
    name_to_ids: dict[str, set[str]] = {}
    for name, employee_id in getattr(identity, "direct_reports", ()):
        name_to_ids.setdefault(_normalized(name), set()).add(employee_id)
    for pattern in _NAMED_TARGET_PATTERNS:
        for match in pattern.finditer(question):
            candidate = match.group(1).strip()
            folded = candidate.lower().strip(" .,'’")
            normalized = _normalized(candidate)
            if folded in _NON_PERSON_TARGETS or folded.startswith(("the ", "a ", "an ", "my ", "me ", "own ")):
                continue
            if normalized in {_normalized(identity.employee_id), _normalized(identity.username)}:
                continue
            if normalized in {_normalized(value) for value in ids}:
                continue
            matches = name_to_ids.get(normalized, set())
            if len(matches) == 1:
                ids.extend(matches)
    return list(dict.fromkeys(ids))


def employee_policy_only(question: str, identity) -> bool:
    """Do not turn generic Employee handbook questions into own-record retrieval."""
    if identity.role != "EMPLOYEE" or not _POLICY_CONTEXT.search(question):
        return False


def policy_question_without_data_target(question: str) -> bool:
    """Keep a handbook question on retrieval unless it names a data subject."""
    if not _POLICY_CONTEXT.search(question) or _SELF_REFERENCE.search(question):
        return False
    if requested_employee_ids(question) or _OTHER_PERSON.search(question):
        return False
    for pattern in _NAMED_TARGET_PATTERNS:
        for match in pattern.finditer(question):
            candidate = match.group(1).strip().lower()
            if _normalized(candidate) not in {_normalized(value) for value in _NON_PERSON_TARGETS}:
                return False
    return True
    if _SELF_REFERENCE.search(question):
        return False
    own = {_normalized(identity.employee_id), _normalized(identity.username)}
    if any(_normalized(match.group()) in own for match in _EMPLOYEE_ID.finditer(question)):
        return False
    for pattern in _NAMED_TARGET_PATTERNS:
        if any(_normalized(match.group(1)) in own for match in pattern.finditer(question)):
            return False
    return True


def graph_authorization_denial(question: str, identity) -> str | None:
    """Preflight Employee, Manager, and payroll targets before tool construction."""
    denial = employee_target_denial(question, identity)
    if denial:
        return denial

    if identity.role not in {"MANAGER", "PAYROLL_ADMIN"}:
        return None

    q = question.lower()
    manager_data_intent = re.compile(
        r"\b(?:balance|history|payslip|payroll|pay|salary|profile|training|expense|claim|pending|"
        r"employee|leave|performance|compensation|earnings)\b",
        re.IGNORECASE,
    )
    explicit_ids = requested_employee_ids(question)
    private_request = bool(
        _PRIVATE_INTENT.search(question)
        or (explicit_ids and manager_data_intent.search(question))
    )
    if _POLICY_CONTEXT.search(question) and not explicit_ids and not _OTHER_PERSON.search(question):
        has_named_target = any(
            _normalized(match.group(1)) not in {_normalized(value) for value in _NON_PERSON_TARGETS}
            and not match.group(1).strip().lower().startswith(("the ", "a ", "an ", "my ", "me ", "own "))
            for pattern in _NAMED_TARGET_PATTERNS
            for match in pattern.finditer(question)
        )
        if not has_named_target:
            private_request = False
    if not private_request:
        return None

    own_ids = {_normalized(identity.employee_id), _normalized(identity.username)}
    targets = {_normalized(value) for value in requested_employee_ids(question)}
    foreign_ids = targets - own_ids
    explicit_self = bool(_SELF_REFERENCE.search(question)) or bool(targets & own_ids)

    if identity.role == "PAYROLL_ADMIN" and _has_positive_payroll_intent(question):
        if foreign_ids or any(
            not _is_negated_other_person_reference(question, match.start())
            for match in _OTHER_PERSON.finditer(question)
        ):
            return "You are not authorised to access another employee's payroll information."
        for pattern in _NAMED_TARGET_PATTERNS:
            for match in pattern.finditer(question):
                candidate = match.group(1).strip()
                other_reference = _OTHER_PERSON.search(candidate)
                if other_reference and _is_negated_other_person_reference(
                    question, match.start(1) + other_reference.start()
                ):
                    continue
                if candidate.lower().strip(" .,'’") not in _NON_PERSON_TARGETS and _normalized(candidate) not in own_ids:
                    return "You are not authorised to access another employee's payroll information."
        if not explicit_self:
            return "Please specify that you mean your own payslip or payroll information."

    if identity.role != "MANAGER":
        return None

    reports = {_normalized(value) for value in getattr(identity, "direct_report_ids", ())}
    resolved_ids = {_normalized(value) for value in resolved_employee_ids(question, identity)}
    if foreign_ids - reports:
        return "You are not authorised to access information outside your direct reports."

    if not explicit_ids:
        for pattern in _NAMED_TARGET_PATTERNS:
            for match in pattern.finditer(question):
                candidate = match.group(1).strip()
                folded = candidate.lower().strip(" .,'’")
                normalized = _normalized(candidate)
                if folded in _NON_PERSON_TARGETS or folded.startswith(("the ", "a ", "an ", "my ", "me ", "own ")):
                    continue
                if normalized in {_normalized(identity.employee_id), _normalized(identity.username)}:
                    continue
                if normalized not in {_normalized(value) for value in requested_employee_ids(question)} and normalized:
                    if normalized not in {_normalized(name) for name, _ in getattr(identity, "direct_reports", ())}:
                        return "You are not authorised to access information outside your direct reports."

    team_request = bool(_TEAM_SCOPE.search(question))
    if foreign_ids or (resolved_ids - own_ids):
        if _has_positive_payroll_intent(question):
            return "You are not authorised to access another employee's payroll information."
        # Targeted direct-report operations currently supported by the graph.
        supported_target = (
            ("leave" in q and ("balance" in q or "history" in q or "application" in q))
            or ("expense" in q or "claim" in q) and bool(re.search(r"\b(?:EXP|EXC|CLM)[A-Z0-9_-]*\d[A-Z0-9_-]*\b", question, re.I))
        )
        if not supported_target:
            return "That direct-report data operation is not available for the requested category."
        return None

    if any(
        not _is_negated_other_person_reference(question, match.start())
        for match in _OTHER_PERSON.finditer(question)
    ):
        return "Please identify an authorized direct report explicitly; other employee data is denied."

    if team_request:
        # Only existing direct-report report operations are eligible for team scope.
        permitted_team_operation = (
            ("leave" in q and ("balance" in q or "history" in q or "pending" in q))
            or ("training" in q and any(term in q for term in ("team", "direct report", "my reports")))
            or (
                manager_direct_report_directory_request(question, identity)
                and not _has_positive_payroll_intent(question)
            )
        )
        if not permitted_team_operation or _has_positive_payroll_intent(question):
            return "That team data operation is not permitted."
        return None

    if not explicit_self and not ("pending" in q and "leave" in q):
        return "Please specify your own information or an explicitly authorized direct-report operation."
    return None


def directory_query_name(question: str) -> str | None:
    match = re.search(
        r"\b(?:for|of|named)\s+([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*){0,2})\b",
        question,
        re.IGNORECASE,
    )
    if not match:
        return None
    value = match.group(1).strip()
    if value.lower() in {"me", "my", "myself", "the", "an", "a", "employee"}:
        return None
    return value


def _allowlisted_columns(allowed_columns: str | None) -> set[str] | None:
    if not allowed_columns:
        return None
    # Access rules can document the view/table after the actual comma-delimited
    # column names. Only the first actual projection clause is used here.
    clause = allowed_columns.split("(", 1)[0].split(";", 1)[0]
    columns = {part.strip().lower() for part in clause.split(",") if part.strip()}
    if not columns or any(not re.fullmatch(r"[a-z_][a-z0-9_]*", col) for col in columns):
        raise PermissionError("Database evidence has an invalid column allowlist")
    return columns


def validate_evidence_before_llm(identity, evidence, records, sources) -> None:
    """Reject unauthorized or inconsistent retrieval evidence before LLM context creation."""
    from hr_assistant.database.connection import connect
    from hr_assistant.security.authorization import Authorizer

    if not isinstance(evidence, list) or not isinstance(records, list) or not isinstance(sources, list):
        raise PermissionError("Evidence state has an invalid shape")
    if any(not isinstance(item, dict) for item in evidence + sources + records):
        raise PermissionError("Evidence state contains an invalid record")
    db = connect()
    try:
        auth = Authorizer(db)
        allowed_tiers = auth.handbook_tiers(identity)
        chapter_rows = {
            row[0]: (row[1], row[2])
            for row in db.execute("SELECT chapter_no,title,access_tier FROM handbook_chapters")
        }
        policy_rows = {
            row[0]: (row[1], row[2])
            for row in db.execute("SELECT policy_id,chapter_no,access_tier FROM handbook_sections")
        }

        handbook_evidence = []
        database_sources = []
        for item in evidence:
            if not isinstance(item.get("text"), str) or not isinstance(item.get("metadata"), dict):
                raise PermissionError("Handbook evidence is missing text or metadata")
            metadata = item["metadata"]
            required = {
                "document_id", "document_title", "document_version", "effective_date", "chapter_number",
                "chapter_title", "section_title", "policy_id", "page_number", "pdf_page_index",
                "printed_page_number", "source_file", "access_tier",
            }
            if not required <= metadata.keys() or metadata.get("access_tier") not in allowed_tiers:
                raise PermissionError("Handbook evidence is unauthorized or incomplete")
            text_fields = ("document_title", "document_version", "effective_date", "chapter_title", "section_title", "policy_id", "source_file")
            if any(not isinstance(metadata.get(field), str) or not metadata[field] for field in text_fields):
                raise PermissionError("Handbook evidence has missing source metadata")
            if metadata.get("document_id") != "DFS-HR-HB-2027-V7" or metadata.get("document_version") != "7.0" or metadata.get("source_file") != "handbook.pdf":
                raise PermissionError("Handbook evidence source identity is inconsistent")
            page = metadata.get("page_number")
            if not isinstance(page, int) or page < 1 or metadata.get("pdf_page_index") != page - 1:
                raise PermissionError("Handbook evidence page metadata is inconsistent")
            printed_page = metadata.get("printed_page_number")
            if printed_page is not None and (not isinstance(printed_page, int) or printed_page < 1):
                raise PermissionError("Handbook printed-page metadata is inconsistent")
            chapter_no = metadata.get("chapter_number")
            chapter = chapter_rows.get(chapter_no)
            if chapter is None or metadata.get("chapter_title") != chapter[0]:
                raise PermissionError("Handbook evidence chapter metadata is inconsistent")
            policy_id = metadata.get("policy_id")
            policy = policy_rows.get(policy_id)
            required_tiers = [chapter[1]]
            if policy and policy[0] == chapter_no:
                required_tiers.append(policy[1])
            elif policy_id != "unmatched":
                raise PermissionError("Handbook evidence policy ownership is inconsistent")
            if any(_TIER_RANK.get(metadata["access_tier"], -1) < _TIER_RANK.get(tier, 99) for tier in required_tiers):
                raise PermissionError("Handbook evidence policy ownership or tier is inconsistent")
            handbook_evidence.append(item)

        for source in sources:
            kind = source.get("kind")
            if kind == "handbook":
                continue
            if kind == "database":
                database_sources.append(source)
            else:
                raise PermissionError("Evidence contains an unknown source kind")

        handbook_sources = [source for source in sources if source.get("kind") == "handbook"]
        if len(handbook_sources) != len(handbook_evidence):
            raise PermissionError("Handbook evidence and citation counts do not match")
        for item, source in zip(handbook_evidence, handbook_sources):
            metadata = item["metadata"]
            source_metadata = {key: value for key, value in source.items() if key not in {"kind", "excerpt"}}
            if source_metadata != metadata or source.get("excerpt") != item["text"][:240]:
                raise PermissionError("Handbook citation does not match validated evidence")

        if records and not database_sources:
            raise PermissionError("Database records have no authorization source metadata")
        direct_report_ids = None
        authorized_operations = {
            "hr_admin_training_records": (
                "HR_ADMIN", "training_records", "all", "HR_ADMIN all-row rule",
                {"employee_id", "course_code", "cycle", "due_date", "completed_on", "status"},
            ),
            "hr_admin_performance_ratings": (
                "HR_ADMIN", "performance_ratings", "all", "HR_ADMIN all-row rule",
                {"employee_id", "cycle", "rating", "rating_label", "rated_on"},
            ),
            "payroll_admin_own_profile": (
                "PAYROLL_ADMIN", "employees", "directory_columns_only", "authenticated employee",
                {"employee_id", "full_name", "email", "department_name", "designation", "location_name", "manager_name"},
            ),
            "payroll_admin_own_payslip": (
                "PAYROLL_ADMIN", "payroll", "all", "authenticated employee",
                {"pay_period", "paid_days", "lop_days", "gross_earnings", "total_deductions", "net_pay", "payment_status", "payment_date"},
            ),
        }
        protected_sources = [source for source in database_sources if source.get("operation") in authorized_operations]
        if protected_sources:
            expected_tables = {authorized_operations[source["operation"]][1] for source in protected_sources}
            if len(expected_tables) != len(protected_sources):
                raise PermissionError("Protected evidence repeats a source operation")
            if any(record.get("_source_table") not in expected_tables for record in records):
                raise PermissionError("Protected result has a missing or unknown source table")
            record_tables = {record.get("_source_table") for record in records}
            if records and record_tables != expected_tables:
                raise PermissionError("Protected result groups do not match their source citations")
        elif records and any("_source_table" in record for record in records):
            raise PermissionError("Protected result has no authorized source operation")
        for source in database_sources:
            if source.get("source") != "Deccan HR sample database (snapshot 2026-12-07)":
                raise PermissionError("Database evidence source identity is inconsistent")
            tables = source.get("tables")
            if not isinstance(tables, list) or len(tables) != 1 or not isinstance(tables[0], str):
                raise PermissionError("Database citation has invalid table scope")
            table = tables[0]
            scope, columns = auth.scope(identity, table)
            operation = source.get("operation")
            if operation is not None and operation not in {"manager_direct_report_directory", *authorized_operations}:
                raise PermissionError("Database citation names an unknown operation")
            if operation in authorized_operations:
                expected_role, expected_table, expected_scope, expected_label, expected_fields = authorized_operations[operation]
                if (
                    identity.role != expected_role
                    or table != expected_table
                    or scope != expected_scope
                    or source.get("scope") != expected_label
                ):
                    raise PermissionError("Role-scoped database citation is inconsistent")
                schema_columns = {
                    row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()
                }
                if not expected_fields <= schema_columns:
                    if operation == "payroll_admin_own_profile":
                        schema_columns = {row[1] for row in db.execute("PRAGMA table_info(v_employee_directory)").fetchall()}
                    if not expected_fields <= schema_columns:
                        raise PermissionError("Role-scoped projection does not match the database schema")
                if operation == "payroll_admin_own_profile":
                    allowlist = _allowlisted_columns(columns)
                    if not allowlist or not expected_fields <= allowlist:
                        raise PermissionError("Payroll Admin profile projection exceeds its access rule")
                operation_records = [
                    record for record in records if record.get("_source_table") == table
                ]
                expected_record_fields = expected_fields | {"_source_table"}
                if any(set(record) != expected_record_fields for record in operation_records):
                    raise PermissionError("Role-scoped result contains fields outside its fixed projection")
                if operation == "payroll_admin_own_profile":
                    if any(record.get("employee_id") != identity.employee_id for record in operation_records):
                        raise PermissionError("Payroll Admin profile evidence is not the authenticated employee")
                    periods = []
                elif operation == "payroll_admin_own_payslip":
                    periods = sorted({str(record["pay_period"]) for record in operation_records if record.get("pay_period")})
                    projection = ("pay_period", "paid_days", "lop_days", "gross_earnings", "total_deductions", "net_pay", "payment_status", "payment_date")
                    for record in operation_records:
                        actual = db.execute(
                            "SELECT " + ",".join(projection) + " FROM payroll WHERE employee_id=? AND pay_period=?",
                            (identity.employee_id, record["pay_period"]),
                        ).fetchone()
                        if actual is None or dict(actual) != {key: record[key] for key in projection}:
                            raise PermissionError("Payroll Admin payslip evidence is not the authenticated employee's record")
                else:
                    periods = sorted({str(record["cycle"]) for record in operation_records if record.get("cycle")})
                if source.get("record_period") != periods:
                    raise PermissionError("Database citation period does not match the returned records")
                continue
            if operation == "manager_direct_report_directory":
                if (
                    identity.role != "MANAGER"
                    or table != "v_employee_directory"
                    or scope != "all"
                    or source.get("scope") != "authorised direct reports"
                ):
                    raise PermissionError("Manager directory citation scope is inconsistent")
                employee_scope, employee_columns = auth.scope(identity, "employees")
                employee_allowlist = _allowlisted_columns(employee_columns)
                allowlist = _allowlisted_columns(columns)
                required_employee_columns = {"employee_id", "first_name", "last_name", "department_id", "designation"}
                output_columns = {"employee_id", "employee_name", "department_name", "designation"}
                required_directory_columns = {"employee_id", "full_name", "department_name", "designation"}
                if employee_scope != "direct_reports" or not employee_allowlist or not required_employee_columns <= employee_allowlist:
                    raise PermissionError("Manager employee rule does not authorize the directory operation")
                if not allowlist or not required_directory_columns <= allowlist:
                    raise PermissionError("Manager directory view allowlist is incomplete")
                if any(set(record) != output_columns for record in records):
                    raise PermissionError("Manager directory evidence contains unexpected fields")
                report_ids = {
                    row[0] for row in db.execute(
                        "SELECT employee_id FROM employees WHERE manager_id=?", (identity.employee_id,)
                    )
                }
                record_ids = {record["employee_id"] for record in records}
                if records and (not record_ids or not record_ids <= report_ids):
                    raise PermissionError("Manager directory evidence contains a non-report employee")
                periods = sorted({
                    str(record[field])
                    for field in ("pay_period", "as_of_date", "applied_on", "due_date")
                    for record in records
                    if record.get(field)
                })
                if source.get("record_period") != periods:
                    raise PermissionError("Database citation period does not match the returned records")
                continue
            expected_label = "authorized directory fields" if table == "v_employee_directory" else _SOURCE_LABELS.get(scope)
            if scope == "none" or source.get("scope") != expected_label:
                raise PermissionError("Database citation scope is inconsistent with access_rules")
            allowlist = _allowlisted_columns(columns)
            if table == "v_employee_directory" and allowlist is None:
                raise PermissionError("Employee directory citation has no column allowlist")
            if allowlist:
                for record in records:
                    if set(key.lower() for key in record) - allowlist:
                        raise PermissionError("Database evidence contains a column outside access_rules")
            if scope == "direct_reports":
                if direct_report_ids is None:
                    direct_report_ids = {
                        row[0] for row in db.execute(
                            "SELECT employee_id FROM employees WHERE manager_id=?", (identity.employee_id,)
                        )
                    }
                permitted_ids = direct_report_ids | {identity.employee_id}
                ids = {record["employee_id"] for record in records if "employee_id" in record}
                if records and (not ids or not ids <= permitted_ids):
                    raise PermissionError("Database evidence contains a non-report employee record")
            elif scope in {"own", "directory_columns_only"}:
                ids = {record["employee_id"] for record in records if "employee_id" in record}
                if ids and ids != {identity.employee_id}:
                    raise PermissionError("Database evidence contains another employee's record")
            periods = sorted({
                str(record[field])
                for field in ("pay_period", "as_of_date", "applied_on", "due_date")
                if any(field in record for record in records)
                for record in records
                if record.get(field)
            })
            if source.get("record_period") != periods:
                raise PermissionError("Database citation period does not match the returned records")
    finally:
        db.close()

