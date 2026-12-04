from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
from app.db import init_db,connect
from app.notifications import pending,mark_sent,confirm_task,message,handle_update

def test_confirmation_and_hourly_retry(tmp_path,monkeypatch):
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"test.sqlite3"))
    init_db()
    now=datetime.now(ZoneInfo("Europe/Madrid")).replace(hour=17,minute=0,second=0,microsecond=0)
    day=now.date().isoformat()
    tomorrow=(now.date()+timedelta(days=1)).isoformat()
    with connect(True) as db:
        db.execute("INSERT INTO dishes(id,name,kind,default_slot) VALUES (1,'Arroz','meal','any')")
        db.execute("INSERT INTO dish_ingredients(dish_id,name,needs_defrost) VALUES (1,'Pollo',1)")
        db.execute("INSERT INTO menu VALUES (?, 'dinner',1)",(day,))
        db.execute("INSERT INTO menu VALUES (?, 'lunch',1)",(tomorrow,))
    assert not pending(now.replace(hour=16),time(17),time(17))
    tasks=pending(now,time(17),time(17))
    assert len(tasks)==2
    for task in tasks: mark_sent(task,now)
    assert "Pollo" in message(tasks[0])
    assert not pending(now+timedelta(minutes=59),time(17),time(17))
    assert len(pending(now+timedelta(hours=1),time(17),time(17)))==2
    t=tasks[0]
    assert not confirm_task(t["date"],t["slot"],"invalid")
    assert confirm_task(t["date"],t["slot"],t["fingerprint"])
    assert len(pending(now+timedelta(hours=2),time(17),time(17)))==1
    with connect(True) as db: db.execute("DELETE FROM menu")
    assert not pending(now+timedelta(hours=3),time(17),time(17))

def test_reply_and_unauthorized_callback(tmp_path,monkeypatch):
    from app.notifications import callback_data
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"test.sqlite3"))
    init_db()
    day=datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
    with connect(True) as db:
        db.execute("INSERT INTO defrost_reminders(date,slot,fingerprint) VALUES (?,'dinner','abc')",(day,))
    mark_sent({"date":day,"slot":"dinner","fingerprint":"abc"},datetime.now(ZoneInfo("Europe/Madrid")),123)
    calls=[]
    call=lambda method,payload:calls.append((method,payload))
    handle_update({"callback_query":{"id":"x","message":{"chat":{"id":99},"message_id":123},"data":f"done:{day}:dinner:abc"}},"42",call)
    with connect() as db: assert db.execute("SELECT confirmed FROM defrost_reminders").fetchone()[0]==0
    handle_update({"message":{"chat":{"id":42},"text":"hecho","reply_to_message":{"message_id":123}}},"42",call)
    with connect() as db: assert db.execute("SELECT confirmed FROM defrost_reminders").fetchone()[0]==1
