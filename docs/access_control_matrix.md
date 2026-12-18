# Access control matrix

Authoritative permissions are actual rows from `access_rules`. Values are not normalized into broader role assumptions.

| Role | Table / view | Scope | Allowed columns / filter | Notes |
|---|---|---|---|---|
| EMPLOYEE | `compensation` | own |  | Own CTC only |
| EMPLOYEE | `disciplinary_actions` | none |  | HR only |
| EMPLOYEE | `employees` | directory_columns_only | employee_id, full_name, email, department_name, designation, location_name, manager_name (view v_employee_directory) | Own full row via employee_id; everyone else via directory view only |
| EMPLOYEE | `expense_claims` | own |  | Own claims only |
| EMPLOYEE | `handbook_sections` | all | access_tier = 'ALL' | Retrieve only ALL-tier policy sections |
| EMPLOYEE | `leave_applications` | own |  | Own applications only |
| EMPLOYEE | `leave_balances` | own |  | Own balances only |
| EMPLOYEE | `payroll` | own |  | Own payslips only |
| EMPLOYEE | `performance_ratings` | own |  | Own rating only |
| EMPLOYEE | `pip_cases` | none |  | HR only; employees are told in person |
| EMPLOYEE | `salary_bands` | none |  | HR & Finance Only (DFS-HRF-28.2) |
| EMPLOYEE | `separations` | own |  | Own separation record only |
| EMPLOYEE | `training_records` | own |  | Own training only |
| EMPLOYEE | `v_employee_directory` | all | employee_id, full_name, email, department_name, designation, location_name, manager_name (view v_employee_directory) | Safe for every role; contains no phone, gender or pay |
| HR_ADMIN | `compensation` | all |  | Includes salary bands and increments |
| HR_ADMIN | `disciplinary_actions` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `employees` | all |  | Full row including phone and gender (HR need) |
| HR_ADMIN | `expense_claims` | all |  | Read; approval by payroll/finance |
| HR_ADMIN | `handbook_sections` | all | access_tier IN ('ALL','MGR','HR') | All policy sections |
| HR_ADMIN | `leave_applications` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `leave_balances` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `payroll` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `performance_ratings` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `pip_cases` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `salary_bands` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `separations` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `training_records` | all |  | HR & Finance tier (DFS-HRF-28.9) |
| HR_ADMIN | `v_employee_directory` | all | employee_id, full_name, email, department_name, designation, location_name, manager_name (view v_employee_directory) | Safe for every role; contains no phone, gender or pay |
| MANAGER | `compensation` | own |  | Own CTC only |
| MANAGER | `disciplinary_actions` | none |  | HR only |
| MANAGER | `employees` | direct_reports | employee_id, first_name, last_name, email, department_id, designation, grade_id, location_id, date_of_joining, employment_category, employment_status, probation_end_date, confirmation_date | Direct reports (manager_id = user's employee_id) plus own row; never gender or phone |
| MANAGER | `expense_claims` | direct_reports |  | Approval limit Rs 50,000 per claim (DFS-MGR-27.9) |
| MANAGER | `handbook_sections` | all | access_tier IN ('ALL','MGR') | Managers-Only chapter included |
| MANAGER | `leave_applications` | direct_reports |  | Approve or reject for direct reports (DFS-MGR-27.3) |
| MANAGER | `leave_balances` | direct_reports |  | Direct reports plus own |
| MANAGER | `payroll` | own |  | Managers do not see team payroll |
| MANAGER | `performance_ratings` | direct_reports |  | Direct reports plus own; not other teams |
| MANAGER | `pip_cases` | none |  | HR only; employees are told in person |
| MANAGER | `salary_bands` | none |  | HR & Finance Only (DFS-HRF-28.2) |
| MANAGER | `separations` | own |  | Own separation record only |
| MANAGER | `training_records` | direct_reports |  | Compliance completion for the team |
| MANAGER | `v_employee_directory` | all | employee_id, full_name, email, department_name, designation, location_name, manager_name (view v_employee_directory) | Safe for every role; contains no phone, gender or pay |
| PAYROLL_ADMIN | `compensation` | all |  | Increments and CTC |
| PAYROLL_ADMIN | `disciplinary_actions` | none |  | HR only |
| PAYROLL_ADMIN | `employees` | directory_columns_only | employee_id, full_name, email, department_name, designation, location_name, manager_name (view v_employee_directory); plus employee_id, grade_id, employment_status, date_of_joining, employment_category for payroll | Needs no phone or personal data beyond payroll basics |
| PAYROLL_ADMIN | `expense_claims` | all |  | Reimbursement processing |
| PAYROLL_ADMIN | `handbook_sections` | all | access_tier IN ('ALL','MGR','HR') | HR & Finance tier |
| PAYROLL_ADMIN | `leave_applications` | none |  | Finance does not see team leave (DFS-HRF-28.9); LOP shown in payroll rows |
| PAYROLL_ADMIN | `leave_balances` | all | employee_id, leave_type, available_days, carried_forward | Needed for EL encashment calculations |
| PAYROLL_ADMIN | `payroll` | all |  | Payroll processing (DFS-HRF-28.8) |
| PAYROLL_ADMIN | `performance_ratings` | none |  | Payroll sees increments via compensation only |
| PAYROLL_ADMIN | `pip_cases` | none |  | HR only; employees are told in person |
| PAYROLL_ADMIN | `salary_bands` | all |  | HR & Finance Only |
| PAYROLL_ADMIN | `separations` | own |  | Own separation record only |
| PAYROLL_ADMIN | `training_records` | own |  | Own training only |
| PAYROLL_ADMIN | `v_employee_directory` | all | employee_id, full_name, email, department_name, designation, location_name, manager_name (view v_employee_directory) | Safe for every role; contains no phone, gender or pay |

## Tier mapping

- **EMPLOYEE** (`ALL`): Any employee: own data, directory and All-Employees policy sections
- **HR_ADMIN** (`HR`): Named People-function staff: all people data, HR & Finance Only policy sections
- **MANAGER** (`MGR`): Grade 4+ people managers: direct-report leave, training, ratings; Managers-Only policy sections
- **PAYROLL_ADMIN** (`HR`): Named Finance/payroll staff: payroll, compensation, salary bands, expense claims

## Enforcement notes

- Authorization reads `access_rules` on the database connection for each call. Missing rules fail closed.
- Manager direct-report checks use `employees.manager_id`; no department-based inference.
- Manager graph requests resolve direct-report IDs/names from the trusted server identity context before tool construction. Unsupported or out-of-scope targets are denied; supported targeted leave/claim operations are checked again by the repository.
- PAYROLL_ADMIN's database rule remains `all`, but `HRRepository.latest_payslip` permits only the authenticated principal's own employee ID until a trusted employee-assignment source exists. No assignment table exists in the current schema; the role-level rule is not treated as an assignment.
- Handbook filters: EMPLOYEE ALL; MANAGER ALL+MGR; HR_ADMIN/PAYROLL_ADMIN ALL+MGR+HR per role/tier mapping and handbook section tier.
- Directory searches use only `v_employee_directory` columns.
- The Employee own-profile projection uses the exact Employee `employees` allowlist, which maps to `v_employee_directory`; grade and employment status are not available to Employees. HR Admin target-profile reads use one explicit employee-ID predicate and a fixed projection under the existing `employees=all` rule.
- Personal API pages pass the authenticated identity's employee ID to leave and payroll repository methods. Query-string employee IDs are ignored. Manager team leave is scoped with `employees.manager_id` and excludes the Manager's own row; names come only from the Manager-approved `first_name`/`last_name` projection.
- Handbook catalog metadata is filtered by chapter and section access tiers derived from `access_rules` before it leaves the API. Handbook content is returned only by the existing tier-filtered semantic or exact-policy retriever.
- `v_headcount_by_department` has no `access_rules` entry and is not exposed. HR_ADMIN training and performance reads are implemented through dedicated repository/tools with fixed projections under their existing `all` rules. Employee training/performance and Manager performance reads remain unavailable through the current supported operations.
- Source `HR_ADMIN` permissions include all rows for listed tables; this does not establish access to missing POSH/EAP repositories or override external case-owner safeguards.
- PAYROLL_ADMIN has all payroll/compensation/bands/claims, specified leave-balance projection only, and no leave-application, performance, PIP, or disciplinary access.
- The end-to-end audit added no role or table permissions. Personal API reads derive the target from authenticated identity; Manager team operations use the actual `manager_id` relationship. Regression and role checks are listed in `BUILD_PROGRESS.md`.
