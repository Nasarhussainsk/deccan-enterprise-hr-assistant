from fastapi.testclient import TestClient
from hr_assistant.main import app

client=TestClient(app)
def test_health_is_available():
    assert client.get('/health').json()=={'status':'ok'}
def test_demo_login_resolves_database_role():
    response=client.post('/auth/demo',json={'username':'kavya.gill'})
    assert response.status_code==200
    assert response.json()['user']['role']=='EMPLOYEE'
    assert response.json()['user']['employee_id']=='DFS1072'
def test_unknown_demo_user_rejected():
    assert client.post('/auth/demo',json={'username':'no.such.user'}).status_code==401
def test_client_cannot_supply_role_or_employee_id():
    response=client.post('/auth/demo',json={'username':'kavya.gill','role':'HR_ADMIN','employee_id':'DFS1015'})
    assert response.status_code==200
    assert response.json()['user']['role']=='EMPLOYEE'
    assert response.json()['user']['employee_id']=='DFS1072'
def test_demo_personas_are_from_users_roles():
    response=client.get('/auth/demo/personas')
    assert response.status_code==200
    assert {'username':'kavya.gill','role':'EMPLOYEE'} in response.json()['personas']
    assert {'username':'mohan.iyer','role':'PAYROLL_ADMIN'} in response.json()['personas']
from hr_assistant.main import app
from hr_assistant.config import settings
from fastapi.testclient import TestClient

client=TestClient(app)
def test_bearer_subject_maps_server_side_to_role(monkeypatch):
    import jwt
    user_row=client.post('/auth/demo',json={'username':'kavya.gill'}).json()['user']
    db_subject=''
    from hr_assistant.database.connection import connect
    from hr_assistant.database.repository import HRRepository
    db=connect(); mapped=HRRepository(db).identity('kavya.gill'); db.close()
    class Key: key='test-public-key'
    class Jwks:
        def __init__(self,url): assert url=='https://issuer.example/jwks'
        def get_signing_key_from_jwt(self,token): assert token=='signed-token'; return Key()
    monkeypatch.setattr(jwt,'PyJWKClient',Jwks)
    monkeypatch.setattr(jwt,'decode',lambda *args,**kwargs:{'sub':mapped.user_id,'iss':'https://issuer.example','aud':'hr-api','exp':9999999999,'iat':1})
    monkeypatch.setattr(settings,'oidc_issuer','https://issuer.example')
    monkeypatch.setattr(settings,'oidc_audience','hr-api')
    monkeypatch.setattr(settings,'oidc_jwks_url','https://issuer.example/jwks')
    response=client.get('/me',headers={'Authorization':'Bearer signed-token'})
    assert response.status_code==200
    assert response.json()['role']=='EMPLOYEE'
    assert response.json()['employee_id']==user_row['employee_id']

def test_bearer_subject_must_map_to_active_database_user(monkeypatch):
    import jwt
    class Key: key='test-public-key'
    class Jwks:
        def __init__(self,url): pass
        def get_signing_key_from_jwt(self,token): return Key()
    monkeypatch.setattr(jwt,'PyJWKClient',Jwks)
    monkeypatch.setattr(jwt,'decode',lambda *args,**kwargs:{'sub':'unknown-subject','exp':9999999999,'iat':1})
    monkeypatch.setattr(settings,'oidc_issuer','issuer')
    monkeypatch.setattr(settings,'oidc_audience','audience')
    monkeypatch.setattr(settings,'oidc_jwks_url','https://issuer.example/jwks')
    response=client.get('/me',headers={'Authorization':'Bearer signed-token'})
    assert response.status_code==401
