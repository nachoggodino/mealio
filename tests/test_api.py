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

def test_partial_plan_arbitrary_date_overwrite_and_retention(client):
    a=dish(client,"A","lunch")
    assert client.put("/api/menu/2027-06-05/lunch",json={"dish_id":a}).status_code==422
    assert client.put("/api/menu/2026-06-03/lunch",json={"dish_id":a}).status_code==422
    assert client.put("/api/menu/2026-12-09/dinner",json={"dish_id":a}).status_code==200
    p=client.post("/api/plans",json={"name":"Parcial","kind":"week","dish_ids":[a]}).json()
    preview=client.post("/api/plans/generate",json={"start":"2026-12-09","kind":"week","dish_ids":[a]})
    assert preview.status_code==200
    items=preview.json()["items"]
    assert len(items)==1
    assert client.post(f"/api/plans/{p['id']}/apply",json={"start":"2026-12-09","mode":"overwrite","items":items}).status_code==200
    assert client.get("/api/menu?from=2026-12-09&to=2026-12-15").json()==items

def test_retention_prunes_existing_records(client):
    from app.db import connect
    a=dish(client,"A")
    with connect(True) as db:
        db.execute("INSERT INTO menu(date,slot,dish_id) VALUES ('2025-01-01','lunch',?)",(a,))
        db.execute("INSERT INTO menu(date,slot,dish_id) VALUES ('2028-01-01','lunch',?)",(a,))
    assert client.get("/api/menu?from=2025-01-01&to=2025-01-01").json()==[]
    with connect() as db: assert db.execute("SELECT count(*) FROM menu").fetchone()[0]==0

def test_archive_keeps_history_and_excludes_new_assignments(client):
    a,b=dish(client,"A"),dish(client,"B")
    plan=client.post("/api/plans",json={"name":"Test","kind":"week","dish_ids":[a,b]}).json()
    assert client.put("/api/menu/2026-12-07/lunch",json={"dish_id":a}).status_code==200
    assert client.patch(f"/api/dishes/{a}/archive",json={"archived":True}).json()["archived"] is True
    assert client.get("/api/dishes").json()[-1]["id"]==a
    assert client.get("/api/menu?from=2026-12-07&to=2026-12-07").json()[0]["dish_id"]==a
    assert client.put("/api/menu/2026-12-08/lunch",json={"dish_id":a}).status_code==422
    preview=client.post("/api/plans/generate",json={"kind":"week","start":"2026-12-08","dish_ids":[a,b]}).json()
    assert [i["dish_id"] for i in preview["items"]]==[b]
    assert client.post(f"/api/plans/{plan['id']}/apply",json={"start":"2026-12-08","mode":"fill","items":preview["items"]}).status_code==200
    assert client.post("/api/plans",json={"name":"Bad","kind":"week","dish_ids":[a]}).status_code==422
    assert client.patch(f"/api/dishes/{a}/archive",json={"archived":False}).json()["archived"] is False
    assert client.put("/api/menu/2026-12-08/dinner",json={"dish_id":a}).status_code==200

def test_categories_optional_and_exclusive(client):
    a=client.post("/api/dishes",json={"name":"Pollo","category":"chicken"})
    assert a.status_code==201
    d=a.json()
    assert d["category"]=="chicken" and "tags" not in d
    assert client.put(f"/api/dishes/{d['id']}",json={"name":"Pollo","category":None}).json()["category"] is None
    assert client.post("/api/dishes",json={"name":"A","category":"invalid"}).status_code==422
    assert client.post("/api/dishes",json={"name":"A","category":["meat","fish"]}).status_code==422
    assert client.post("/api/dishes",json={"name":"Fuera","kind":"event","category":"fish"}).json()["category"] is None

def test_category_migration(tmp_path,monkeypatch):
    from app.db import connect,init_db
    path=tmp_path/"legacy.sqlite3"
    monkeypatch.setenv("MEALIO_DB",str(path))
    with connect(True) as db:
        db.execute("""CREATE TABLE dishes (id INTEGER PRIMARY KEY,name TEXT NOT NULL,
            kind TEXT NOT NULL,default_slot TEXT NOT NULL,tags TEXT NOT NULL DEFAULT '[]')""")
        db.execute("INSERT INTO dishes VALUES (1,'Pollo al curry','meal','any','[\"Arroz\"]')")
        db.execute("INSERT INTO dishes VALUES (2,'Pizza','meal','any','[]')")
    init_db()
    with connect() as db:
        assert [(r["id"],r["category"]) for r in db.execute("SELECT * FROM dishes ORDER BY id")]==[(1,"chicken"),(2,None)]
        assert "tags" not in {r["name"] for r in db.execute("PRAGMA table_info(dishes)")}
    init_db()

def test_double_slot_and_create_assignment(client):
    a=dish(client,"Primero")
    b=client.post("/api/dishes",json={"name":"Evento","kind":"event"}).json()["id"]
    url="/api/menu/2026-12-07/lunch"
    query="/api/menu?from=2026-12-07&to=2026-12-07"
    assert client.put(url,json={"dish_ids":[a,b]}).status_code==200
    assert [r["dish_id"] for r in client.get(query).json()]==[a,b]
    assert client.put(url,json={"dish_ids":[a,a]}).status_code==422
    assert client.put(url,json={"dish_ids":[a,b,999]}).status_code==422
    assert client.delete(f"/api/dishes/{b}").status_code==409
    assert client.post("/api/menu/swap",json={"source":{"date":"2026-12-07","slot":"lunch"},
        "target":{"date":"2026-12-07","slot":"dinner"}}).status_code==200
    assert [(r["slot"],r["dish_id"]) for r in client.get(query).json()]==[("dinner",a),("dinner",b)]
    created=client.post(url+"/dish",json={"dish":{"name":"Pasta","category":"pasta"},"dish_ids":[b]})
    assert created.status_code==201
    assert created.json()["category"]=="pasta"
    assert [r["dish_id"] for r in client.get(query).json() if r["slot"]=="lunch"]==[b,created.json()["id"]]
    assert client.put(url,json={"dish_ids":[]}).status_code==200
    assert len(client.get(query).json())==2

def test_upgrade_existing_database(tmp_path,monkeypatch):
    from app.db import connect,init_db,SCHEMA
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"existing.sqlite3"))
    monkeypatch.setattr(database,"madrid_today",lambda:date(2026,12,4))
    old=SCHEMA.replace(",'pasta'","").replace(", position INTEGER NOT NULL DEFAULT 0 CHECK(position IN (0,1)), PRIMARY KEY(date,slot,position), UNIQUE(date,slot,dish_id)",", PRIMARY KEY(date,slot)")
    with connect(True) as db:
        db.executescript(old)
        db.execute("INSERT INTO dishes(id,name,kind,default_slot,category) VALUES (7,'Pollo','meal','any','chicken')")
        db.execute("INSERT INTO dish_ingredients VALUES (8,7,'Pollo',1)")
        db.execute("INSERT INTO plans VALUES (9,'Plan','week')")
        db.execute("INSERT INTO plan_items VALUES (9,0,7)")
        db.execute("INSERT INTO menu VALUES ('2026-12-07','lunch',7)")
    init_db()
    init_db()
    with connect(True) as db:
        assert tuple(db.execute("SELECT dish_id,position FROM menu").fetchone())==(7,0)
        assert tuple(db.execute("SELECT id,dish_id FROM dish_ingredients").fetchone())==(8,7)
        assert tuple(db.execute("SELECT plan_id,dish_id FROM plan_items").fetchone())==(9,7)
        assert db.execute("PRAGMA foreign_key_check").fetchall()==[]
        db.execute("UPDATE dishes SET category='pasta' WHERE id=7")
