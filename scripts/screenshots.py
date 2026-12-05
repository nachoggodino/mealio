"""Capture actual Mealio UI with disposable demo data; never use a real database."""
import json
import shutil
from pathlib import Path
from urllib.request import Request, urlopen
from playwright.sync_api import sync_playwright, expect

URL = "http://127.0.0.1:8000"
OUT = Path("screenshots")
OUT.mkdir(exist_ok=True)
START = "2026-12-07"

def api(path, body=None, method=None):
    req = Request(URL + "/api" + path, data=None if body is None else json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"}, method=method)
    with urlopen(req) as response:
        return json.load(response)

def seed():
    if api("/dishes"):
        raise RuntimeError("Use an empty demo database")
    records = [
        ("Lentejas estofadas", "lunch", ["Legumbres"], []),
        ("Pollo al curry", "lunch", ["Arroz", "Pollo"], [("Pechuga de pollo", 12)]),
        ("Pasta al pesto", "lunch", ["Pasta"], []),
        ("Salmón al horno", "lunch", ["Pescado"], [("Lomos de salmón", 10)]),
        ("Arroz con verduras", "lunch", ["Vegetariano"], []),
        ("Albóndigas caseras", "lunch", ["Carne"], [("Carne picada", 12)]),
        ("Paella de verduras", "lunch", ["Arroz"], []),
        ("Tortilla de patatas", "dinner", ["Huevos"], []),
        ("Crema de calabaza", "dinner", ["Verduras"], []),
        ("Tacos de pollo", "dinner", ["Rápido"], [("Pollo", 8)]),
        ("Ensalada de burrata", "dinner", ["Ensaladas"], []),
        ("Pizza casera", "dinner", ["Horno"], []),
        ("Merluza con patatas", "dinner", ["Pescado"], [("Merluza", 12)]),
        ("Sándwich de aguacate", "dinner", ["Rápido"], []),
        ("Comer fuera", "any", [], []),
        ("Cena con amigos", "any", [], []),
    ]
    ids = []
    for name, slot, tags, ingredients in records:
        ids.append(api("/dishes", {"name": name, "kind": "event" if name in ("Comer fuera","Cena con amigos") else "meal",
            "default_slot": slot, "category": {"Pescado":"fish","Pollo":"chicken","Carne":"meat","Vegetariano":"vegetarian","Verduras":"vegetarian","Legumbres":"vegetarian","Ensaladas":"vegetarian"}.get(next((t for t in tags if t in ("Pescado","Pollo","Carne","Vegetariano","Verduras","Legumbres","Ensaladas")),"")), "ingredients": [{"name": n, "needs_defrost": True, "defrost_hours": h} for n,h in ingredients]})["id"])
    selection = ids[:7]*3 + ids[7:14]*2 + ids[7:12] + ids[14:]
    plan = api("/plans", {"name": "Menú de diciembre", "kind": "triweek", "dish_ids": selection})
    preview = api("/plans/generate", {"start": START, "kind": "triweek", "dish_ids": selection})
    api(f"/plans/{plan['id']}/apply", {"start": START, "mode":"overwrite", "items":preview["items"]})
    api("/menu/2026-12-07/lunch", {"dish_id":ids[1]}, "PUT")
    api("/menu/2026-12-07/dinner", {"dish_id":ids[12]}, "PUT")
    api("/plans", {"name": "Semana de clásicos", "kind": "week", "dish_ids": ids[:14]})

def capture():
    seed()
    with sync_playwright() as p:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        def page_for(width,height,theme="light"):
            context=browser.new_context(viewport={"width":width,"height":height},device_scale_factor=1,has_touch=True,color_scheme=theme,reduced_motion="reduce")
            page=context.new_page()
            page.goto(URL+"/semana/2026-W50")
            expect(page.locator("body")).not_to_have_attribute("x-cloak","")
            expect(page.locator(".calendar .cell").first).not_to_have_attribute("title","Sin asignar")
            return page
        def shot(page,name):
            page.wait_for_timeout(350)
            page.screenshot(path=str(OUT/(name+".png")),full_page=True,animations="disabled")
        def button(page,name):
            page.get_by_role("button",name=name,exact=True).click()
        def tri(page):
            button(page,"3 semanas")
            expect(page.locator(".calendar .cell")).to_have_count(42)
            expect(page.locator(".calendar .cell").first).not_to_have_attribute("title","Sin asignar")
        def daily(page):
            button(page,"Día")
            expect(page.locator(".calendar .cell")).to_have_count(2)
        mobile=page_for(390,844)
        shot(mobile,"01-mobile-week")
        tri(mobile); shot(mobile,"02-mobile-three-weeks")
        daily(mobile); shot(mobile,"03-mobile-day")
        mobile.locator(".calendar .cell").first.click()
        expect(mobile.locator("dialog[open]")).to_be_visible()
        shot(mobile,"04-mobile-meal-detail")
        mobile.locator("dialog[open]").get_by_role("button",name="Comida",exact=True).click()
        shot(mobile,"16-mobile-meal-picker-filter")
        mobile.locator("dialog[open]").get_by_role("button",name="Cerrar").click()
        button(mobile,"Platos"); shot(mobile,"05-mobile-dishes")
        mobile.locator(".catalog .entry").filter(has_text="Pollo al curry").get_by_role("button",name="Editar").click()
        shot(mobile,"06-mobile-dish-editor")
        mobile.locator("dialog[open]").get_by_role("button",name="Cerrar").click()
        button(mobile,"Planes"); shot(mobile,"07-mobile-plans")
        mobile.locator(".catalog .entry").filter(has_text="Menú de diciembre").get_by_role("button",name="Editar").click()
        shot(mobile,"08-mobile-plan-editor")
        mobile.locator("dialog[open]").get_by_role("button",name="Cerrar").click()
        mobile.locator(".catalog .entry").filter(has_text="Menú de diciembre").get_by_role("button",name="Aplicar").click()
        button(mobile,"Previsualizar reparto")
        expect(mobile.get_by_role("button",name="Regenerar reparto")).to_be_visible()
        shot(mobile,"09-mobile-plan-preview")
        tablet=page_for(1180,820)
        tri(tablet); shot(tablet,"10-tablet-landscape-three-weeks")
        button(tablet,"Modo mover")
        tablet.locator(".calendar .cell").first.click()
        shot(tablet,"11-tablet-move-mode")
        portrait=page_for(820,1180)
        shot(portrait,"12-tablet-portrait-week")
        dark=page_for(1180,820,"dark")
        tri(dark); shot(dark,"13-tablet-dark-three-weeks")
        darkmobile=page_for(390,844,"dark")
        daily(darkmobile); shot(darkmobile,"14-mobile-dark-day")
        horizontal=page_for(844,390)
        shot(horizontal,"15-mobile-landscape-week")
        browser.close()

if __name__=="__main__":
    capture()
