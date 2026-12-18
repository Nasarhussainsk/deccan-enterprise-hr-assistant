from langchain_core.tools import tool
from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.rag.retriever import search, lookup_policy

def make_tools(identity):
    repo=HRRepository(connect())
    @tool
    def handbook_search(query: str) -> list[dict]:
        "Search handbook sections the authenticated user may access, with citations."
        try:
            results=search(query,identity)
            repo.audit(identity,"handbook_search","allowed" if results else "refused","authorized tier-filtered search")
            return results
        except Exception as e:
            repo.audit(identity,"handbook_search","blocked",type(e).__name__)
            raise
    @tool
    def policy_id_lookup(policy_id: str) -> list[dict]:
        "Look up one exact handbook policy ID when the authenticated user is allowed its tier."
        try:
            results=lookup_policy(policy_id,identity); repo.audit(identity,"policy_id_lookup","allowed" if results else "refused","authorized tier-filtered policy lookup"); return results
        except Exception as e:
            repo.audit(identity,"policy_id_lookup","blocked",type(e).__name__); raise
    @tool
    def own_profile() -> dict:
        "Get the authenticated employee's permitted profile fields."
        try:
            data=repo.own_profile(identity); repo.audit(identity,"own_profile","allowed"); return data
        except Exception as e:
            repo.audit(identity,"own_profile","blocked",type(e).__name__); raise
    @tool
    def employee_profile(employee_id: str) -> dict | None:
        "Get one profile using the authenticated role's employee-table scope."
        try:
            data=repo.employee_profile(identity,employee_id); repo.audit(identity,"employee_profile","allowed" if data else "refused"); return data
        except Exception as e:
            repo.audit(identity,"employee_profile","blocked",type(e).__name__); raise
    @tool
    def leave_balance(employee_id: str="") -> list[dict]:
        "Get own leave balance, or an authorised direct report / HR record."
        try:
            data=repo.leave_balances(identity,employee_id or None); repo.audit(identity,"leave_balance","allowed"); return data
        except Exception as e:
            repo.audit(identity,"leave_balance","blocked",type(e).__name__); raise
    @tool
    def latest_payslip(employee_id: str="") -> dict | None:
        "Get the permitted latest payslip for self or an authorised payroll query."
        try:
            data=repo.latest_payslip(identity,employee_id or None); repo.audit(identity,"latest_payslip","allowed"); return data
        except Exception as e:
            repo.audit(identity,"latest_payslip","blocked",type(e).__name__); raise
    @tool
    def leave_application_history(employee_id: str="") -> list[dict]:
        "Get own leave history or a database-authorised target history."
        try:
            data=repo.leave_history(identity,employee_id or None); repo.audit(identity,"leave_application_history","allowed"); return data
        except Exception as e:
            repo.audit(identity,"leave_application_history","blocked",type(e).__name__); raise
    @tool
    def manager_pending_leave() -> list[dict]:
        "Get pending leave applications from authenticated manager's direct reports."
        try:
            data=repo.manager_pending_leave(identity); repo.audit(identity,"manager_pending_leave","allowed"); return data
        except Exception as e:
            repo.audit(identity,"manager_pending_leave","blocked",type(e).__name__); raise
    @tool
    def manager_training_status() -> list[dict]:
        "Get training status for authenticated manager's direct reports."
        try:
            data=repo.manager_training(identity); repo.audit(identity,"manager_training_status","allowed"); return data
        except Exception as e:
            repo.audit(identity,"manager_training_status","blocked",type(e).__name__); raise
    @tool
    def hr_admin_training_records() -> list[dict]:
        "Get the fixed training-record projection authorized for the authenticated HR Admin."
        try:
            data=repo.hr_admin_training_records(identity); repo.audit(identity,"hr_admin_training_records","allowed"); return data
        except Exception as e:
            repo.audit(identity,"hr_admin_training_records","blocked",type(e).__name__); raise
    @tool
    def hr_admin_performance_ratings() -> list[dict]:
        "Get the fixed performance-rating projection authorized for the authenticated HR Admin."
        try:
            data=repo.hr_admin_performance_ratings(identity); repo.audit(identity,"hr_admin_performance_ratings","allowed"); return data
        except Exception as e:
            repo.audit(identity,"hr_admin_performance_ratings","blocked",type(e).__name__); raise
    @tool
    def manager_direct_report_directory() -> list[dict]:
        "List only the authenticated Manager's direct reports with employee ID, name, department and designation."
        try:
            data=repo.manager_direct_report_directory(identity); repo.audit(identity,"manager_direct_report_directory","allowed"); return data
        except Exception as e:
            repo.audit(identity,"manager_direct_report_directory","blocked",type(e).__name__); raise
    @tool
    def expense_claim_status(claim_id: str) -> dict | None:
        "Get one expense claim status only if source database rules authorize it."
        try:
            data=repo.expense_status(identity,claim_id); repo.audit(identity,"expense_claim_status","allowed" if data else "refused","source-authorized claim lookup"); return data
        except Exception as e:
            repo.audit(identity,"expense_claim_status","blocked",type(e).__name__); raise
    @tool
    def employee_directory(name: str) -> list[dict]:
        "Search safe employee directory fields only."
        try:
            data=repo.directory(identity,name); repo.audit(identity,"employee_directory","allowed" if data else "refused","safe directory projection"); return data
        except Exception as e:
            repo.audit(identity,"employee_directory","blocked",type(e).__name__); raise
    return [handbook_search,policy_id_lookup,own_profile,employee_profile,leave_balance,latest_payslip,leave_application_history,manager_pending_leave,manager_training_status,hr_admin_training_records,hr_admin_performance_ratings,manager_direct_report_directory,expense_claim_status,employee_directory]
