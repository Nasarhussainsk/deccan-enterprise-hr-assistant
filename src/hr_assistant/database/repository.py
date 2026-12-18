from hr_assistant.security.authorization import Authorizer
from hr_assistant.security.identity import Identity, AuthorizationError
import re

class HRRepository:
    def __init__(self, db): self.db=db; self.auth=Authorizer(db)
    def _identity_from_row(self, row):
        values = dict(row)
        if values["role"] == "MANAGER":
            reports = self.db.execute(
                "SELECT employee_id, first_name || ' ' || last_name FROM employees WHERE manager_id=?",
                (values["employee_id"],),
            ).fetchall()
            values["direct_report_ids"] = frozenset(report[0] for report in reports)
            values["direct_reports"] = tuple((report[1], report[0]) for report in reports)
        return Identity(**values)
    def identity(self, username: str) -> Identity | None:
        row=self.db.execute("SELECT user_id,username,employee_id,role,access_tier FROM users_roles WHERE username=? AND is_active=1",(username,)).fetchone()
        return self._identity_from_row(row) if row else None
    def identity_by_subject(self, subject: str) -> Identity | None:
        row=self.db.execute("SELECT user_id,username,employee_id,role,access_tier FROM users_roles WHERE user_id=? AND is_active=1",(subject,)).fetchone()
        return self._identity_from_row(row) if row else None
    def audit(self, identity, tool: str, decision: str, reason: str = ""):
        # Audit writes are deliberately separate from read-only business queries.
        import sqlite3
        from hr_assistant.config import settings
        conn = sqlite3.connect(settings.database_path)
        try:
            conn.execute("INSERT INTO audit_log(user_id,role,implementation,tool_called,decision,reason) VALUES(?,?,?,?,?,?)", (identity.user_id, identity.role, "langchain-langgraph", tool, decision, reason[:300]))
            conn.commit()
        finally:
            conn.close()
    def own_profile(self, identity):
        scope, allowed = self.auth.require(identity,"employees",identity.employee_id)
        if scope == "directory_columns_only":
            # The Employee access rule names the safe directory-view projection.
            # Use exactly those fields; never select adjacent columns from employees.
            if not allowed:
                raise AuthorizationError("Employee profile allowlist is unavailable")
            clause = allowed.split("(",1)[0].split(";",1)[0]
            columns = [part.strip().lower() for part in clause.split(",") if part.strip()]
            if not columns or any(not re.fullmatch(r"[a-z_][a-z0-9_]*", col) for col in columns):
                raise AuthorizationError("Employee profile allowlist is invalid")
            return dict(self.db.execute(
                f"SELECT {', '.join(columns)} FROM v_employee_directory WHERE employee_id=?",
                (identity.employee_id,),
            ).fetchone())
        if scope == "all" and not allowed:
            return dict(self.db.execute("SELECT * FROM employees WHERE employee_id=?",(identity.employee_id,)).fetchone())
        if allowed:
            clause = allowed.split("(",1)[0].split(";",1)[0]
            permitted = {part.strip().lower() for part in clause.split(",") if part.strip()}
            preferred = ["employee_id","first_name","last_name","email","designation","department_id","grade_id","employment_status"]
            columns = [col for col in preferred if col in permitted]
            if not columns:
                raise AuthorizationError("Employee profile allowlist has no supported fields")
            return dict(self.db.execute(
                f"SELECT {', '.join(columns)} FROM employees WHERE employee_id=?",
                (identity.employee_id,),
            ).fetchone())
        raise AuthorizationError("Employee profile access is not configured")
    def employee_profile(self, identity, employee_id: str):
        """Read one HR-authorized employee profile with an explicit projection."""
        scope, allowed = self.auth.require(identity, "employees", employee_id)
        if scope == "all" and identity.role == "HR_ADMIN":
            columns = [
                "employee_id", "first_name", "last_name", "email", "designation",
                "department_id", "grade_id", "location_id", "employment_category",
                "employment_status", "date_of_joining",
            ]
        elif scope == "direct_reports" and allowed:
            clause = allowed.split("(", 1)[0].split(";", 1)[0]
            permitted = {part.strip().lower() for part in clause.split(",") if part.strip()}
            columns = [
                column for column in (
                    "employee_id", "first_name", "last_name", "email", "designation",
                    "department_id", "grade_id", "location_id", "employment_category",
                    "employment_status", "date_of_joining",
                ) if column in permitted
            ]
        else:
            raise AuthorizationError("Employee profile access is not configured")
        if not columns:
            raise AuthorizationError("Employee profile projection is empty")
        row = self.db.execute(
            f"SELECT {', '.join(columns)} FROM employees WHERE employee_id=?",
            (employee_id,),
        ).fetchone()
        return dict(row) if row else None
    def leave_balances(self, identity, employee_id=None):
        target=employee_id or identity.employee_id; scope,allowed=self.auth.require(identity,"leave_balances",target)
        if scope == "direct_reports":
            if employee_id is not None:
                rows=self.db.execute("SELECT employee_id,leave_year,leave_type,available_days,scheduled_days,pending_days,as_of_date FROM leave_balances WHERE employee_id=?",(target,))
            else:
                self.auth.require(identity,"employees")
                rows=self.db.execute(
                    "SELECT e.employee_id,e.first_name||' '||e.last_name AS employee,"
                    "b.leave_year,b.leave_type,b.available_days,b.scheduled_days,b.pending_days,b.as_of_date "
                    "FROM leave_balances b JOIN employees e USING(employee_id) "
                    "WHERE e.manager_id=? ORDER BY e.employee_id,b.leave_type",
                    (identity.employee_id,),
                )
        elif scope == "all":
            if allowed:
                permitted={part.strip().lower() for part in allowed.split("(",1)[0].split(";",1)[0].split(",") if part.strip()}
                columns=[column for column in ("employee_id","leave_year","leave_type","available_days","carried_forward","credited_ytd","used_days","scheduled_days","pending_days","as_of_date") if column in permitted]
                if not columns or not permitted <= set(columns):
                    raise AuthorizationError("Leave balance column allowlist is invalid")
                rows=self.db.execute(f"SELECT {', '.join(columns)} FROM leave_balances WHERE employee_id=?",(target,))
            else:
                rows=self.db.execute("SELECT employee_id,leave_year,leave_type,available_days,carried_forward FROM leave_balances WHERE employee_id=?",(target,))
        else: rows=self.db.execute("SELECT leave_year,leave_type,carried_forward,credited_ytd,used_days,scheduled_days,pending_days,available_days,as_of_date FROM leave_balances WHERE employee_id=?",(identity.employee_id,))
        return [dict(r) for r in rows]
    def latest_payslip(self, identity, employee_id=None):
        target=employee_id or identity.employee_id
        # A role-level 'all' rule is not an employee assignment. No trusted
        # payroll-assignment source exists, so cross-employee access fails closed.
        if identity.role == "PAYROLL_ADMIN" and target != identity.employee_id:
            raise AuthorizationError("PAYROLL_ADMIN cross-employee payroll assignment is not established")
        self.auth.require(identity,"payroll",target)
        scope,_=self.auth.scope(identity,"payroll")
        if scope == "own": target=identity.employee_id
        row=self.db.execute("SELECT pay_period,paid_days,lop_days,gross_earnings,total_deductions,net_pay,payment_status,payment_date FROM payroll WHERE employee_id=? ORDER BY pay_period DESC LIMIT 1",(target,)).fetchone()
        return dict(row) if row else None
    def directory(self, identity, query):
        self.auth.require(identity,"v_employee_directory")
        return [dict(r) for r in self.db.execute("SELECT employee_id,full_name,email,department_name,designation,location_name,manager_name FROM v_employee_directory WHERE full_name LIKE ? LIMIT 10",(f"%{query}%",))]

    def manager_direct_report_directory(self, identity):
        """Return the fixed safe directory projection for this Manager's reports only."""
        if identity.role != "MANAGER":
            raise AuthorizationError("Manager direct-report directory access is required")
        employee_scope, employee_columns = self.auth.require(identity, "employees")
        directory_scope, directory_columns = self.auth.scope(identity, "v_employee_directory")
        if employee_scope != "direct_reports" or directory_scope != "all":
            raise AuthorizationError("Manager direct-report directory rules are unavailable")

        def column_names(value):
            if not value:
                return set()
            clause = value.split("(", 1)[0].split(";", 1)[0]
            columns = {part.strip().lower() for part in clause.split(",") if part.strip()}
            if not columns or any(not re.fullmatch(r"[a-z_][a-z0-9_]*", col) for col in columns):
                raise AuthorizationError("Manager directory column allowlist is invalid")
            return columns

        if not {"employee_id", "first_name", "last_name", "department_id", "designation"} <= column_names(employee_columns):
            raise AuthorizationError("Manager employee allowlist does not support this directory operation")
        if not {"employee_id", "full_name", "department_name", "designation"} <= column_names(directory_columns):
            raise AuthorizationError("Manager directory view allowlist does not support this projection")

        rows = self.db.execute(
            "SELECT d.employee_id, d.full_name AS employee_name, d.department_name, d.designation "
            "FROM employees e JOIN v_employee_directory d ON d.employee_id=e.employee_id "
            "WHERE e.manager_id=? ORDER BY d.full_name, d.employee_id",
            (identity.employee_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def leave_history(self, identity, employee_id=None):
        target=employee_id or identity.employee_id
        self.auth.require(identity,"leave_applications",target)
        scope,_=self.auth.scope(identity,"leave_applications")
        if scope=="direct_reports":
            if employee_id is not None:
                rows=self.db.execute("SELECT application_id,employee_id,leave_type,start_date,end_date,days_requested,application_status,applied_on FROM leave_applications WHERE employee_id=? ORDER BY applied_on DESC LIMIT 100",(target,))
            else:
                self.auth.require(identity,"employees")
                rows=self.db.execute(
                    "SELECT a.application_id,e.employee_id,e.first_name||' '||e.last_name AS employee,"
                    "a.leave_type,a.start_date,a.end_date,a.days_requested,a.application_status,a.applied_on "
                    "FROM leave_applications a JOIN employees e USING(employee_id) "
                    "WHERE e.manager_id=? ORDER BY a.applied_on DESC LIMIT 100",
                    (identity.employee_id,),
                )
        elif scope=="all":
            rows=self.db.execute("SELECT application_id,employee_id,leave_type,start_date,end_date,days_requested,application_status,applied_on FROM leave_applications WHERE employee_id=? ORDER BY applied_on DESC LIMIT 100",(target,))
        else:
            rows=self.db.execute("SELECT leave_type,start_date,end_date,days_requested,application_status,applied_on FROM leave_applications WHERE employee_id=? ORDER BY applied_on DESC LIMIT 100",(identity.employee_id,))
        return [dict(r) for r in rows]
    def manager_pending_leave(self, identity):
        self.auth.require(identity,"leave_applications")
        self.auth.require(identity,"employees")
        scope,_=self.auth.scope(identity,"leave_applications")
        if scope!="direct_reports": raise PermissionError("Manager direct-report scope is required")
        rows=self.db.execute("SELECT a.application_id,e.employee_id,e.first_name||' '||e.last_name AS employee,a.leave_type,a.start_date,a.end_date,a.days_requested,a.applied_on FROM leave_applications a JOIN employees e USING(employee_id) WHERE e.manager_id=? AND a.application_status='Pending' ORDER BY a.applied_on LIMIT 100",(identity.employee_id,))
        return [dict(r) for r in rows]
    def manager_training(self, identity):
        self.auth.require(identity,"training_records")
        self.auth.require(identity,"employees")
        scope,_=self.auth.scope(identity,"training_records")
        if scope!="direct_reports": raise PermissionError("Manager direct-report scope is required")
        rows=self.db.execute("SELECT t.employee_id,c.course_name,t.cycle,t.due_date,t.completed_on,t.status FROM training_records t JOIN employees e USING(employee_id) JOIN training_courses c USING(course_code) WHERE e.manager_id=? ORDER BY t.due_date LIMIT 200",(identity.employee_id,))
        return [dict(r) for r in rows]

    def hr_admin_training_records(self, identity):
        """Read the minimal training projection under the HR_ADMIN all-row rule."""
        if identity.role != "HR_ADMIN":
            raise AuthorizationError("HR Admin training access is required")
        scope, _ = self.auth.require(identity, "training_records")
        if scope != "all":
            raise AuthorizationError("HR Admin training access rule is unavailable")
        rows = self.db.execute(
            "SELECT employee_id,course_code,cycle,due_date,completed_on,status "
            "FROM training_records ORDER BY cycle,employee_id,course_code"
        ).fetchall()
        return [dict(row) for row in rows]

    def hr_admin_performance_ratings(self, identity):
        """Read the minimal performance projection under the HR_ADMIN all-row rule."""
        if identity.role != "HR_ADMIN":
            raise AuthorizationError("HR Admin performance access is required")
        scope, _ = self.auth.require(identity, "performance_ratings")
        if scope != "all":
            raise AuthorizationError("HR Admin performance access rule is unavailable")
        rows = self.db.execute(
            "SELECT employee_id,cycle,rating,rating_label,rated_on "
            "FROM performance_ratings ORDER BY cycle,employee_id"
        ).fetchall()
        return [dict(row) for row in rows]
    def expense_status(self, identity, claim_id: str):
        scope,_=self.auth.require(identity,"expense_claims")
        columns="claim_id,employee_id,claim_type,expense_date,submitted_on,amount,status,decision_comment"
        if scope=="own":
            row=self.db.execute(f"SELECT {columns} FROM expense_claims WHERE claim_id=? AND employee_id=?",(claim_id,identity.employee_id)).fetchone()
        elif scope=="direct_reports":
            row=self.db.execute(
                f"SELECT {columns} FROM expense_claims WHERE claim_id=? AND "
                "(employee_id=? OR employee_id IN (SELECT employee_id FROM employees WHERE manager_id=?))",
                (claim_id,identity.employee_id,identity.employee_id),
            ).fetchone()
        elif scope=="all":
            row=self.db.execute(f"SELECT {columns} FROM expense_claims WHERE claim_id=?",(claim_id,)).fetchone()
        else:
            raise AuthorizationError("Access denied for expense_claims")
        if not row: return None
        return dict(row)
