# Frontend navigation and read-only pages

The sidebar is role-aware and is populated from the authenticated user's role. Dashboard buttons use Streamlit callbacks to set the destination before the keyed navigation radio is instantiated on the next rerun.

## Dedicated pages

- **HR Handbook** loads an authorized chapter/policy catalog from `/handbook/catalog`. The API filters chapter and section tiers with SQLite `access_rules`. Exact policy reads and semantic searches use `/handbook/search`, which delegates to the existing tier-filtered Chroma retriever. Citations show handbook title/version, chapter/section, policy ID, PDF page, and printed page when present.
- **My Leave** calls `/leave/balances` and, for roles with access, `/leave/history`. Both routes use the employee ID resolved from the server identity. A Manager's personal page passes the Manager's own ID; Manager direct-report balances remain a separate Team Reports operation.
- **My Payslip** calls `/payslip`. The route uses the authenticated user's own employee ID and the existing repository rule, including the PAYROLL_ADMIN fail-closed cross-employee guard. Monetary fields display without a currency symbol because payroll schema has no currency code.
- **AI HR Assistant** remains a separate conversational interface.
- Manager **Team Reports** uses the existing Manager-authorized operations. Team leave is filtered by `employees.manager_id`, excludes the Manager's personal row, and includes names only through the approved employee projection. Training status uses the existing Manager training query.
- HR Admin **Employee Directory** remains a name search over the safe `v_employee_directory` projection.

## Supported-operation limits

HR Admin training and performance reads use dedicated fixed-projection repository operations under the existing `all` access rules. Employee training/performance and Manager performance reads remain unavailable. Department headcount uses a database view without an `access_rules` row and is not exposed. HR Admin directory search is name based; department-wide enumeration is not available. Employee profile grade and employment status are outside the Employee projection.

Payroll data has no currency field. The page displays source numbers without adding `$`, `₹`, or a currency code. Do not infer currency from locale.

## Four-role manual walkthrough

Use the local demo sign-in and only the provided synthetic identities. Confirm each visible Dashboard shortcut opens its named page, then use the sidebar to return to Dashboard between checks.

| Role | Verify | Expected boundary |
|---|---|---|
| EMPLOYEE | My Profile, HR Handbook, My Leave, My Payslip, and AI HR Assistant | Handbook is ALL tier; profile omits grade/status; personal pages use own records; another employee's private-data prompt is denied. Own performance/training have no operation and are reported unavailable. |
| MANAGER | My Profile and My Leave; Team Reports leave balances, training, pending leave; payslip; Handbook | Personal pages contain own records; team leave/training contain only current `employees.manager_id` direct reports; team leave omits the Manager's own row; handbook is ALL/MGR; team payroll and unsupported team performance are unavailable/denied. |
| HR_ADMIN | My Profile, a target profile by employee ID, name-based Employee Directory, Handbook, personal leave/payslip, training and performance records | Target profile uses the fixed projection under the existing HR `employees=all` rule; training/performance use fixed minimal projections under their existing `all` rules; handbook is ALL/MGR/HR; no department-wide enumeration or headcount route is available. |
| PAYROLL_ADMIN | My Payslip, My Leave, Handbook, and AI HR Assistant | Personal pages use own identity; foreign payslip and payroll summary remain denied without an assignment source; handbook is ALL/MGR/HR; leave history and team reports are not exposed. |

The automated tests cover navigation, identity binding, Manager report scope, HR Admin target profiles, and tier filtering. Do not treat this manual checklist as executed unless each page is checked against a running local API.

## Regression tests

```powershell
.venv\Scripts\python.exe -m pytest tests/security/test_frontend_navigation.py tests/security/test_api_read_pages.py -q -p no:cacheprovider
```

The navigation test clicks each role's four Dashboard shortcuts and checks the selected destination with a mocked, synthetic local API response. API tests verify personal reads bind to the server identity and handbook catalog metadata stays within the role's authorized tiers.
