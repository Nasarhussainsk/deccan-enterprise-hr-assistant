# Database schema summary

Source: `data/database/deccan_hr.sqlite`, a working copy of supplied `deccan_hr_100.sqlite`. Generated directly from `sqlite_master` and PRAGMA inspection.

## Objects and columns

### `access_rules` (table)

- `rule_id` INTEGER PRIMARY KEY
- `role` TEXT NOT NULL
- `table_name` TEXT NOT NULL
- `scope` TEXT NOT NULL
- `allowed_columns` TEXT
- `notes` TEXT

Foreign keys: role -> roles.role

### `audit_log` (table)

- `log_id` INTEGER PRIMARY KEY
- `event_time` TEXT NOT NULL
- `user_id` TEXT
- `role` TEXT
- `implementation` TEXT
- `question` TEXT
- `tool_called` TEXT
- `decision` TEXT
- `reason` TEXT

Foreign keys: none

### `compensation` (table)

- `employee_id` TEXT PRIMARY KEY
- `annual_ctc` INTEGER
- `monthly_stipend` INTEGER
- `previous_ctc` INTEGER
- `effective_from` TEXT NOT NULL
- `notes` TEXT

Foreign keys: employee_id -> employees.employee_id

### `departments` (table)

- `department_id` INTEGER PRIMARY KEY
- `department_name` TEXT NOT NULL
- `function_head_id` TEXT
- `description` TEXT

Foreign keys: none

### `disciplinary_actions` (table)

- `case_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `category` TEXT NOT NULL
- `action` TEXT NOT NULL
- `issued_on` TEXT NOT NULL
- `record_retained_until` TEXT
- `status` TEXT NOT NULL

Foreign keys: employee_id -> employees.employee_id

### `employees` (table)

- `employee_id` TEXT PRIMARY KEY
- `first_name` TEXT NOT NULL
- `last_name` TEXT NOT NULL
- `gender` TEXT NOT NULL
- `email` TEXT NOT NULL
- `work_phone` TEXT
- `department_id` INTEGER NOT NULL
- `designation` TEXT NOT NULL
- `grade_id` INTEGER NOT NULL
- `manager_id` TEXT
- `location_id` INTEGER NOT NULL
- `date_of_joining` TEXT NOT NULL
- `employment_category` TEXT NOT NULL
- `employment_status` TEXT NOT NULL
- `work_model` TEXT NOT NULL
- `shift` TEXT NOT NULL
- `weekly_hours` INTEGER NOT NULL
- `probation_end_date` TEXT
- `probation_extended` INTEGER NOT NULL
- `confirmation_date` TEXT
- `contract_end_date` TEXT

Foreign keys: location_id -> locations.location_id, manager_id -> employees.employee_id, grade_id -> grades.grade_id, department_id -> departments.department_id

### `expense_claims` (table)

- `claim_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `claim_type` TEXT NOT NULL
- `expense_date` TEXT NOT NULL
- `submitted_on` TEXT NOT NULL
- `amount` REAL NOT NULL
- `quantity_km` REAL
- `bills_attached` INTEGER
- `status` TEXT NOT NULL
- `approver_id` TEXT
- `decision_comment` TEXT

Foreign keys: approver_id -> employees.employee_id, employee_id -> employees.employee_id

### `grades` (table)

- `grade_id` INTEGER PRIMARY KEY
- `grade_name` TEXT NOT NULL
- `typical_titles` TEXT
- `probation_days` INTEGER NOT NULL
- `annual_learning_budget` INTEGER NOT NULL
- `hotel_limit_per_night_metro` INTEGER NOT NULL
- `daily_allowance_metro` INTEGER NOT NULL

Foreign keys: none

### `handbook_chapters` (table)

- `chapter_no` TEXT PRIMARY KEY
- `series_code` TEXT NOT NULL
- `title` TEXT NOT NULL
- `access_tier` TEXT NOT NULL
- `page_start` INTEGER

Foreign keys: none

### `handbook_sections` (table)

- `policy_id` TEXT PRIMARY KEY
- `chapter_no` TEXT NOT NULL
- `section_no` TEXT NOT NULL
- `title` TEXT NOT NULL
- `access_tier` TEXT NOT NULL
- `page_start` INTEGER

Foreign keys: chapter_no -> handbook_chapters.chapter_no

### `holidays` (table)

- `holiday_id` INTEGER PRIMARY KEY
- `holiday_year` INTEGER NOT NULL
- `holiday_name` TEXT NOT NULL
- `holiday_date` TEXT NOT NULL
- `weekday` TEXT NOT NULL
- `holiday_type` TEXT NOT NULL
- `is_indicative` INTEGER NOT NULL

Foreign keys: none

### `leave_applications` (table)

- `application_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `leave_type` TEXT NOT NULL
- `start_date` TEXT NOT NULL
- `end_date` TEXT NOT NULL
- `days_requested` REAL NOT NULL
- `reason` TEXT
- `application_status` TEXT NOT NULL
- `applied_on` TEXT NOT NULL
- `reviewed_by` TEXT
- `reviewed_on` TEXT
- `escalated_to` TEXT
- `reviewer_comment` TEXT
- `certificate_attached` INTEGER
- `cover_employee_id` TEXT

Foreign keys: cover_employee_id -> employees.employee_id, escalated_to -> employees.employee_id, reviewed_by -> employees.employee_id, leave_type -> leave_types.leave_type, employee_id -> employees.employee_id

### `leave_balances` (table)

- `balance_id` INTEGER PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `leave_year` INTEGER NOT NULL
- `leave_type` TEXT NOT NULL
- `carried_forward` REAL NOT NULL
- `credited_ytd` REAL NOT NULL
- `used_days` REAL NOT NULL
- `scheduled_days` REAL NOT NULL
- `pending_days` REAL NOT NULL
- `available_days` REAL NOT NULL
- `can_avail` INTEGER NOT NULL
- `as_of_date` TEXT NOT NULL

Foreign keys: leave_type -> leave_types.leave_type, employee_id -> employees.employee_id

### `leave_types` (table)

- `leave_type` TEXT PRIMARY KEY
- `leave_name` TEXT NOT NULL
- `annual_entitlement` REAL
- `accrual` TEXT
- `carry_forward_cap` REAL
- `encashable` INTEGER NOT NULL
- `rules` TEXT
- `policy_id` TEXT

Foreign keys: none

### `locations` (table)

- `location_id` INTEGER PRIMARY KEY
- `location_name` TEXT NOT NULL
- `location_type` TEXT NOT NULL
- `city` TEXT NOT NULL
- `state` TEXT NOT NULL

Foreign keys: none

### `payroll` (table)

- `payroll_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `pay_period` TEXT NOT NULL
- `paid_days` REAL NOT NULL
- `lop_days` REAL NOT NULL
- `basic_pay` REAL NOT NULL
- `hra` REAL NOT NULL
- `special_allowance` REAL NOT NULL
- `lta` REAL NOT NULL
- `statutory_bonus` REAL NOT NULL
- `shift_allowance` REAL NOT NULL
- `gross_earnings` REAL NOT NULL
- `employee_pf` REAL NOT NULL
- `professional_tax` REAL NOT NULL
- `employee_esi` REAL NOT NULL
- `tds` REAL NOT NULL
- `lop_deduction` REAL NOT NULL
- `total_deductions` REAL NOT NULL
- `net_pay` REAL NOT NULL
- `payment_status` TEXT NOT NULL
- `payment_date` TEXT
- `remarks` TEXT

Foreign keys: employee_id -> employees.employee_id

### `performance_ratings` (table)

- `rating_id` INTEGER PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `cycle` TEXT NOT NULL
- `rating` INTEGER NOT NULL
- `rating_label` TEXT NOT NULL
- `goal_delivery_score` REAL
- `values_conduct_score` REAL
- `rated_by` TEXT
- `rated_on` TEXT
- `increment_pct` REAL
- `promoted` INTEGER NOT NULL

Foreign keys: rated_by -> employees.employee_id, employee_id -> employees.employee_id

### `pip_cases` (table)

- `pip_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `start_date` TEXT NOT NULL
- `planned_end_date` TEXT NOT NULL
- `status` TEXT NOT NULL
- `manager_id` TEXT

Foreign keys: manager_id -> employees.employee_id, employee_id -> employees.employee_id

### `roles` (table)

- `role` TEXT PRIMARY KEY
- `access_tier` TEXT NOT NULL
- `description` TEXT

Foreign keys: none

### `salary_bands` (table)

- `grade_id` INTEGER PRIMARY KEY
- `min_ctc` INTEGER NOT NULL
- `mid_ctc` INTEGER NOT NULL
- `max_ctc` INTEGER NOT NULL

Foreign keys: grade_id -> grades.grade_id

### `separations` (table)

- `separation_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `separation_type` TEXT NOT NULL
- `resignation_date` TEXT
- `notice_days` INTEGER
- `last_working_day` TEXT NOT NULL
- `fnf_status` TEXT NOT NULL
- `fnf_due_date` TEXT
- `exit_interview_done` INTEGER

Foreign keys: employee_id -> employees.employee_id

### `training_courses` (table)

- `course_code` TEXT PRIMARY KEY
- `course_name` TEXT NOT NULL
- `frequency` TEXT
- `applies_to` TEXT
- `policy_id` TEXT

Foreign keys: none

### `training_records` (table)

- `record_id` INTEGER PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `course_code` TEXT NOT NULL
- `cycle` TEXT NOT NULL
- `due_date` TEXT NOT NULL
- `completed_on` TEXT
- `status` TEXT NOT NULL

Foreign keys: course_code -> training_courses.course_code, employee_id -> employees.employee_id

### `users_roles` (table)

- `user_id` TEXT PRIMARY KEY
- `employee_id` TEXT NOT NULL
- `username` TEXT NOT NULL
- `role` TEXT NOT NULL
- `access_tier` TEXT NOT NULL
- `is_active` INTEGER NOT NULL

Foreign keys: role -> roles.role, employee_id -> employees.employee_id

### `v_employee_directory` (view)

View definition:

```sql
CREATE VIEW v_employee_directory AS
SELECT e.employee_id, e.first_name || ' ' || e.last_name AS full_name, e.email, d.department_name,
       e.designation, l.location_name, m.first_name || ' ' || m.last_name AS manager_name
FROM employees e JOIN departments d USING(department_id) JOIN locations l USING(location_id)
LEFT JOIN employees m ON m.employee_id = e.manager_id
WHERE e.employment_status <> 'Exited'
```

### `v_headcount_by_department` (view)

View definition:

```sql
CREATE VIEW v_headcount_by_department AS
SELECT d.department_name, COUNT(*) AS headcount
FROM employees e JOIN departments d USING(department_id)
WHERE e.employment_status <> 'Exited' GROUP BY d.department_name
```

## Row counts

- `access_rules`: 56 rows
- `audit_log`: 0 rows
- `compensation`: 100 rows
- `departments`: 13 rows
- `disciplinary_actions`: 5 rows
- `employees`: 100 rows
- `expense_claims`: 51 rows
- `grades`: 5 rows
- `handbook_chapters`: 34 rows
- `handbook_sections`: 203 rows
- `holidays`: 32 rows
- `leave_applications`: 457 rows
- `leave_balances`: 368 rows
- `leave_types`: 9 rows
- `locations`: 12 rows
- `payroll`: 286 rows
- `performance_ratings`: 78 rows
- `pip_cases`: 3 rows
- `roles`: 4 rows
- `salary_bands`: 5 rows
- `separations`: 7 rows
- `training_courses`: 7 rows
- `training_records`: 504 rows
- `users_roles`: 100 rows

## Constraints and indexes

- `ix_emp_dept`: `CREATE INDEX ix_emp_dept ON employees(department_id)`
- `ix_emp_mgr`: `CREATE INDEX ix_emp_mgr ON employees(manager_id)`
- `ix_leave_app_emp`: `CREATE INDEX ix_leave_app_emp ON leave_applications(employee_id, start_date)`
- `ix_leave_app_status`: `CREATE INDEX ix_leave_app_status ON leave_applications(application_status)`
- `ix_payroll_emp`: `CREATE INDEX ix_payroll_emp ON payroll(employee_id, pay_period)`
- `ix_sections_chapter`: `CREATE INDEX ix_sections_chapter ON handbook_sections(chapter_no)`
- `ix_training_emp`: `CREATE INDEX ix_training_emp ON training_records(employee_id)`

Table DDL, including CHECK constraints, is in `data/source/schema.sql`; referential integrity validated clean.

## Role mappings

- `EMPLOYEE` / `ALL`: 70 users
- `HR_ADMIN` / `HR`: 3 users
- `MANAGER` / `MGR`: 24 users
- `PAYROLL_ADMIN` / `HR`: 3 users

## Data counts

- `employees`: 100
- `leave_applications`: 457
- `leave_balances`: 368
- `payroll`: 286
- `training_records`: 504
- `handbook_chapters`: 34
- `handbook_sections`: 203
- `access_rules`: 56
