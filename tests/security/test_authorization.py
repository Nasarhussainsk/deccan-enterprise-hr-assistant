import sqlite3, shutil, tempfile
from pathlib import Path
import pytest
from hr_assistant.database.repository import HRRepository
from hr_assistant.security.authorization import Authorizer
from hr_assistant.security.identity import Identity, AuthorizationError

@pytest.fixture
def db():
    path=Path(tempfile.mktemp(suffix='.sqlite')); shutil.copy('data/database/deccan_hr.sqlite',path)
    c=sqlite3.connect(path); c.row_factory=sqlite3.Row
    yield c
    c.close(); path.unlink(missing_ok=True)

def user(db, username):
    row=db.execute('select user_id,username,employee_id,role,access_tier from users_roles where username=?',(username,)).fetchone()
    return Identity(**dict(row))

def test_employee_cannot_access_other_payslip(db):
    repo=HRRepository(db); employee=user(db,'kavya.gill')
    other=db.execute("select employee_id from employees where employee_id<>? limit 1",(employee.employee_id,)).fetchone()[0]
    with pytest.raises(AuthorizationError): repo.latest_payslip(employee,other)

def test_employee_is_limited_to_all_handbook_tier(db):
    auth=Authorizer(db); assert auth.handbook_tiers(user(db,'kavya.gill'))=={'ALL'}

def test_manager_direct_reports_come_from_manager_id(db):
    auth=Authorizer(db); manager=user(db,'sunitha.pillai')
    report=db.execute('select employee_id from employees where manager_id=? limit 1',(manager.employee_id,)).fetchone()
    assert report is not None
    auth.require(manager,'leave_applications',report[0])
    outsider=db.execute('select employee_id from employees where manager_id is not null and manager_id<>? limit 1',(manager.employee_id,)).fetchone()[0]
    with pytest.raises(AuthorizationError): auth.require(manager,'leave_applications',outsider)

def test_payroll_admin_cannot_read_leave_applications(db):
    auth=Authorizer(db); payroll_admin=user(db,'mohan.iyer')
    with pytest.raises(AuthorizationError): auth.require(payroll_admin,'leave_applications',payroll_admin.employee_id)

def test_unknown_role_fails_closed(db):
    auth=Authorizer(db); unknown=Identity('u','x','DFS9999','NOT_A_ROLE','ALL')
    assert auth.handbook_tiers(unknown)==set()
from hr_assistant.database.repository import HRRepository
from hr_assistant.database.connection import connect
from hr_assistant.security.identity import AuthorizationError
import pytest

def test_manager_cannot_read_direct_report_payroll():
    db=connect(); repo=HRRepository(db)
    manager=repo.identity('sunitha.pillai')
    report=db.execute('select employee_id from employees where manager_id=? limit 1',(manager.employee_id,)).fetchone()[0]
    with pytest.raises(AuthorizationError): repo.latest_payslip(manager,report)
    db.close()

def test_employee_cannot_read_other_employee_leave_history():
    db=connect(); repo=HRRepository(db)
    employee=repo.identity('kavya.gill')
    other=db.execute('select employee_id from employees where employee_id<>? limit 1',(employee.employee_id,)).fetchone()[0]
    with pytest.raises(AuthorizationError): repo.leave_history(employee,other)
    db.close()
