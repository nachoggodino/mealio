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
            expect(page.get_by_role("button",name="↔ Mover")).to_have_attribute("aria-pressed","false")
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
            dialog.get_by_label("Plato o evento").select_option(label=name)
            dialog.get_by_role("button",name="Guardar",exact=True).click()
            expect(page.locator(".calendar .cell").first).to_have_attribute("title",name)
            page.get_by_role("button",name="↔ Mover").click()
            expect(page.get_by_role("button",name="↔ Mover")).to_have_attribute("aria-pressed","true")
            page.locator(".calendar .cell").first.click()
            page.locator(".calendar .cell").last.click()
            expect(page.locator(".calendar .cell").last).to_have_attribute("title",name)
            assert not errors,errors
            context.close()
        browser.close()

if __name__=="__main__":
    main()
