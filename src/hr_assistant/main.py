from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
from hr_assistant.config import settings
from hr_assistant.logging_config import configure_logging
from hr_assistant.database.connection import connect
from hr_assistant.database.repository import HRRepository
from hr_assistant.agents.graph import build_graph
from hr_assistant.security.identity import AuthorizationError
import os

configure_logging()
# Prevent LangChain's implicit default client from tracing outside the
# privacy-filtered request context. The chat route below enables tracing with
# a client that sanitizes every root and child run before serialization.
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"
app=FastAPI(title="Deccan Enterprise HR Assistant",version="0.1.0")
class Login(BaseModel): username: str
class Chat(BaseModel): question: str

def identity(token: str | None, authorization: str | None):
    repo=HRRepository(connect())
    if authorization:
        scheme, _, credential=authorization.partition(" ")
        if scheme.lower()!="bearer" or not credential or not (settings.oidc_issuer and settings.oidc_audience and settings.oidc_jwks_url):
            raise HTTPException(401,"Invalid authentication token")
        try:
            import jwt
            key=jwt.PyJWKClient(settings.oidc_jwks_url).get_signing_key_from_jwt(credential).key
            claims=jwt.decode(credential,key,algorithms=["RS256","ES256"],issuer=settings.oidc_issuer,audience=settings.oidc_audience,options={"require":["exp","iat","sub","iss","aud"]})
            user=repo.identity_by_subject(str(claims["sub"]))
        except Exception as exc:
            raise HTTPException(401,"Invalid authentication token") from exc
        if user is None: raise HTTPException(401,"Authenticated subject is not mapped to an active HR user")
        return user
    if not settings.demo_auth_enabled or not token:
        raise HTTPException(401,"A validated bearer token is required")
    user=repo.identity(token)
    if user is None: raise HTTPException(401,"Unknown demo identity")
    return user
@app.get("/health")
def health(): return {"status":"ok"}
@app.get("/auth/demo/personas")
def demo_personas():
    if not settings.demo_auth_enabled: raise HTTPException(404,"Demo authentication is disabled")
    db=connect()
    try:
        rows=db.execute("SELECT username,role FROM users_roles WHERE is_active=1 ORDER BY role,username").fetchall()
        return {"warning":"DEVELOPMENT DEMO MODE - NOT PRODUCTION AUTHENTICATION","personas":[{"username":r[0],"role":r[1]} for r in rows]}
    finally: db.close()
@app.post("/auth/demo")
def login(body: Login):
    if not settings.demo_auth_enabled: raise HTTPException(404,"Demo authentication is disabled")
    user=HRRepository(connect()).identity(body.username)
    if not user: raise HTTPException(401,"Unknown demo username")
    return {"token":user.username,"warning":"DEVELOPMENT DEMO MODE - NOT PRODUCTION AUTHENTICATION","user":{"username":user.username,"employee_id":user.employee_id,"role":user.role,"access_tier":user.access_tier}}
@app.get("/me")
def me(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)): 
    u=identity(x_demo_user,authorization); return {"username":u.username,"employee_id":u.employee_id,"role":u.role,"access_tier":u.access_tier,"demo_mode":settings.demo_auth_enabled}
@app.get("/profile")
def profile(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization); repo=HRRepository(connect())
    try:
        profile=repo.own_profile(u); repo.audit(u,"profile","allowed"); return profile
    except Exception as e:
        repo.audit(u,"profile","blocked",type(e).__name__); raise HTTPException(403,"Profile access denied") from e

@app.get("/manager/direct-reports")
def manager_direct_reports(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization); repo=HRRepository(connect())
    try:
        records=repo.manager_direct_report_directory(u)
        repo.audit(u,"manager_direct_report_directory","allowed")
        return {"records":records}
    except (AuthorizationError, PermissionError) as e:
        repo.audit(u,"manager_direct_report_directory","blocked",type(e).__name__)
        raise HTTPException(403,"Manager direct-report directory access denied") from e

@app.get("/leave/balances")
def own_leave_balances(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization); repo=HRRepository(connect())
    try:
        records=repo.leave_balances(u,u.employee_id)
        repo.audit(u,"own_leave_balance_page","allowed")
        return {"records":records}
    except (AuthorizationError, PermissionError) as e:
        repo.audit(u,"own_leave_balance_page","blocked",type(e).__name__)
        raise HTTPException(403,"Leave balance access denied") from e

@app.get("/leave/history")
def own_leave_history(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization); repo=HRRepository(connect())
    try:
        records=repo.leave_history(u,u.employee_id)
        repo.audit(u,"own_leave_history_page","allowed")
        return {"records":records}
    except (AuthorizationError, PermissionError) as e:
        repo.audit(u,"own_leave_history_page","blocked",type(e).__name__)
        raise HTTPException(403,"Leave history access denied") from e

@app.get("/payslip")
def own_payslip(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization); repo=HRRepository(connect())
    try:
        record=repo.latest_payslip(u,u.employee_id)
        repo.audit(u,"own_payslip_page","allowed" if record else "refused")
        return {"record":record}
    except (AuthorizationError, PermissionError) as e:
        repo.audit(u,"own_payslip_page","blocked",type(e).__name__)
        raise HTTPException(403,"Payslip access denied") from e

@app.get("/handbook/catalog")
def handbook_catalog(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization); db=connect()
    try:
        from hr_assistant.security.authorization import Authorizer
        repo=HRRepository(db)
        tiers=Authorizer(db).handbook_tiers(u)
        if not tiers:
            repo.audit(u,"handbook_catalog","refused","no authorized handbook tiers")
            raise HTTPException(403,"Handbook access denied")
        marks=','.join('?' for _ in tiers); values=tuple(sorted(tiers))
        rows=db.execute(
            "SELECT c.chapter_no,c.title AS chapter_title,s.section_no,s.policy_id,"
            "s.title AS section_title,s.page_start AS printed_page_number "
            "FROM handbook_chapters c JOIN handbook_sections s ON s.chapter_no=c.chapter_no "
            f"WHERE c.access_tier IN ({marks}) AND s.access_tier IN ({marks}) "
            "ORDER BY c.chapter_no,s.section_no,s.policy_id",
            (*values,*values),
        ).fetchall()
        repo.audit(u,"handbook_catalog","allowed","authorized tier-filtered catalog")
        return {"title":"Deccan Financial Services Employee Handbook","version":"7.0","sections":[dict(row) for row in rows]}
    finally:
        db.close()

@app.get("/handbook/search")
def handbook_search(q: str="", policy_id: str|None=None, x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization)
    repo=HRRepository(connect())
    try:
        from hr_assistant.rag.retriever import search, lookup_policy
        results=lookup_policy(policy_id,u) if policy_id else search(q.strip(),u) if q.strip() else []
        repo.audit(u,"handbook_page_search","allowed" if results else "refused","authorized tier-filtered retrieval")
        return {"results":results}
    except Exception as e:
        repo.audit(u,"handbook_page_search","blocked",type(e).__name__)
        raise HTTPException(503,"Authorized handbook retrieval is unavailable") from e
@app.post("/chat")
def chat(body: Chat,x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization)
    if not settings.openai_api_key: raise HTTPException(503,"Set OPENAI_API_KEY to enable chat generation")
    try:
        from hr_assistant.tracing_privacy import invoke_with_privacy_tracing

        result=invoke_with_privacy_tracing(
            build_graph(u),
            {"question":body.question,"identity":u},
            u,
            enabled=settings.langchain_tracing_v2,
            api_key=settings.langchain_api_key,
            project_name=settings.langchain_project,
        )
    except Exception as e: raise HTTPException(503,"Assistant workflow unavailable; configure dependencies and ingest handbook") from e
    return {"answer":result.get("answer",""),"sources":result.get("sources",[]),"category":result.get("category")}
@app.get("/ingestion/status")
def ingestion_status(x_demo_user: str|None=Header(default=None), authorization: str|None=Header(default=None)):
    u=identity(x_demo_user,authorization)
    return {"vectorstore_exists":__import__('pathlib').Path(settings.vectorstore_path).exists(),"pdf_exists":__import__('pathlib').Path(settings.handbook_pdf_path).exists(),"role":u.role}
