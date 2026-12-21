"""Standalone Telegram long-polling worker. No webhook or public port required."""
import hashlib
import json
import logging
import os
import time as clock
from datetime import UTC, date, datetime, time, timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from .db import connect, init_db, prune
from .main import today_data

LOG=logging.getLogger(__name__)
TZ=ZoneInfo("Europe/Madrid")
WEEKDAYS=("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
SNOOZE_HOURS={"snooze3": 3, "snooze6": 6}

def fingerprint(item):
    payload=[item["dish_id"],item["dish"]["name"],sorted(i["name"] for i in item["dish"]["ingredients"] if i["needs_defrost"])]
    return hashlib.sha256(json.dumps(payload,ensure_ascii=False).encode()).hexdigest()[:16]

def slot_fingerprint(items):
    fps=[fingerprint(item) for item in items]
    return fps[0] if len(fps)==1 else hashlib.sha256(":".join(sorted(fps)).encode()).hexdigest()[:16]

def pending(now, dinner_at, lunch_at):
    """Prepare tasks for today's dinner and tomorrow's lunch; keep unconfirmed tasks."""
    now=now.astimezone(TZ); day=now.date()
    now_utc=now.astimezone(UTC)
    with connect(True) as db:
        prune(db,day)
        data=today_data(db,day)
        for group,slot,at in (("today","dinner",dinner_at),("tomorrow","lunch",lunch_at)):
            if now.time()<at: continue
            items=[item for item in data[group] if item["slot"]==slot and any(i["needs_defrost"] for i in item["dish"]["ingredients"])]
            if items:
                fp=slot_fingerprint(items)
                db.execute("""INSERT INTO defrost_reminders(date,slot,fingerprint) VALUES (?,?,?)
                    ON CONFLICT(date,slot) DO UPDATE SET fingerprint=excluded.fingerprint,last_sent=NULL,confirmed=0,snoozed_until=NULL
                    WHERE fingerprint!=excluded.fingerprint""",(items[0]["date"],slot,fp))
        # Stale tasks must not prompt for food that has been removed or replaced.
        rows=db.execute("SELECT * FROM defrost_reminders WHERE confirmed=0").fetchall()
        from .main import dish_rows
        catalog=dish_rows(db); due=[]
        for row in rows:
            menu=db.execute("SELECT * FROM menu WHERE date=? AND slot=? ORDER BY position",(row["date"],row["slot"])).fetchall()
            items=[dict(m)|{"dish":catalog[m["dish_id"]]} for m in menu if any(i["needs_defrost"] for i in catalog[m["dish_id"]]["ingredients"])]
            if not items or slot_fingerprint(items)!=row["fingerprint"]:
                db.execute("DELETE FROM defrost_reminders WHERE date=? AND slot=?",(row["date"],row["slot"]))
                continue
            if row["snoozed_until"] and now_utc < datetime.fromisoformat(row["snoozed_until"]):
                continue
            if row["last_sent"] and now_utc - datetime.fromisoformat(row["last_sent"]) < timedelta(hours=1):
                continue
            due.append(dict(row)|{"dish":items[0]["dish"],"dishes":[item["dish"] for item in items]})
        return due

def confirm_task(day,slot,fp):
    with connect(True) as db:
        return bool(db.execute("UPDATE defrost_reminders SET confirmed=1 WHERE date=? AND slot=? AND fingerprint=?",(day,slot,fp)).rowcount)

def snooze_task(day, slot, fp, message_id, hours, now):
    until=now.astimezone(UTC)+timedelta(hours=hours)
    with connect(True) as db:
        return bool(db.execute("""UPDATE defrost_reminders SET snoozed_until=?
            WHERE date=? AND slot=? AND fingerprint=? AND confirmed=0 AND snoozed_until IS NULL
            AND ?=(SELECT MAX(message_id) FROM bot_messages WHERE date=? AND slot=? AND fingerprint=?)""",
            (until.isoformat(),day,slot,fp,message_id,day,slot,fp)).rowcount)

def mark_sent(task,now,message_id=None):
    with connect(True) as db:
        db.execute("UPDATE defrost_reminders SET last_sent=?,snoozed_until=NULL WHERE date=? AND slot=? AND fingerprint=?",
                   (now.isoformat(),task["date"],task["slot"],task["fingerprint"]))
        if message_id is not None:
            db.execute("INSERT OR REPLACE INTO bot_messages VALUES (?,?,?,?)",(message_id,task["date"],task["slot"],task["fingerprint"]))

def callback_data(task, action="done"):
    return f"{action}:{task['date']}:{task['slot']}:{task['fingerprint']}"

def reminder_keyboard(task):
    return {"inline_keyboard": [
        [{"text": "✅ Confirm", "callback_data": callback_data(task)}],
        [{"text": f"🕒 +{hours} horas", "callback_data": callback_data(task, action)}
         for action, hours in SNOOZE_HOURS.items()],
    ]}

def message(task):
    day=date.fromisoformat(task["date"])
    slot="CENA" if task["slot"]=="dinner" else "COMIDA"
    text=f"❄️ Descongelar ❄️\n\n📅 {slot} {WEEKDAYS[day.weekday()]} {day:%d/%m}\n\n"
    dishes=task.get("dishes") or [task["dish"]]
    text+="\n\n".join(f"🍽️ {dish['name']}\n\n"+"\n".join(f"❄️ {i['name']}" for i in dish["ingredients"] if i["needs_defrost"]) for dish in dishes)
    return text[:3900]

def telegram(token,method,payload):
    req=Request(f"https://api.telegram.org/bot{token}/{method}",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=35) as response:
        result=json.load(response)
    if not result.get("ok"): raise RuntimeError("Telegram API failure")
    return result["result"]

def handle_update(update,chat,call,now=None):
    callback=update.get("callback_query")
    if callback:
        callback_message=callback.get("message", {})
        allowed=str(callback_message.get("chat", {}).get("id"))==str(chat)
        action, *task=callback.get("data", "").split(":")
        ok=False
        result="Aviso no válido"
        if allowed and len(task)==3:
            if action=="done":
                ok=confirm_task(*task)
                if ok:
                    result="Descongelación confirmada"
            elif action in SNOOZE_HOURS:
                hours=SNOOZE_HOURS[action]
                ok=snooze_task(*task,callback_message.get("message_id"),hours,now or datetime.now(UTC))
                if ok:
                    result=f"Aviso pospuesto {hours} horas"
        call("answerCallbackQuery",{"callback_query_id":callback["id"],"text":result})
        if ok:
            call("editMessageReplyMarkup",{"chat_id":chat,"message_id":callback_message["message_id"],"reply_markup":{"inline_keyboard":[]}})
        return
    msg=update.get("message",{})
    if str(msg.get("chat",{}).get("id"))!=str(chat): return
    if msg.get("text","").strip().lower() not in ("confirmar","/confirmar","hecho","listo"): return
    # A reply confirms the particular reminder, rather than all outstanding meals.
    reply=msg.get("reply_to_message",{})
    with connect() as db:
        task=db.execute("SELECT date,slot,fingerprint FROM bot_messages WHERE message_id=?",(reply.get("message_id"),)).fetchone()
    if task and confirm_task(*task):
        call("sendMessage",{"chat_id":chat,"text":"✅ Descongelación confirmada"});return
    call("sendMessage",{"chat_id":chat,"text":"Pulsa el botón «Confirm» del aviso correspondiente."})

def run():
    token,chat=os.getenv("TELEGRAM_BOT_TOKEN"),os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        LOG.info("Telegram disabled: credentials not configured");return
    dinner_at=time.fromisoformat(os.getenv("TELEGRAM_DINNER_TIME","17:00"))
    lunch_at=time.fromisoformat(os.getenv("TELEGRAM_LUNCH_TIME","17:00"))
    if dinner_at.tzinfo or lunch_at.tzinfo: raise ValueError("Use local HH:MM times")
    init_db()
    call=lambda method,payload: telegram(token,method,payload)
    while True:
        try:
            now=datetime.now(TZ)
            for task in pending(now,dinner_at,lunch_at):
                sent=call("sendMessage",{"chat_id":chat,"text":message(task),"reply_markup":reminder_keyboard(task)})
                mark_sent(task,now,sent['message_id'])
            with connect() as db:
                row=db.execute("SELECT value FROM bot_state WHERE key='offset'").fetchone()
            offset=int(row[0]) if row else 0
            updates=call("getUpdates",{"offset":offset,"timeout":20,"allowed_updates":["callback_query","message"]})
            for update in updates:
                handle_update(update,chat,call)
                with connect(True) as db:
                    db.execute("INSERT INTO bot_state VALUES ('offset',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(update["update_id"]+1),))
        except Exception as exc:
            LOG.warning("Telegram worker error (%s)",type(exc).__name__)
            clock.sleep(15)

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    run()
