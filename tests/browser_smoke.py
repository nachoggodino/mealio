"""Run against the Docker Compose service; no Node or frontend build required."""
from playwright.sync_api import sync_playwright, expect

URL="http://127.0.0.1:8000"

def main():
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width,height,view in [(390,844,"week"),(844,390,"week"),(820,1180,"week"),(1180,820,"triweek")]:
            context=browser.new_context(viewport={"width":width,"height":height},has_touch=True,is_mobile=width<500,color_scheme="light",reduced_motion="reduce")
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(URL)
            expect(page.locator(".calendar")).to_have_class("calendar "+view)
            assert page.get_by_role("heading",name="Tu menú",exact=True).count()==0
            root=page.locator("html")
            dark=page.get_by_role("button",name="Tema oscuro",exact=True)
            light=page.get_by_role("button",name="Tema claro",exact=True)
            expect(page.locator(".theme-switch button")).to_have_count(2)
            expect(light).to_have_attribute("aria-pressed","true")
            page.emulate_media(color_scheme="light")
            dark.click()
            expect(root).to_have_attribute("data-theme","dark")
            expect(root).to_have_css("color-scheme","dark")
            expect(page.locator("body")).to_have_css("background-color","rgb(27, 25, 23)")
            page.reload()
            expect(dark).to_have_attribute("aria-pressed","true")
            expect(root).to_have_attribute("data-theme","dark")
            page.emulate_media(color_scheme="dark")
            light.click()
            expect(root).to_have_attribute("data-theme","light")
            expect(root).to_have_css("color-scheme","light")
            expect(page.locator("body")).to_have_css("background-color","rgb(248, 245, 239)")
            page.emulate_media(color_scheme="light")
            expect(root).to_have_attribute("data-theme","light")
            page.reload()
            expect(light).to_have_attribute("aria-pressed","true")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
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
            dialog.get_by_role("button",name="Pollo",exact=True).click()
            expect(dialog.get_by_role("button",name="Pollo",exact=True)).to_have_attribute("aria-pressed","true")
            dialog.get_by_role("button",name="Pescado",exact=True).click()
            expect(dialog.get_by_role("button",name="Pollo",exact=True)).to_have_attribute("aria-pressed","false")
            dialog.get_by_role("button",name="Pescado",exact=True).click()
            expect(dialog.get_by_role("button",name="Pescado",exact=True)).to_have_attribute("aria-pressed","false")
            dialog.get_by_role("button",name="Guardar",exact=True).click()
            expect(page.get_by_role("heading",name=name,exact=True)).to_be_visible()
            page.get_by_role("button",name="Menú",exact=True).click()
            page.locator(".calendar .cell").first.click()
            dialog=page.locator("dialog[open]")
            expect(dialog.get_by_role("searchbox",name="Buscar plato")).not_to_be_focused()
            # Simulate the smaller visual viewport produced by a mobile keyboard.
            if width<500:
                page.set_viewport_size({"width":width,"height":420})
            # Wait for the actual visual viewport dimensions, rather than a fixed delay.
            # Reduced motion isolates layout from the dialog entry animation.
            page.wait_for_function("""() => {
                const dialog=document.querySelector('.meal-picker[open]');
                const viewport=window.visualViewport;
                return dialog && Math.abs(parseFloat(dialog.style.getPropertyValue('--picker-vh'))-(viewport?.height??innerHeight))<1 &&
                    Math.abs(parseFloat(dialog.style.getPropertyValue('--picker-offset'))-(viewport?.offsetTop??0))<1;
            }""")
            before=dialog.bounding_box()
            dialog.get_by_role("searchbox",name="Buscar plato").fill(name)
            expect(dialog.locator(".picker-list .picker-row:not(.clear-choice)")).to_have_count(1)
            after=dialog.bounding_box()
            assert abs(before["y"]-after["y"])<2 and abs(before["height"]-after["height"])<2, (width,height,before,after)
            dialog.get_by_role("button",name="Comida",exact=True).click()
            expect(dialog.get_by_role("button",name="Comida",exact=True)).to_have_attribute("aria-pressed","true")
            # The background transitions for 150 ms; use Playwright's retrying CSS assertion.
            primary_color="rgb(255, 136, 75)" if page.evaluate("document.documentElement.dataset.theme === 'dark'") else "rgb(205, 70, 20)"
            expect(dialog.get_by_role("button",name="Comida",exact=True)).to_have_css("background-color",primary_color)
            if width<500:
                page.set_viewport_size({"width":width,"height":height})
            expect(dialog.get_by_role("button",name=name+" Ambas")).to_be_visible()
            dialog.get_by_role("button",name="Comida",exact=True).click()
            expect(dialog.get_by_role("button",name="Comida",exact=True)).to_have_css("background-color","rgba(0, 0, 0, 0)")
            dialog.get_by_role("button",name="Cena",exact=True).click()
            expect(dialog.get_by_role("button",name="Cena",exact=True)).to_have_css("background-color",primary_color)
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
            cell=page.locator(".calendar .cell").last
            cell.click()
            picker=page.locator(".meal-picker[open]")
            picker.get_by_role("button",name="Seleccionar dos platos").click()
            expect(picker.get_by_role("button",name="Seleccionar dos platos")).to_have_attribute("aria-pressed","true")
            picker.get_by_role("button",name="Crear nuevo").click()
            editor=page.locator('dialog[x-ref="dishDialog"][open]')
            event_name="Evento "+name
            editor.get_by_label("Nombre",exact=True).fill(event_name)
            editor.get_by_text("Evento",exact=True).click()
            editor.get_by_role("button",name="Guardar",exact=True).click()
            expect(cell).to_have_attribute("title",name+" + "+event_name)
            cell.click()
            expect(picker.get_by_role("button",name="Seleccionar dos platos")).to_have_attribute("aria-pressed","true")
            picker.get_by_role("button",name="Seleccionar dos platos").click()
            picker.get_by_role("button",name="Guardar",exact=True).click()
            expect(cell).to_have_attribute("title",name)
            previous=page.url
            page.locator(".calendar").dispatch_event("pointerdown",{"pointerId":1,"pointerType":"touch","isPrimary":True,"clientX":250,"clientY":200})
            page.locator(".calendar").dispatch_event("pointerup",{"pointerId":1,"pointerType":"touch","isPrimary":True,"clientX":100,"clientY":202})
            expect(page).not_to_have_url(previous)
            assert not errors,errors
            context.close()
        browser.close()

if __name__=="__main__":
    main()
