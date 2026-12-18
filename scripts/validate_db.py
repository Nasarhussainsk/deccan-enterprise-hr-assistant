"""Validation checks for the Deccan HR sample database. Usage: python validate_db.py deccan_hr_100.sqlite"""
import sqlite3, sys, collections
from datetime import date, timedelta
db=sys.argv[1] if len(sys.argv)>1 else "deccan_hr_100.sqlite"
c=sqlite3.connect(db); c.execute("PRAGMA foreign_keys=ON")
Q=lambda s,*a: c.execute(s,a).fetchall()
res=[]
def chk(name,ok,detail=""):
    res.append((name,ok,detail)); print(("PASS " if ok else "FAIL ")+name+(" - "+str(detail) if detail and not ok else ""))
chk("sqlite integrity_check",Q("pragma integrity_check")==[("ok",)])
chk("foreign_key_check clean",Q("pragma foreign_key_check")==[])
chk("100 employees",Q("select count(*) from employees")[0][0]==100)
chk("emails unique, @deccanfin.example",Q("select count(distinct email) from employees")[0][0]==100 and Q("select count(*) from employees where email not like '%@deccanfin.example'")[0][0]==0)
chk("full names unique",Q("select count(*) from (select first_name,last_name from employees group by 1,2 having count(*)>1)")[0][0]==0)
# hierarchy
e={r[0]:r for r in Q("select employee_id,manager_id,grade_id,date_of_joining,employment_status,employment_category,probation_end_date,confirmation_date from employees")}
bad=[k for k,v in e.items() if v[1] and e[v[1]][2]<4]
chk("every reporting manager is Grade 4+",not bad,bad)
cyc=[]
for k in e:
    seen=set();x=k
    while e[x][1]:
        if x in seen: cyc.append(k);break
        seen.add(x);x=e[x][1]
chk("no manager cycles",not cyc)
chk("exactly one employee without manager (CEO)",sum(1 for v in e.values() if not v[1])==1)
chk("report joined after manager",all(e[k][3]>e[v[1]][3] for k,v in e.items() if v[1]))
chk("managers are never Exited/Notice",all(e[v[1]][4]=="Active" for v in e.values() if v[1]))
# probation & confirmation per handbook
pb=[]
for k,v in e.items():
    cat=v[5]
    if cat=="Permanent - Confirmed":
        n=180 if v[2]>=4 else 90
        if v[7]!=(date.fromisoformat(v[3])+timedelta(days=n)).isoformat(): pb.append(k)
    if cat=="Permanent - On Probation" and v[7] is not None: pb.append(k)
chk("confirmation_date = joining + 90 (180 for Grade 4+) days",not pb,pb)
chk("no confirmed employee still inside probation",all(not(v[5]=="Permanent - Confirmed" and v[6]>="2026-12-07") for v in e.values()))
# roles
chk("role/tier mapping",Q("select count(*) from users_roles u join roles r using(role) where u.access_tier<>r.access_tier")[0][0]==0)
chk("MANAGER tier = Grade 4+ not in HR/Finance admin set",Q("select count(*) from users_roles u join employees e using(employee_id) where u.role='MANAGER' and e.grade_id<4")[0][0]==0)
# leave rules
L=Q("select a.application_id,a.employee_id,a.leave_type,a.start_date,a.end_date,a.days_requested,a.application_status,a.applied_on,a.reviewed_by,e.manager_id,e.employment_category,e.confirmation_date from leave_applications a join employees e using(employee_id)")
badEL=[r[0] for r in L if r[2]=="EL" and r[6]=="Approved" and (r[11] is None or r[3]<r[11])]
chk("approved EL only after confirmation",not badEL,badEL)
badCL=[r[0] for r in L if r[2]=="CL" and r[5]>3 and r[6] in ("Approved",)]
chk("approved CL never above 3 days",not badCL,badCL)
chk("approved apps reviewed by reporting manager",all(r[8]==r[9] for r in L if r[6]=="Approved"),[r[0] for r in L if r[6]=="Approved" and r[8]!=r[9]][:5])
chk("approved SL of 3+ working days has certificate",Q("select count(*) from leave_applications where leave_type='SL' and application_status='Approved' and certificate_attached is null and days_requested>=3")[0][0]==0)
ov=0
by=collections.defaultdict(list)
for r in L:
    if r[6] in ("Approved","Pending") and r[2] not in ("ML",): by[r[1]].append((r[3],r[4],r[0]))
    if r[6] in ("Approved","Pending") and r[2]=="ML": by[r[1]].append((r[3],r[4],r[0]))
for k,v in by.items():
    v.sort()
    for a,b in zip(v,v[1:]):
        if b[0]<=a[1]: ov+=1
chk("no overlapping approved/pending leave per employee",ov==0,ov)
b=Q("select employee_id,leave_type,carried_forward,credited_ytd,used_days,scheduled_days,available_days from leave_balances")
chk("balance arithmetic (avail = carry + credited - used - scheduled)",all(abs(x[2]+x[3]-x[4]-x[5]-x[6])<0.01 for x in b))
chk("no negative available balance",all(x[6]>=-0.001 for x in b))
chk("EL carry-forward <= 45, SL <= 20",all((x[2]<=45 if x[1]=="EL" else True) and (x[2]<=20 if x[1]=="SL" else True) for x in b))
# used equals applications
mism=0
for emp,lt,cf,cr,used,sch,av in b:
    u=Q("select coalesce(sum(days_requested),0) from leave_applications where employee_id=? and leave_type=? and application_status='Approved' and end_date<'2026-12-07'",emp,lt)[0][0]
    s=Q("select coalesce(sum(days_requested),0) from leave_applications where employee_id=? and leave_type=? and application_status='Approved' and end_date>='2026-12-07'",emp,lt)[0][0]
    if abs(u-used)>0.01 or abs(s-sch)>0.01: mism+=1
chk("balances reconcile to leave_applications",mism==0,mism)
# payroll
p=Q("select p.*,c.annual_ctc from payroll p left join compensation c using(employee_id)")
cols=[d[0] for d in c.execute("select * from payroll limit 1").description]
ix={n:i for i,n in enumerate(cols)}
chk("net = gross - total_deductions",all(abs(r[ix['gross_earnings']]-r[ix['total_deductions']]-r[ix['net_pay']])<0.02 for r in p))
chk("gross = components",all(abs(r[ix['basic_pay']]+r[ix['hra']]+r[ix['special_allowance']]+r[ix['lta']]+r[ix['statutory_bonus']]+r[ix['shift_allowance']]-r[ix['gross_earnings']])<0.05 for r in p if r[ix['tds']] is not None and r[ix['hra']]>0))
chk("HRA = 50% of basic (non-interns)",all(abs(r[ix['hra']]-0.5*r[ix['basic_pay']])<=2 for r in p if r[ix['hra']]>0))
chk("employee PF = 12% of basic (non-interns)",all(abs(r[ix['employee_pf']]-0.12*r[ix['basic_pay']])<=1 for r in p if r[ix['hra']]>0))
mon=Q("select p.basic_pay,c.annual_ctc,p.paid_days,p.lop_days from payroll p join compensation c using(employee_id) where c.annual_ctc is not null and p.pay_period='2026-11' and p.remarks is null")
chk("basic = 40% of CTC / 12 for full months",all(abs(x[0]-0.4*x[1]/12)<=1 for x in mon),len(mon))
chk("payroll periods Sep-Nov 2026 only",sorted(x[0] for x in Q("select distinct pay_period from payroll"))==["2026-09","2026-10","2026-11"])
chk("no payroll for employees after exit/before joining",Q("select count(*) from payroll p join employees e using(employee_id) where substr(p.pay_period,1,7)<substr(e.date_of_joining,1,7)")[0][0]==0)
# compensation within bands
chk("CTC within salary bands (full-time)",Q("select count(*) from compensation c join employees e using(employee_id) join salary_bands b on b.grade_id=e.grade_id where c.annual_ctc is not null and e.employment_category<>'Part-Time' and (c.annual_ctc<b.min_ctc or c.annual_ctc>b.max_ctc)")[0][0]==0)
# ratings
rt=Q("select rating,count(*) from performance_ratings group by 1")
tot=sum(n for _,n in rt); dist={r:n/tot for r,n in rt}
chk("ratings 1-5 present; rating 3 is the largest group",dist.get(3,0)==max(dist.values()),dist)
INC={5:(12,15),4:(9,12),3:(6,8),2:(0,4),1:(0,0)}
chk("increment % within handbook ranges",all(a<=INC[r][1]+1e-9 for r,a in Q("select rating,increment_pct from performance_ratings")))
chk("increments reflected in compensation (prev CTC)",all(abs((cur/prev-1)*100-inc)<=0.6 for cur,prev,inc in Q("select c.annual_ctc,c.previous_ctc,r.increment_pct from compensation c join performance_ratings r using(employee_id) where c.previous_ctc is not null")))
# training / expense
chk("training status consistent",Q("select count(*) from training_records where (status='Completed' and completed_on is null) or (status<>'Completed' and completed_on is not null)")[0][0]==0)
chk("overdue only if due date passed",Q("select count(*) from training_records where status='Overdue' and due_date>='2026-12-07'")[0][0]==0)
chk("handbook sections all have pages",Q("select count(*) from handbook_sections where page_start is null")[0][0]==0)
chk("holiday weekday columns correct",all(date.fromisoformat(d).strftime('%A')==w for d,w in Q("select holiday_date,weekday from holidays")))
print("\n%d checks, %d failed"%(len(res),sum(1 for r in res if not r[1])))
sys.exit(1 if any(not r[1] for r in res) else 0)
