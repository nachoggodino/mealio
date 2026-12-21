import os
import json
import re
import unicodedata
import calendar
from datetime import date, datetime
from zoneinfo import ZoneInfo
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS dishes (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('meal','event')),
 default_slot TEXT NOT NULL CHECK(default_slot IN ('lunch','dinner','any')), category TEXT CHECK(category IN ('meat','fish','chicken','vegetarian','pasta')), rules TEXT NOT NULL DEFAULT '{}', archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1))
);
CREATE TABLE IF NOT EXISTS dish_ingredients (
 id INTEGER PRIMARY KEY, dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
 name TEXT NOT NULL,
 needs_defrost INTEGER NOT NULL CHECK(needs_defrost IN (0,1))
);
CREATE TABLE IF NOT EXISTS plans (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('week','triweek'))
);
CREATE TABLE IF NOT EXISTS plan_items (
 plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE, position INTEGER NOT NULL,
 dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE RESTRICT, PRIMARY KEY(plan_id,position)
);
CREATE TABLE IF NOT EXISTS menu (
 date TEXT NOT NULL, slot TEXT NOT NULL CHECK(slot IN ('lunch','dinner')),
 dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE RESTRICT, position INTEGER NOT NULL DEFAULT 0 CHECK(position IN (0,1)), PRIMARY KEY(date,slot,position), UNIQUE(date,slot,dish_id)
);
CREATE TABLE IF NOT EXISTS notifications (
 date TEXT NOT NULL, kind TEXT NOT NULL, PRIMARY KEY(date,kind)
);
CREATE TABLE IF NOT EXISTS defrost_reminders (
 date TEXT NOT NULL, slot TEXT NOT NULL, fingerprint TEXT NOT NULL, last_sent TEXT, confirmed INTEGER NOT NULL DEFAULT 0,
 snoozed_until TEXT,
 PRIMARY KEY(date,slot)
);
CREATE TABLE IF NOT EXISTS bot_messages (
 message_id INTEGER PRIMARY KEY, date TEXT NOT NULL, slot TEXT NOT NULL, fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bot_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS menu_dish ON menu(dish_id);
CREATE INDEX IF NOT EXISTS plan_dish ON plan_items(dish_id);
"""

@contextmanager
def connect(write=False, foreign_keys=True):
    path = Path(os.environ.get("MEALIO_DB", "data/mealio.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=" + ("ON" if foreign_keys else "OFF"))
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()

def init_db():
    with connect(True, foreign_keys=False) as db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        if "rules" not in {r["name"] for r in db.execute("PRAGMA table_info(dishes)")}:
            db.execute("ALTER TABLE dishes ADD COLUMN rules TEXT NOT NULL DEFAULT '{}'")
        columns={r["name"] for r in db.execute("PRAGMA table_info(dishes)")}
        if "category" not in columns:
            db.execute("ALTER TABLE dishes ADD COLUMN category TEXT CHECK(category IN ('meat','fish','chicken','vegetarian','pasta'))")
            if "tags" in columns:
                for dish in db.execute("SELECT id,name,kind,tags FROM dishes").fetchall():
                    try:
                        tags=json.loads(dish["tags"])
                    except (ValueError,TypeError):
                        tags=[]
                    db.execute("UPDATE dishes SET category=? WHERE id=?",
                               (legacy_category(dish["name"],tags) if dish["kind"]=="meal" else None,dish["id"]))
        if "tags" in columns:
            db.execute("ALTER TABLE dishes DROP COLUMN tags")
        if "archived" not in {r["name"] for r in db.execute("PRAGMA table_info(dishes)")}:
            db.execute("ALTER TABLE dishes ADD COLUMN archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1))")
        if "defrost_hours" in {r["name"] for r in db.execute("PRAGMA table_info(dish_ingredients)")}:
            db.execute("ALTER TABLE dish_ingredients DROP COLUMN defrost_hours")
        if "snoozed_until" not in {r["name"] for r in db.execute("PRAGMA table_info(defrost_reminders)")}:
            db.execute("ALTER TABLE defrost_reminders ADD COLUMN snoozed_until TEXT")
        # Rebuild the constrained tables atomically, retaining IDs and all references.
        if "'pasta'" not in db.execute("SELECT sql FROM sqlite_master WHERE name='dishes'").fetchone()[0]:
            db.execute(SCHEMA.split(";",1)[0].replace("IF NOT EXISTS dishes","dishes_new"))
            db.execute("INSERT INTO dishes_new(id,name,kind,default_slot,category,rules,archived) SELECT id,name,kind,default_slot,category,rules,archived FROM dishes")
            db.execute("DROP TABLE dishes")
            db.execute("ALTER TABLE dishes_new RENAME TO dishes")
        if "position" not in {r["name"] for r in db.execute("PRAGMA table_info(menu)")}:
            db.execute("""CREATE TABLE menu_new (
                date TEXT NOT NULL, slot TEXT NOT NULL CHECK(slot IN ('lunch','dinner')),
                dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE RESTRICT,
                position INTEGER NOT NULL DEFAULT 0 CHECK(position IN (0,1)),
                PRIMARY KEY(date,slot,position), UNIQUE(date,slot,dish_id))""")
            db.execute("INSERT INTO menu_new(date,slot,dish_id) SELECT date,slot,dish_id FROM menu")
            db.execute("DROP TABLE menu")
            db.execute("ALTER TABLE menu_new RENAME TO menu")
            db.execute("CREATE INDEX menu_dish ON menu(dish_id)")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise sqlite3.IntegrityError("Invalid references after migration")
        prune(db)

def legacy_category(name, tags):
    """Infer a category once when migrating; never classify new dishes automatically."""
    text=unicodedata.normalize("NFD"," ".join([name,*tags]).lower())
    text="".join(c for c in text if not unicodedata.combining(c))
    for category,pattern in (
        ("pasta",r"pasta|espagueti|macarron|tallarines|lasana|ravioli"),
        ("fish",r"pescado|salmon|merluza|atun|bacalao|marisco|sardina|dorada|lubina"),
        ("chicken",r"pollo"),
        ("meat",r"carne|ternera|cerdo|albondiga|jamon|chorizo|cordero|bacon"),
        ("vegetarian",r"vegetariano|vegano|verdura|ensalada|calabaza|aguacate|legumbre|lenteja"),
    ):
        if re.search(pattern,text): return category
    return None

def madrid_today():
    return datetime.now(ZoneInfo("Europe/Madrid")).date()

def month_shift(day, months):
    year, month = divmod(day.year*12+day.month-1+months,12)
    return date(year,month+1,min(day.day,calendar.monthrange(year,month+1)[1]))

def bounds(day=None):
    day=day or madrid_today()
    return month_shift(day,-6),month_shift(day,6)

def prune(db, day=None):
    low,high=bounds(day)
    db.execute("DELETE FROM menu WHERE date < ? OR date > ?",(low.isoformat(),high.isoformat()))
    db.execute("DELETE FROM defrost_reminders WHERE date < ? OR date > ?",(low.isoformat(),high.isoformat()))
    db.execute("DELETE FROM notifications WHERE date < ?",(low.isoformat(),))
    db.execute("DELETE FROM bot_messages WHERE date < ? OR date > ?",(low.isoformat(),high.isoformat()))
