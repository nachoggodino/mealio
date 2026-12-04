import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS dishes (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('meal','event')),
 default_slot TEXT NOT NULL CHECK(default_slot IN ('lunch','dinner','any')), tags TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS dish_ingredients (
 id INTEGER PRIMARY KEY, dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
 name TEXT NOT NULL, defrost_hours INTEGER NOT NULL CHECK(defrost_hours >= 0),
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
 dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE RESTRICT, PRIMARY KEY(date,slot)
);
CREATE TABLE IF NOT EXISTS notifications (
 date TEXT NOT NULL, kind TEXT NOT NULL, PRIMARY KEY(date,kind)
);
CREATE INDEX IF NOT EXISTS menu_dish ON menu(dish_id);
CREATE INDEX IF NOT EXISTS plan_dish ON plan_items(dish_id);
"""

@contextmanager
def connect(write=False):
    path = Path(os.environ.get("MEALIO_DB", "data/mealio.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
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
    with connect() as db:
        db.executescript(SCHEMA)
