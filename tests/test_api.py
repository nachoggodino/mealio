import pytest
from datetime import date
import app.db as database
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"madrid_today",lambda:date(2026,12,4))
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"test.sqlite3"))
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN",raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID",raising=False)
    with TestClient(app) as c:
        yield c

def dish(c,name,slot="any"):
    response=c.post("/api/dishes",json={"name":name,"default_slot":slot,"ingredients":[{"name":"Pollo","needs_defrost":True}]})
    assert response.status_code==201
    return response.json()["id"]

def test_crud(client):
    id=dish(client,"Arroz")
    assert client.get("/api/dishes").json()[0]["ingredients"][0]["needs_defrost"] is True
    assert client.put(f"/api/dishes/{id}",json={"name":"Viaje","kind":"event"}).json()["ingredients"]==[]
    assert client.delete(f"/api/dishes/{id}").status_code==204
    assert client.get("/api/dishes").json()==[]

def test_swap_and_restrict_delete(client):
    a,b=dish(client,"A"),dish(client,"B")
    for slot,id in [("lunch",a),("dinner",b)]:
        assert client.put(f"/api/menu/2026-12-07/{slot}",json={"dish_id":id}).status_code==200
    assert client.delete(f"/api/dishes/{a}").status_code==409
    source={"date":"2026-12-07","slot":"lunch"}
    target={"date":"2026-12-07","slot":"dinner"}
    assert client.post("/api/menu/swap",json={"source":source,"target":target}).status_code==200
    rows=client.get("/api/menu?from=2026-12-07&to=2026-12-07").json()
    assert {r["slot"]:r["dish_id"] for r in rows}=={"lunch":b,"dinner":a}
    assert client.post("/api/menu/swap",json={"source":source,"target":{"date":"2026-12-08","slot":"lunch"}}).status_code==200
    assert len(client.get("/api/menu?from=2026-12-07&to=2026-12-07").json())==1

def test_preview_apply_fill_and_overwrite(client):
    a,b=dish(client,"A","lunch"),dish(client,"B","dinner")
    ids=[a,b]*7
    plan=client.post("/api/plans",json={"name":"Semana","kind":"week","dish_ids":ids})
    assert plan.status_code==201
    url=f"/api/plans/{plan.json()['id']}/apply"
    start="2026-12-07"
    preview=client.post("/api/plans/generate",json={"start":start,"kind":"week","dish_ids":ids}).json()["items"]
    query="/api/menu?from=2026-12-07&to=2026-12-13"
    assert client.get(query).json()==[]
    assert client.put(f"/api/menu/{start}/lunch",json={"dish_id":b}).status_code==200
    body={"start":start,"mode":"fill","items":preview}
    assert client.post(url,json=body).json()["applied"]==13
    assert client.post(url,json=body).json()["applied"]==0
    assert client.post(url,json=body|{"mode":"overwrite"}).json()["applied"]==14
    assert sorted(client.get(query).json(),key=lambda i:(i["date"],i["slot"]))==sorted(preview,key=lambda i:(i["date"],i["slot"]))
    assert client.post(url,json=body|{"items":preview[:-1]}).status_code==422

def test_routes_and_health(client):
    assert client.get("/health").json()=={"status":"ok"}
    for url in ["/","/3semanas","/semana/2026-W49","/dia/2026-12-07"]:
        assert "Mealio" in client.get(url).text
    assert client.get("/api/menu?from=2026-12-08&to=2026-12-07").status_code==422
    assert set(client.get("/api/today").json())=={"today","tomorrow"}
