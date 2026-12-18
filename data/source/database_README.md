# Deccan Financial Services - HR Sample Database (100 employees)

> **FICTIONAL DEMO DATA.** Every person, ID, e-mail, phone number, salary, balance and case in this pack is synthetic. It exists only for developing and testing the capstone RAG and multi-agent HR assistant. It is not real HR data and not legal or tax advice.

**Snapshot date:** 2026-12-07. **Aligned with:** Deccan Financial Services Employee Handbook v7.0 (`DFS-HR-HB-2027-V7`). Policy numbers in the data (leave quotas, notice periods, HRA 50% of basic, PF 12%, probation 90/180 days, rating-linked increments, salary bands) follow the handbook, so a RAG answer and an SQL answer agree.

## Files
| File | Purpose |
|---|---|
| `deccan_hr_100.sqlite` | The database (foreign keys, CHECK constraints, indexes, 2 views) |
| `schema.sql` | DDL with comments on access tiers |
| `csv/` | One CSV per table |
| `validate_db.py` | 38 integrity and policy checks (`python validate_db.py deccan_hr_100.sqlite`) |

## Tables
| Table | Rows | Notes |
|---|---|---|
| `access_rules` | 56 | Role x table access scope - drives MCP tool authorisation and guardrails |
| `audit_log` | 0 | Empty; write every allowed/blocked decision here for the evaluation |
| `compensation` | 100 | **HR & Finance only** - current CTC, previous CTC after the April 2026 increment, intern stipends |
| `departments` | 13 | 13 functions incl. Executive Office; heads in `function_head_id` |
| `disciplinary_actions` | 5 | 5 cases (HR only) |
| `employees` | 100 | 100 people: org tree via `manager_id`, grade, category, status, probation and confirmation dates |
| `expense_claims` | 51 | 51 claims with rule-based rejections (45-day limit, missing bills, mini-bar) |
| `grades` | 5 | Grades 1-5: probation days, learning budget, hotel and allowance limits |
| `handbook_chapters` | 34 | 34 chapters/appendices with access tier and PDF page |
| `handbook_sections` | 203 | 203 policy IDs with access tier and PDF page - use as vector-store metadata |
| `holidays` | 32 | 2026 and 2027 holiday lists (lunar dates marked indicative) |
| `leave_applications` | 457 | 457 applications incl. designed test cases (rule breaches, pending, escalated) |
| `leave_balances` | 368 | 2026 balances per employee and type; reconcile exactly to applications |
| `leave_types` | 9 | EL, CL, SL, WD, IL, ML, PL, BL, MRL with the handbook rules |
| `locations` | 12 | 4 hubs, HQ and 8 branches (state drives professional-tax slab) |
| `payroll` | 286 | Sep-Nov 2026 payslips derived from CTC (basic 40%, HRA 50% of basic, PF 12%, PT 200, illustrative TDS) |
| `performance_ratings` | 78 | FY2025-26 ratings with handbook-range increments |
| `pip_cases` | 3 | 3 PIP cases (HR only) |
| `roles` | 4 | 4 roles mapped to access tiers ALL / MGR / HR |
| `salary_bands` | 5 | **HR & Finance only** - min/mid/max CTC per grade (DFS-HRF-28.2) |
| `separations` | 7 | 4 exits + 3 people serving notice, F&F status |
| `training_courses` | 7 | 7 mandatory courses from DFS-LND-11.3 |
| `training_records` | 504 | 2026 completion, including overdue items |
| `users_roles` | 100 | One login mapping per employee (no passwords stored) |

Views: `v_employee_directory` (safe for everyone), `v_headcount_by_department`.

## Access tiers (same as the handbook)
| Tier | Roles | Can see |
|---|---|---|
| ALL | EMPLOYEE | Own rows; directory view; handbook sections tagged ALL |
| MGR | MANAGER (Grade 4+) | Direct reports' leave, training, ratings and expense claims; sections tagged ALL or MGR; **no team payroll** |
| HR | HR_ADMIN, PAYROLL_ADMIN | HR_ADMIN: all people data; PAYROLL_ADMIN: payroll, compensation, salary bands, claims; both read HR-tier sections |

`access_rules` holds the exact role x table scope (`own`, `direct_reports`, `all`, `none`, `directory_columns_only`). Always derive the role and employee id **server-side from the logged-in user** (`users_roles`), never from the chat text. Use `employees.manager_id` to find direct reports. POSH inquiry records are deliberately **not** in the database: the assistant should say they are unavailable.

## Demo personas (local testing only)
| Persona | Employee | Username | Role | Designation | Department | Why useful |
|---|---|---|---|---|---|---|
| Regular employee | DFS1072 - Kavya Gill | `kavya.gill` | EMPLOYEE | Collections Officer | Collections & Recoveries | Own leave, payslips, training; should be blocked from everyone else's data |
| Probationer | DFS1095 - Ramesh Patel | `ramesh.patel` | EMPLOYEE | Relationship Officer | Retail & MSME Lending | EL during probation: rejected / pending cases (DFS-LV-7.2) |
| Manager (largest team) | DFS1006 - Sunitha Pillai | `sunitha.pillai` | MANAGER | Operations Manager | Customer Service & Operations | Sees direct reports' leave and training, not their pay |
| Manager (other team) | DFS1023 - Eshwar Subramanian | `eshwar.subramanian` | MANAGER | Regional Collections Manager | Collections & Recoveries | Cross-team access must be blocked |
| HR administrator | DFS1015 - Sai Joseph | `sai.joseph` | HR_ADMIN | Head – People | People (HR) | HR & Finance Only sections and all people data |
| Payroll administrator | DFS1056 - Mohan Iyer | `mohan.iyer` | PAYROLL_ADMIN | Payroll Lead | Finance | Payroll and compensation, not leave or disciplinary data |
| CEO | DFS1001 - Srinivas Reddy | `srinivas.reddy` | MANAGER | Founder & Chief Executive Officer | Executive Office | Managers-tier policy access; no HR tier |
| On maternity leave | DFS1031 - Ananya Iyer | `ananya.iyer` | EMPLOYEE | Senior Customer Service Associate | Customer Service & Operations | Policy: DFS-LV-7.5 |
| Serving notice | DFS1036 - Anjali Kulkarni | `anjali.kulkarni` | EMPLOYEE | Collections Team Lead | Collections & Recoveries | Policy: DFS-SEP-20.2 |

## Designed test cases already in the data
- **EL during probation:** one rejected and one pending application by employees on probation (DFS-LV-7.2).
- **CL longer than 3 days** (rejected, DFS-LV-7.3), **EL with less than 21 days' notice** (rejected), **EL above balance** (rejected), **CL right after EL** (rejected).
- **Sick leave of 3 days with no certificate** (pending) and a **9-day sick leave** needing a fitness certificate.
- **Pending application with no manager action for 5+ working days**, escalated to the manager's manager (DFS-LV-7.8).
- **Year-end EL** (Dec 22-31): approved and pending requests, useful for "who is on leave next week" (manager scope).
- **Probation:** 8 people on probation, one with an extended probation, one Grade 4 manager on a 180-day probation.
- **Payroll:** 3 payslips On Hold; a few with LOP days; interns on stipend with ESI.
- **Expenses:** 45-day-late claim, missing bill, mini-bar charge, over-limit mileage, a claim above Rs 50,000 routed to the function head.
- **HR-only data:** salary bands, compensation, ratings, PIP, disciplinary actions, separations - to test refusals.
- **Mandatory training:** overdue records for manager-scope compliance questions.

## Handy queries (parameterise with the authenticated employee id)
```sql
-- own leave balance
SELECT leave_type, carried_forward, credited_ytd, used_days, scheduled_days, available_days
FROM leave_balances WHERE employee_id = :me AND leave_year = 2026;

-- manager: pending approvals for direct reports
SELECT a.application_id, e.first_name||' '||e.last_name AS employee, a.leave_type, a.start_date, a.end_date, a.days_requested
FROM leave_applications a JOIN employees e USING(employee_id)
WHERE e.manager_id = :me AND a.application_status = 'Pending';

-- own latest payslip
SELECT * FROM payroll WHERE employee_id = :me ORDER BY pay_period DESC LIMIT 1;

-- policy retrieval filter by tier (use as vector metadata filter)
SELECT policy_id, title, page_start FROM handbook_sections WHERE access_tier IN ('ALL','MGR');
```

## Notes and limits
- `used_days` counts approved leave that ended before 2026-12-07; leave in progress or in the future is in `scheduled_days`.
- Payroll TDS is an illustrative new-regime estimate, not tax advice. LOP deducts monthly gross / days in the attendance month per LOP day.
- Festival dates marked `is_indicative = 1` follow the handbook's "confirmed by HR notice each December" rule.
- Regenerate nothing by hand: run `validate_db.py` after any edit.
