import asyncio
import json
import sqlite3
from collections import Counter
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from .db import connect, init_db, bounds, prune
from .planner import allocate, AllocationError

STATIC = Path(__file__).parent / "static"
Slot = Literal["lunch", "dinner"]
Kind = Literal["week", "triweek"]

@asynccontextmanager
async def lifespan(app):
    init_db()
    task=asyncio.create_task(retention_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

async def retention_loop():
    while True:
        with connect(True) as db:
            prune(db)
        await asyncio.sleep(3600)

app = FastAPI(title="Mealio", lifespan=lifespan)

@app.exception_handler(sqlite3.IntegrityError)
async def integrity_error(request: Request, exc):
    return JSONResponse(status_code=409, content={"detail": "El elemento está en uso o no existe"})

class Ingredient(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    needs_defrost: bool = False

class Rules(BaseModel):
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    weekend: bool = False
    first_days: int | None = Field(default=None, ge=1, le=21)

    @field_validator("weekdays")
    @classmethod
    def validate_days(cls, value):
        if any(day not in range(7) for day in value):
            raise ValueError("Día inválido")
        return sorted(set(value))

class Dish(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["meal", "event"] = "meal"
    default_slot: Literal["lunch", "dinner", "any"] = "any"
    category: Literal["meat", "fish", "chicken", "vegetarian", "pasta"] | None = None
    rules: Rules = Field(default_factory=Rules)
    ingredients: list[Ingredient] = Field(default_factory=list, max_length=100)

class Archive(BaseModel):
    archived: bool

class Plan(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: Kind
    dish_ids: list[int] = Field(max_length=42)

class Cell(BaseModel):
    date: date
    slot: Slot

class Assignment(BaseModel):
    # Keep accepting the single-dish payload used by older clients.
    dish_id: int | None = None
    dish_ids: list[int] | None = Field(default=None, max_length=2)

    @field_validator("dish_ids")
    @classmethod
    def distinct_ids(cls, value):
        if value is not None and len(value) != len(set(value)):
            raise ValueError("Selecciona platos distintos")
        return value

    def ids(self):
        return self.dish_ids if self.dish_ids is not None else ([] if self.dish_id is None else [self.dish_id])

class CreateAssignment(BaseModel):
    dish: Dish
    dish_ids: list[int] = Field(default_factory=list, max_length=1)

class MenuItem(Cell):
    dish_id: int

class Swap(BaseModel):
    source: Cell
    target: Cell

class Generation(BaseModel):
    start: date
    kind: Kind
    dish_ids: list[int] = Field(max_length=42)

class Apply(BaseModel):
    start: date
    mode: Literal["overwrite", "fill"]
    items: list[MenuItem] = Field(max_length=42)

def dish_rows(db):
    result = {}
    for row in db.execute("SELECT * FROM dishes ORDER BY archived,id DESC"):
        d = dict(row)
        d["archived"] = bool(d["archived"])
        d["rules"] = json.loads(d["rules"])
        d["ingredients"] = []
        result[d["id"]] = d
    for row in db.execute("SELECT * FROM dish_ingredients ORDER BY id"):
        item = dict(row)
        item["needs_defrost"] = bool(item["needs_defrost"])
        result[item.pop("dish_id")]["ingredients"].append(item)
    return result

def require(mapping, key):
    if key not in mapping:
        raise HTTPException(404, "Elemento no encontrado")
    return mapping[key]

def save_dish(db, dish, dish_id=None):
    values = (dish.name.strip(), dish.kind, dish.default_slot, dish.category if dish.kind=="meal" else None, dish.rules.model_dump_json())
    if not values[0] or any(not i.name.strip() for i in dish.ingredients):
        raise HTTPException(422, "Los nombres no pueden estar vacíos")
    if dish_id is None:
        dish_id = db.execute("INSERT INTO dishes(name,kind,default_slot,category,rules) VALUES (?,?,?,?,?)", values).lastrowid
    elif not db.execute("UPDATE dishes SET name=?,kind=?,default_slot=?,category=?,rules=? WHERE id=?", (*values,dish_id)).rowcount:
        raise HTTPException(404, "Plato no encontrado")
    db.execute("DELETE FROM dish_ingredients WHERE dish_id=?", (dish_id,))
    if dish.kind == "meal":
        db.executemany("INSERT INTO dish_ingredients(dish_id,name,needs_defrost) VALUES (?,?,?)",
                       [(dish_id,i.name.strip(),i.needs_defrost) for i in dish.ingredients])
    return dish_rows(db)[dish_id]

@app.get("/api/dishes")
def dishes():
    with connect() as db:
        return list(dish_rows(db).values())

@app.post("/api/dishes", status_code=201)
def create_dish(dish: Dish):
    with connect(True) as db:
        return save_dish(db,dish)

@app.put("/api/dishes/{dish_id}")
def update_dish(dish_id: int, dish: Dish):
    with connect(True) as db:
        return save_dish(db,dish,dish_id)

@app.patch("/api/dishes/{dish_id}/archive")
def archive_dish(dish_id: int, body: Archive):
    with connect(True) as db:
        if not db.execute("UPDATE dishes SET archived=? WHERE id=?", (body.archived,dish_id)).rowcount:
            raise HTTPException(404,"Plato no encontrado")
        return dish_rows(db)[dish_id]

@app.delete("/api/dishes/{dish_id}", status_code=204)
def delete_dish(dish_id: int):
    with connect(True) as db:
        if not db.execute("DELETE FROM dishes WHERE id=?", (dish_id,)).rowcount:
            raise HTTPException(404, "Plato no encontrado")

def plan_rows(db):
    result = {r["id"]: dict(r) | {"dish_ids": []} for r in db.execute("SELECT * FROM plans ORDER BY name,id")}
    for r in db.execute("SELECT * FROM plan_items ORDER BY plan_id,position"):
        result[r["plan_id"]]["dish_ids"].append(r["dish_id"])
    return result

def generate(db, ids, kind, start):
    catalog = dish_rows(db)
    try:
        return allocate([d for i in ids if not (d:=require(catalog,i))["archived"]], start, 7 if kind == "week" else 21)
    except AllocationError as exc:
        raise HTTPException(422, str(exc)) from exc

def save_plan(db, plan, plan_id=None):
    if not plan.name.strip():
        raise HTTPException(422,"Nombre vacío")
    catalog=dish_rows(db)
    if any(require(catalog,i)["archived"] for i in plan.dish_ids):
        raise HTTPException(422,"No se pueden añadir platos archivados a un plan")
    generate(db,plan.dish_ids,plan.kind,date(2026,1,5))
    if plan_id is None:
        plan_id = db.execute("INSERT INTO plans(name,kind) VALUES (?,?)",(plan.name.strip(),plan.kind)).lastrowid
    elif not db.execute("UPDATE plans SET name=?,kind=? WHERE id=?",(plan.name.strip(),plan.kind,plan_id)).rowcount:
        raise HTTPException(404,"Plan no encontrado")
    db.execute("DELETE FROM plan_items WHERE plan_id=?",(plan_id,))
    db.executemany("INSERT INTO plan_items VALUES (?,?,?)",[(plan_id,p,i) for p,i in enumerate(plan.dish_ids)])
    return plan_rows(db)[plan_id]

@app.get("/api/plans")
def plans():
    with connect() as db:
        return list(plan_rows(db).values())

@app.post("/api/plans", status_code=201)
def create_plan(plan: Plan):
    with connect(True) as db:
        return save_plan(db,plan)

@app.put("/api/plans/{plan_id}")
def update_plan(plan_id: int, plan: Plan):
    with connect(True) as db:
        return save_plan(db,plan,plan_id)

@app.delete("/api/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: int):
    with connect(True) as db:
        if not db.execute("DELETE FROM plans WHERE id=?",(plan_id,)).rowcount:
            raise HTTPException(404,"Plan no encontrado")

@app.post("/api/plans/generate")
def preview(body: Generation):
    with connect() as db:
        return generate(db,body.dish_ids,body.kind,body.start)

def menu_rows(db, start, end):
    return [dict(r) for r in db.execute("SELECT date,slot,dish_id FROM menu WHERE date BETWEEN ? AND ? ORDER BY date,slot DESC,position",
                                      (start.isoformat(),end.isoformat()))]

@app.get("/api/menu")
def menu(start: date = Query(alias="from"), end: date = Query(alias="to")):
    if not 0 <= (end-start).days <= 366:
        raise HTTPException(422,"Intervalo inválido")
    with connect(True) as db:
        prune(db)
        return menu_rows(db,start,end)

def validate_window(start, end):
    low,high=bounds()
    if start < low or end > high:
        raise HTTPException(422,"El calendario admite seis meses anteriores y posteriores a hoy")

def cell_ids(db, day, slot):
    return [r[0] for r in db.execute("SELECT dish_id FROM menu WHERE date=? AND slot=? ORDER BY position",(day,slot))]

def set_cell(db, day, slot, ids):
    db.execute("DELETE FROM menu WHERE date=? AND slot=?",(day,slot))
    db.executemany("INSERT INTO menu(date,slot,dish_id,position) VALUES (?,?,?,?)",
                   [(day,slot,dish_id,position) for position,dish_id in enumerate(ids)])

def validate_assignment(db, day, slot, ids):
    catalog = dish_rows(db)
    current = cell_ids(db,day,slot)
    for id in ids:
        if require(catalog,id)["archived"] and id not in current:
            raise HTTPException(422,"El plato está archivado")

@app.put("/api/menu/{day}/{slot}")
def assign(day: date, slot: Slot, body: Assignment):
    validate_window(day,day)
    with connect(True) as db:
        prune(db)
        ids=body.ids()
        validate_assignment(db,day.isoformat(),slot,ids)
        set_cell(db,day.isoformat(),slot,ids)
    return {"ok": True}

@app.post("/api/menu/{day}/{slot}/dish", status_code=201)
def create_assignment(day: date, slot: Slot, body: CreateAssignment):
    validate_window(day,day)
    with connect(True) as db:
        prune(db)
        validate_assignment(db,day.isoformat(),slot,body.dish_ids)
        dish=save_dish(db,body.dish)
        set_cell(db,day.isoformat(),slot,[*body.dish_ids,dish["id"]])
        return dish

@app.post("/api/menu/swap")
def swap(body: Swap):
    validate_window(min(body.source.date,body.target.date),max(body.source.date,body.target.date))
    a,b = [(c.date.isoformat(),c.slot) for c in (body.source,body.target)]
    with connect(True) as db:
        x,y = cell_ids(db,*a),cell_ids(db,*b)
        set_cell(db,*a,y)
        set_cell(db,*b,x)
    return {"ok": True}

@app.post("/api/plans/{plan_id}/apply")
def apply(plan_id: int, body: Apply):
    with connect(True) as db:
        plan = require(plan_rows(db),plan_id)
        catalog = dish_rows(db)
        days = 7 if plan["kind"] == "week" else 21
        expected = {(body.start+timedelta(days=i),s) for i in range(days) for s in ("lunch","dinner")}
        actual = {(i.date,i.slot) for i in body.items}
        if (not actual.issubset(expected) or len(body.items)!=len(actual)
                or Counter(i.dish_id for i in body.items)!=Counter(i for i in plan["dish_ids"] if not require(catalog,i)["archived"])
                or any(require(catalog,i.dish_id)["default_slot"] not in (i.slot,"any") for i in body.items)):
            raise HTTPException(422,"La previsualización no coincide con el plan")
        validate_window(body.start,body.start+timedelta(days=days-1))
        prune(db)
        if body.mode=='overwrite':
            db.execute('DELETE FROM menu WHERE date BETWEEN ? AND ?', (body.start.isoformat(),(body.start+timedelta(days=days-1)).isoformat()))
        count=0
        for i in body.items:
            if body.mode=="fill":
                if not cell_ids(db,i.date.isoformat(),i.slot):
                    set_cell(db,i.date.isoformat(),i.slot,[i.dish_id])
                    count+=1
            else:
                set_cell(db,i.date.isoformat(),i.slot,[i.dish_id])
                count+=1
        return {"applied":count}

def today_data(db, day):
    catalog=dish_rows(db)
    tomorrow=day+timedelta(days=1)
    result={"today": [], "tomorrow": []}
    for item in menu_rows(db,day,tomorrow):
        result["today" if item["date"]==day.isoformat() else "tomorrow"].append(item | {"dish":catalog[item["dish_id"]]})
    return result

@app.get("/api/today")
def today():
    with connect() as db:
        return today_data(db,datetime.now(ZoneInfo("Europe/Madrid")).date())

@app.get("/health")
def health():
    with connect() as db:
        db.execute("SELECT count(*) FROM dishes").fetchone()
    return {"status":"ok"}

@app.get("/", include_in_schema=False)
@app.get("/3semanas", include_in_schema=False)
@app.get("/semana/{week}", include_in_schema=False)
@app.get("/dia/{day}", include_in_schema=False)
def frontend():
    return FileResponse(STATIC / "index.html")

@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

app.mount("/static",StaticFiles(directory=STATIC,check_dir=False),name="static")
