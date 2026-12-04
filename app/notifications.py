"""One daily Telegram reminder, with persistent deduplication."""
import asyncio
import json
import logging
import os
from datetime import datetime, time, timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from .db import connect

LOG = logging.getLogger(__name__)
TZ = ZoneInfo("Europe/Madrid")

def reminder(data):
    lines = ["🍽 Menú de mañana"]
    slots = {i["slot"]:i["dish"] for i in data["tomorrow"]}
    for slot,label in (("lunch","Comida"),("dinner","Cena")):
        d=slots.get(slot)
        lines.append(f"{label}: {d['name'] if d else 'Sin asignar'}")
    ingredients = [(d["name"],i) for d in slots.values() for i in d["ingredients"] if i["needs_defrost"]]
    if ingredients:
        lines.append("\n❄ Descongelar (según tiempo necesario):")
        lines.extend(f"• {i['name']} — {i['defrost_hours']} h ({name})" for name,i in ingredients)
    else:
        lines.append("\nNo hay ingredientes marcados para descongelar.")
    return "\n".join(lines)

def send_telegram(token, chat_id, message):
    # Telegram limits each message to 4096 characters.
    for offset in range(0,len(message),4000):
        payload=json.dumps({"chat_id":chat_id,"text":message[offset:offset+4000]}).encode()
        req=Request(f"https://api.telegram.org/bot{token}/sendMessage",data=payload,headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=15) as response:
            if not json.load(response).get("ok"):
                raise RuntimeError("Telegram rejected the message")

def tick(now, token, chat_id, at, sender=send_telegram):
    from .main import today_data
    local=now.astimezone(TZ)
    if local.time()<at:
        return False
    day=local.date().isoformat()
    # A single scheduler is expected; the write lock also serializes concurrent ticks.
    with connect(True) as db:
        if db.execute("SELECT 1 FROM notifications WHERE date=? AND kind='evening'",(day,)).fetchone():
            return False
        sender(token,chat_id,reminder(today_data(db,local.date())))
        db.execute("INSERT INTO notifications VALUES (?, 'evening')",(day,))
    return True

async def run():
    token,chat=os.getenv("TELEGRAM_BOT_TOKEN"),os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        LOG.info("Telegram disabled: credentials not configured")
        return
    try:
        at=time.fromisoformat(os.getenv("TELEGRAM_TIME","21:00"))
        if at.tzinfo is not None:
            raise ValueError()
    except ValueError:
        LOG.error("Invalid TELEGRAM_TIME; use HH:MM")
        return
    while True:
        try:
            await asyncio.to_thread(tick,datetime.now(TZ),token,chat,at)
        except Exception as exc:
            # Never log exception text, as network exceptions may include the bot token.
            LOG.warning("Telegram reminder failed (%s); retrying",type(exc).__name__)
        await asyncio.sleep(60)
