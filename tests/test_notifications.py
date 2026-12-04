from datetime import datetime,time
from zoneinfo import ZoneInfo
from app.db import init_db
from app.notifications import reminder,tick

def test_message():
    msg=reminder({"tomorrow":[{"slot":"lunch","dish":{"name":"Arroz","ingredients":[{"name":"Pollo","needs_defrost":True,"defrost_hours":12},{"name":"Sal","needs_defrost":False,"defrost_hours":0}]}}]})
    assert "Pollo — 12 h" in msg
    assert "Sal" not in msg
    assert "Cena: Sin asignar" in msg

def test_schedule_deduplication(tmp_path,monkeypatch):
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"test.sqlite3"))
    init_db()
    sent=[]
    sender=lambda *args: sent.append(args)
    now=datetime(2026,12,4,21,tzinfo=ZoneInfo("Europe/Madrid"))
    assert not tick(now.replace(hour=20),"token","chat",time(21),sender)
    assert tick(now,"token","chat",time(21),sender)
    assert not tick(now,"token","chat",time(21),sender)
    assert len(sent)==1
