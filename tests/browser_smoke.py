"""Run against the Docker Compose service; no Node or frontend build required."""
from playwright.sync_api import sync_playwright, expect

URL="http://127.0.0.1:8000"

def main():
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width,height,view in [(390,844,"week"),(844,390,"week"),(820,1180,"week"),(1180,820,"triweek")]:
            context=browser.new_context(viewport={"width":width,"height":height},has_touch=True,is_mobile=width<500)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(URL)
            expect(page.locator(".calendar")).to_have_class("calendar "+view)
            assert page.get_by_role("heading",name="Tu menú",exact=True).count()==0
            expect(page.get_by_role("button",name="Modo mover")).to_have_attribute("aria-pressed","false")
            expect(page.locator(".calendar .cell")).to_have_count(42 if view=="triweek" else 14)
            page.get_by_role("button",name="3 semanas",exact=True).click()
            expect(page.locator(".calendar .cell")).to_have_count(42)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_role("button",name="Día",exact=True).click()
            expect(page.locator(".calendar .cell")).to_have_count(2)
            page.get_by_role("button",name="Platos",exact=True).click()
            page.get_by_role("button",name="+ Nuevo",exact=True).click()
            dialog=page.locator("dialog[open]")
            name=f"Browser {width}x{height}"
            dialog.get_by_label("Nombre",exact=True).fill(name)
            dialog.get_by_role("button",name="Guardar",exact=True).click()
            expect(page.get_by_role("heading",name=name,exact=True)).to_be_visible()
            page.get_by_role("button",name="Menú",exact=True).click()
            page.locator(".calendar .cell").first.click()
            dialog=page.locator("dialog[open]")
            dialog.get_by_role("searchbox",name="Buscar plato").fill(name)
            dialog.get_by_role("button",name="Comida",exact=True).click()
            expect(dialog.get_by_role("button",name=name+" Ambas")).to_be_visible()
            dialog.get_by_role("button",name="Comida",exact=True).click()
            dialog.get_by_role("button",name="Cena",exact=True).click()
            expect(dialog.get_by_role("button",name=name+" Ambas")).to_be_visible()
            dialog.get_by_role("button",name=name+" Ambas").click()
            dialog.get_by_role("button",name="Guardar",exact=True).click()
            expect(page.locator(".calendar .cell").first).to_have_attribute("title",name)
            page.get_by_role("button",name="Modo mover").click()
            expect(page.get_by_role("button",name="Modo mover")).to_have_attribute("aria-pressed","true")
            page.locator(".calendar .cell").first.click()
            page.locator(".calendar .cell").last.click()
            expect(page.locator(".calendar .cell").last).to_have_attribute("title",name)
            page.get_by_role("button",name="Modo mover").click()
            page.get_by_role("button",name="Platos",exact=True).click()
            page.get_by_role("button",name="Archivar "+name,exact=True).click()
            expect(page.locator(".archived-section").get_by_role("heading",name=name,exact=True)).to_be_visible()
            page.get_by_role("button",name="Menú",exact=True).click()
            page.locator(".calendar .cell").first.click()
            dialog=page.locator("dialog[open]")
            dialog.get_by_role("searchbox",name="Buscar plato").fill(name)
            expect(dialog.locator(".picker-list .picker-row:not(.clear-choice)")).to_have_count(0)
            dialog.get_by_role("button",name="Cerrar").click()
            page.get_by_role("button",name="Platos",exact=True).click()
            page.get_by_role("button",name="Desarchivar "+name,exact=True).click()
            expect(page.get_by_role("button",name="Archivar "+name,exact=True)).to_be_visible()
            page.get_by_role("button",name="Menú",exact=True).click()
            previous=page.url
            page.locator(".calendar").dispatch_event("pointerdown",{"pointerId":1,"pointerType":"touch","isPrimary":True,"clientX":250,"clientY":200})
            page.locator(".calendar").dispatch_event("pointerup",{"pointerId":1,"pointerType":"touch","isPrimary":True,"clientX":100,"clientY":202})
            expect(page).not_to_have_url(previous)
            assert not errors,errors
            context.close()
        browser.close()

if __name__=="__main__":
    main()
