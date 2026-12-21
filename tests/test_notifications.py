from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo

import pytest
from app.db import init_db,connect
from app.notifications import pending,mark_sent,confirm_task,message,handle_update,reminder_keyboard

def test_confirmation_and_hourly_retry(tmp_path,monkeypatch):
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"test.sqlite3"))
    init_db()
    now=datetime.now(ZoneInfo("Europe/Madrid")).replace(hour=17,minute=0,second=0,microsecond=0)
    day=now.date().isoformat()
    tomorrow=(now.date()+timedelta(days=1)).isoformat()
    with connect(True) as db:
        db.execute("INSERT INTO dishes(id,name,kind,default_slot) VALUES (1,'Arroz','meal','any')")
        db.execute("INSERT INTO dish_ingredients(dish_id,name,needs_defrost) VALUES (1,'Pollo',1)")
        db.execute("INSERT INTO menu(date,slot,dish_id) VALUES (?, 'dinner',1)",(day,))
        db.execute("INSERT INTO menu(date,slot,dish_id) VALUES (?, 'lunch',1)",(tomorrow,))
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

@pytest.mark.parametrize(("hours", "button_index"), [(3, 0), (6, 1)])
def test_snooze_persists_and_resumes_hourly_retries(tmp_path, monkeypatch, hours, button_index):
    monkeypatch.setenv("MEALIO_DB", str(tmp_path / "test.sqlite3"))
    init_db()
    now=datetime.now(ZoneInfo("Europe/Madrid")).replace(hour=21, minute=0, second=0, microsecond=0)
    day=now.date().isoformat()
    schedule=(time(17), time(17))
    with connect(True) as db:
        db.execute("INSERT INTO dishes(id,name,kind,default_slot) VALUES (1,'Arroz','meal','any')")
        db.execute("INSERT INTO dish_ingredients(dish_id,name,needs_defrost) VALUES (1,'Pollo',1), (1,'Arroz',0)")
        db.execute("INSERT INTO menu(date,slot,dish_id) VALUES (?, 'dinner',1)", (day,))

    task,=pending(now, *schedule)
    mark_sent(task, now, 123)
    keyboard=reminder_keyboard(task)["inline_keyboard"]
    assert keyboard[0][0]["text"]=="✅ Confirm"
    button=keyboard[1][button_index]
    assert button["text"]==f"🕒 +{hours} horas"
    update={"callback_query": {"id": "x", "message": {"chat": {"id": 42}, "message_id": 123},
                               "data": button["callback_data"]}}
    calls=[]
    call=lambda method,payload:calls.append((method,payload))
    handle_update(update, "42", call, now=now)
    assert calls[0][1]["text"]==f"Aviso pospuesto {hours} horas"
    assert calls[1][1]["reply_markup"]=={"inline_keyboard": []}
    handle_update(update, "42", call, now=now+timedelta(minutes=1))
    init_db()

    due=now+timedelta(hours=hours)
    assert not pending(due-timedelta(seconds=1), *schedule)
    task,=pending(due, *schedule)
    mark_sent(task, due, 124)
    handle_update(update, "42", call, now=due)
    assert calls[-1][1]["text"]=="Aviso no válido"
    assert not pending(due+timedelta(minutes=59), *schedule)
    assert len(pending(due+timedelta(hours=1), *schedule))==1

@pytest.mark.parametrize(("slot", "label"), [("dinner", "CENA"), ("lunch", "COMIDA")])
def test_freezer_message_format(slot, label):
    task={"date": "2029-06-12", "slot": slot, "dish": {"name": "Arroz",
          "ingredients": [{"name": "Pollo", "needs_defrost": True},
                          {"name": "Arroz", "needs_defrost": False}]}}
    assert message(task)==f"❄️ Descongelar ❄️\n\n📅 {label} martes 12/06\n\n🍽️ Arroz\n\n❄️ Pollo"

def test_double_slot_reminder(tmp_path,monkeypatch):
    monkeypatch.setenv("MEALIO_DB",str(tmp_path/"double.sqlite3"))
    init_db()
    now=datetime.now(ZoneInfo("Europe/Madrid")).replace(hour=17,minute=0,second=0,microsecond=0)
    day=now.date().isoformat()
    with connect(True) as db:
        db.execute("INSERT INTO dishes(id,name,kind,default_slot) VALUES (1,'Pasta','meal','any'),(2,'Pescado','meal','any')")
        db.execute("INSERT INTO dish_ingredients(dish_id,name,needs_defrost) VALUES (1,'Salsa',1),(2,'Merluza',1)")
        db.execute("INSERT INTO menu(date,slot,dish_id,position) VALUES (?,'dinner',1,0),(?,'dinner',2,1)",(day,day))
    task,=pending(now,time(17),time(17))
    assert all(x in message(task) for x in ("Pasta","Pescado","Salsa","Merluza"))
    assert confirm_task(day,"dinner",task["fingerprint"])
    assert not pending(now,time(17),time(17))
    with connect(True) as db:
        db.execute("DELETE FROM menu WHERE dish_id=2")
    changed,=pending(now,time(17),time(17))
    assert changed["fingerprint"]!=task["fingerprint"]
    assert "Merluza" not in message(changed)
