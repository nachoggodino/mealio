"""Verify install metadata, decoded PNG sizes, service worker and offline behavior."""
import argparse
from playwright.sync_api import sync_playwright, expect

def check(url,demo):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        context=browser.new_context(color_scheme="dark",viewport={"width":390,"height":844})
        page=context.new_page()
        page.goto(url)
        expect(page.locator("html")).to_have_attribute("data-theme","dark")
        expect(page.get_by_role("button",name="Tema oscuro",exact=True)).to_have_attribute("aria-pressed","true")
        assert page.evaluate("window.isSecureContext")
        manifest=page.request.get(url+"/static/manifest.webmanifest").json()
        assert manifest["display"]=="standalone" and manifest["start_url"]=="/" and manifest["scope"]=="/"
        assert {(i["sizes"],i["purpose"]) for i in manifest["icons"]}=={("192x192","any"),("512x512","any"),("512x512","maskable")}
        for icon in manifest["icons"]+[{"src":"/static/icons/apple-touch-icon.png","sizes":"180x180"},{"src":"/static/icons/favicon-32.png","sizes":"32x32"}]:
            dimensions=page.evaluate("""async src=>{const img=new Image();img.src=src;await img.decode();return [img.naturalWidth,img.naturalHeight]}""",icon["src"])
            assert dimensions==[int(v) for v in icon["sizes"].split("x")],icon
        expect(page.locator('link[rel="apple-touch-icon"]')).to_have_attribute("href","/static/icons/apple-touch-icon.png")
        expect(page.locator('link[rel="icon"][type="image/svg+xml"]')).to_have_attribute("href","/static/icons/favicon.svg")
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("navigator.serviceWorker.controller !== null")
        if demo:
            page.get_by_role("button",name="Platos",exact=True).click()
            expect(page.get_by_role("heading",name="Pollo al curry",exact=True)).to_be_visible()
        context.set_offline(True)
        page.reload(wait_until="domcontentloaded")
        expect(page.locator(".calendar")).to_have_class("calendar week")
        if demo:
            page.get_by_role("button",name="Platos",exact=True).click()
            expect(page.get_by_role("heading",name="Pollo al curry",exact=True)).to_be_visible()
        else:
            assert page.evaluate("fetch('/api/dishes').then(()=>false,()=>true)"),"The API must not be cached"
        context.close()
        browser.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--demo",action="store_true")
    args=parser.parse_args()
    check(args.url,args.demo)
