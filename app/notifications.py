"""Standalone Telegram long-polling worker. No webhook or public port required."""
import hashlib
import json
import logging
import os
import time as clock
from datetime import datetime, time, timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from .db import connect, init_db, prune
from .main import today_data

LOG=logging.getLogger(__name__)
TZ=ZoneInfo("Europe/Madrid")

def fingerprint(item):
    payload=[item["dish_id"],item["dish"]["name"],sorted(i["name"] for i in item["dish"]["ingredients"] if i["needs_defrost"])]
    return hashlib.sha256(json.dumps(payload,ensure_ascii=False).encode()).hexdigest()[:16]

def pending(now, dinner_at, lunch_at):
    """Prepare tasks for today's dinner and tomorrow's lunch; keep unconfirmed tasks."""
    now=now.astimezone(TZ); day=now.date()
    with connect(True) as db:
        prune(db,day)
        data=today_data(db,day)
        for group,slot,at in (("today","dinner",dinner_at),("tomorrow","lunch",lunch_at)):
            if now.time()<at: continue
            for item in data[group]:
                if item["slot"]!=slot or not any(i["needs_defrost"] for i in item["dish"]["ingredients"]): continue
                fp=fingerprint(item)
                db.execute("""INSERT INTO defrost_reminders(date,slot,fingerprint) VALUES (?,?,?)
                    ON CONFLICT(date,slot) DO UPDATE SET fingerprint=excluded.fingerprint,last_sent=NULL,confirmed=0
                    WHERE fingerprint!=excluded.fingerprint""",(item["date"],slot,fp))
        # Stale tasks must not prompt for food that has been removed or replaced.
        rows=db.execute("SELECT * FROM defrost_reminders WHERE confirmed=0").fetchall()
        from .main import dish_rows
        catalog=dish_rows(db); due=[]
        for row in rows:
            menu=db.execute("SELECT * FROM menu WHERE date=? AND slot=?",(row["date"],row["slot"])).fetchone()
            item=dict(menu)|{"dish":catalog[menu["dish_id"]]} if menu else None
            if not item or fingerprint(item)!=row["fingerprint"]:
                db.execute("DELETE FROM defrost_reminders WHERE date=? AND slot=?",(row["date"],row["slot"]))
                continue
            if row["last_sent"] and now-datetime.fromisoformat(row["last_sent"])<timedelta(hours=1): continue
            due.append(dict(row)|{"dish":item["dish"]})
        return due

def confirm_task(day,slot,fp):
    with connect(True) as db:
        return bool(db.execute("UPDATE defrost_reminders SET confirmed=1 WHERE date=? AND slot=? AND fingerprint=?",(day,slot,fp)).rowcount)

def mark_sent(task,now,message_id=None):
    with connect(True) as db:
        db.execute("UPDATE defrost_reminders SET last_sent=? WHERE date=? AND slot=? AND fingerprint=?",
                   (now.isoformat(),task["date"],task["slot"],task["fingerprint"]))
        if message_id is not None:
            db.execute("INSERT OR REPLACE INTO bot_messages VALUES (?,?,?,?)",(message_id,task["date"],task["slot"],task["fingerprint"]))

def callback_data(task):
    return f"done:{task['date']}:{task['slot']}:{task['fingerprint']}"

def message(task):
    names=[i["name"] for i in task["dish"]["ingredients"] if i["needs_defrost"]]
    title="Cena" if task["slot"]=="dinner" else "Comida"
    prefix="❄ Recordatorio" if task["last_sent"] else "❄ Descongelación"
    text=f"{prefix} · {title} ({task['date']})\n{task['dish']['name']}\n"+"\n".join("• "+n for n in names)
    return text[:3900]

def telegram(token,method,payload):
    req=Request(f"https://api.telegram.org/bot{token}/{method}",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=35) as response:
        result=json.load(response)
    if not result.get("ok"): raise RuntimeError("Telegram API failure")
    return result["result"]

def handle_update(update,chat,call):
    callback=update.get("callback_query")
    if callback:
        allowed=str(callback.get("message",{}).get("chat",{}).get("id"))==str(chat)
        data=callback.get("data","").split(":")
        ok=allowed and len(data)==4 and data[0]=="done" and confirm_task(*data[1:])
        call("answerCallbackQuery",{"callback_query_id":callback["id"],"text":"Descongelación confirmada" if ok else "Aviso no válido"})
        if ok:
            call("editMessageReplyMarkup",{"chat_id":chat,"message_id":callback["message"]["message_id"],"reply_markup":{"inline_keyboard":[]}})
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
    call("sendMessage",{"chat_id":chat,"text":"Pulsa el botón «Confirmar» del aviso correspondiente."})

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
                sent=call("sendMessage",{"chat_id":chat,"text":message(task),"reply_markup":{"inline_keyboard":[[{"text":"✅ Confirmar descongelación","callback_data":callback_data(task)}]]}})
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
