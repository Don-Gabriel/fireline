"""Exercise the exported desk in an isolated, offline browser and capture native-resolution film assets.

Run from the repository root after a web build. No desktop recording and no persistent incidents.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "outputs/demo"
OUT.mkdir(parents=True, exist_ok=True)


@contextmanager
def desk():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        os.environ.update(FIRELINE_DB=str(Path(tmp)/"exercise.sqlite"), FIRELINE_OFFLINE="1",
                          FIRELINE_LIVE_CACHE=str(Path(tmp)/"weather.json"), FIRELINE_FIRMS_CACHE=str(Path(tmp)/"firms.json"),
                          FIRELINE_PUBLIC_URL=url, FIRELINE_SHARE_DESK="0")
        server = uvicorn.Server(uvicorn.Config("fireline.server:app", log_level="error", access_log=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        worker.start()
        try:
            for _ in range(600):
                if server.started:
                    break
                if not worker.is_alive():
                    raise RuntimeError("server exited")
                time.sleep(.1)
            if not server.started:
                raise RuntimeError("server start timed out")
            yield url
        finally:
            server.should_exit = True
            worker.join(15)


def exercise(browser, url):
    p = browser.new_page(viewport={"width":1536, "height":720}, device_scale_factor=2.5,
                         reduced_motion="reduce", timezone_id="Asia/Kolkata")
    p.set_default_timeout(85000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    def shot(name, anchor=None, offset=25):
        if anchor is not None:
            anchor.first.evaluate("(el,y)=>window.scrollBy(0,el.getBoundingClientRect().top-y)", offset)
        else:
            p.evaluate("window.scrollTo(0,0)")
        p.evaluate("document.fonts.ready")
        p.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        p.screenshot(path=OUT/(name+".jpg"), quality=96, animations="disabled")
        if not name.startswith("frame"): print("captured", name, flush=True)
    button = lambda s: p.get_by_role("button", name=s, exact=True)
    def view(name):
        """Open a view from the masthead; some sit in a menu."""
        item = p.get_by_role("navigation", name="Views").get_by_role("button", name=name, exact=True)
        if not item.is_visible():
            button("Outlook" if name in ("Daily bulletin", "Where fire is likely") else "Experiments").click()
        item.click()
    p.goto(url)
    p.locator('section[aria-label="The order"]').wait_for()
    shot("start")
    view("Daily bulletin")
    panel = p.locator("figure:visible").first
    panel.wait_for()
    shot("risk", panel, 125)
    p.get_by_role("group", name="Bulletin date").get_by_role("radio").last.check(force=True)
    shot("tomorrow", panel, 125)
    view("Plan an incident")
    p.get_by_text("Type a position", exact=True).click()
    p.get_by_label("Latitude, ° N").first.fill("11.56")
    p.get_by_label("Longitude, ° E").first.fill("76.64")
    with p.expect_response(lambda r: "/api/run" in r.url and r.request.method == "POST") as res:
        button("Go").click()
    assert res.value.ok, res.value.text()
    p.get_by_text("Marked on the region map",exact=True).first.wait_for()
    shot("pin")
    for h in (1,2,4,8):
        button("Map options").click()
        shade = p.get_by_role("switch", name=re.compile("Shade where"))
        if shade.get_attribute("aria-checked") != "true":
            shade.click()
        p.get_by_role("radio", name=str(h)+" h", exact=True).check(force=True)
        p.keyboard.press("Escape")
        shade.wait_for(state="hidden")
        shot("forecast"+str(h),p.locator('section[aria-label="The order"]'))
    open_button = p.get_by_role("button", name=re.compile("Open the incident with"))
    open_button.wait_for()
    shot("units", open_button, 610)
    with p.expect_response(lambda r: r.url.endswith("/api/incidents") and r.request.method=="POST") as ticket:
        open_button.click()
    assert ticket.value.ok, ticket.value.text()
    inc = ticket.value.json()["incident"]["id"]
    path = f"/api/incidents/{inc}"
    field = p.locator("#rep-at")
    field.wait_for()
    shot("incident")
    shot("phone-list",p.get_by_text("Report from the field",exact=True),600)
    for lang in ("en", "ta"):
        mobile = browser.new_page(viewport={"width":390, "height":855},device_scale_factor=3, reduced_motion="reduce")
        response = mobile.goto(f"{url}/order/{inc}/1?lang={lang}")
        assert response.ok
        assert mobile.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert mobile.locator("html").get_attribute("lang")==lang
        mobile.screenshot(path=OUT/("order-"+lang+".jpg"),quality=97)
        mobile.close()
    for suffix in ("order.pdf","order.txt","lines.geojson","lines.kml"):
        r = p.request.get(url+path+"/"+suffix)
        assert r.ok and len(r.body())>25, suffix
    field.fill("80")
    p.locator("#rep-text").fill("Wind update from the field")
    shot("input",field,320)
    with p.expect_response(lambda r: r.url.endswith(path+"/reports")) as report:
        button("Enter the report and re-plan").click()
    assert report.value.ok, report.value.text()
    assert len(report.value.json()["incident"]["orders"])==2
    p.get_by_text("Order 2 issued",exact=True).wait_for()
    shot("updated",p.get_by_text("Order 2 issued",exact=True),380)
    button("Close the incident").click()
    button("Close it for good").click()
    p.get_by_role("link",name="After-action report").wait_for()
    assert p.request.get(url+path).json()["incident"]["closed"]
    shot("closed")
    p.goto(url+path+"/report")
    shot("report")
    p.goto(url)
    p.locator('section[aria-label="The order"]').wait_for()
    view("The evidence")
    item=p.get_by_text("How the crews spent their time",exact=True)
    item.wait_for()
    shot("evidence", item)
    view("Compare three responses")
    slider = p.locator('input[type=range][aria-label="Time after the fire starts"]:visible')
    slider.wait_for()
    header=p.locator("article:visible").first
    header.wait_for()
    end=int(slider.get_attribute("max"))
    assert end>0
    for step in range(end+1):
        slider.evaluate("""(el,s)=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,s);
          el.dispatchEvent(new Event("input",{bubbles:true}));el.dispatchEvent(new Event("change",{bubbles:true}))}""",step)
        assert int(slider.input_value())==step
        shot(f"frame{step:03}",header,32)
    if errors: raise RuntimeError(errors)
    (OUT/"verified.json").write_text(json.dumps(dict(steps=end,orders=2,closed=True,exports=4,languages=["en","ta"])))
    print("Offline journey complete, comparison steps",end)


if __name__ == "__main__":
    with desk() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel=os.environ.get("FIRELINE_BROWSER","chrome"))
        try:
            exercise(browser,url)
        finally:
            browser.close()
