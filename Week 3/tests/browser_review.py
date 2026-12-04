"""Production UI smoke test and IC-SPLC browser timings. Run from the project root."""
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from contextlib import ExitStack
from uuid import uuid4
from neo4j import GraphDatabase
from unittest.mock import patch

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright, expect

from backend.main import app

BASE = "http://127.0.0.1:18117"
TWO_FRAMES = "() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(performance.now()))))"


def check_workflow(page):
    page.goto(BASE)
    page.set_viewport_size({"width":390,"height":844})
    page.locator('nav a[href="#network"]').click()
    expect(page.locator(".react-flow__node")).to_have_count(4)
    page.get_by_role("button",name="Fit entire network").click()
    expect(page.locator(".react-flow__node")).to_have_count(9)
    page.set_viewport_size({"width":1440,"height":900})
    page.get_by_role("link",name="News & disruptions").click()
    page.get_by_label("Headline").fill("Confirmed severe strike at Rotterdam Port for three days")
    page.get_by_label("Article text you have permission to use").fill("Browser review " + uuid4().hex[:8])
    page.get_by_role("button",name="Analyze news").click()
    expect(page.get_by_text("Analysis saved.")).to_be_visible()
    page.route("**/api/news/fetch",lambda route:route.fulfill(status=504,json={"detail":"GDELT timed out."}))
    page.get_by_role("button",name="Refresh GDELT news").click()
    expect(page.get_by_role("alert")).to_contain_text("Showing previously loaded articles")
    page.get_by_role("button",name="View affected network").first.click()
    affected = page.get_by_role("checkbox",name="Affected facilities only")
    expect(affected).to_be_checked()
    expect(page.locator(".react-flow__node")).to_have_count(6)
    affected.uncheck()
    expect(page.locator(".react-flow__node")).to_have_count(9)
    affected.check()
    expect(page.locator("#facility")).to_have_value("PORT-RTM")
    page.screenshot(path="test-results/rotterdam-review.png",full_page=True)
    expect(page.locator(".details").get_by_text("Maritime transport · disrupted",exact=False)).to_be_visible()
    page.locator('[data-id="SUP-03"]').click()
    expect(page.locator("#facility")).to_have_value("SUP-03")
    expect(page.locator(".details").get_by_text("Electronics · exposed",exact=False)).to_be_visible()
    expect(page.get_by_text("Potentially exposed through Port of Rotterdam.")).to_be_visible()
    expect(page.locator(".facility-evidence")).to_contain_text("Confirmed severe strike at Rotterdam Port")
    page.get_by_label("Find facility").fill("Port of Rotterdam")
    expect(page.locator(".react-flow__node")).to_have_count(1)
    print("Browser: analyze, affected network, node click, direct/exposed status and search passed.")


def benchmark(browser, size):
    payload = json.loads(Path(f"test-results/ic-{size}.json").read_bytes())
    page = browser.new_page(viewport={"width":1440,"height":900})
    page.add_init_script("""window.reviewLongTasks=[]; new PerformanceObserver(list=>{
        for(const e of list.getEntries()) window.reviewLongTasks.push(e.duration)
    }).observe({type:'longtask',buffered:true})""")
    page.route("**/api/graph",lambda route: route.fulfill(json=payload))
    page.route("**/api/nodes/**",lambda route: route.fulfill(json={"connected":[],"recent":[],"upstream":{},"downstream":{}}))
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(BASE+"/#network")
    page.locator(".react-flow__node:visible").first.wait_for()
    first = page.evaluate(TWO_FRAMES)
    assert page.locator(".react-flow__edge").count() > 0, "No directed edges in the viewport"
    count = page.locator(".react-flow__node").count()
    def measure(action):
        start = page.evaluate("performance.now()")
        action()
        return round(page.evaluate(TWO_FRAMES)-start)
    zoom = measure(lambda:page.locator(".react-flow__controls-zoomin").click())
    def pan():
        box = page.locator(".map-canvas").bounding_box()
        x,y = box["x"]+40, box["y"]+40
        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+90,y+30,steps=4);page.mouse.up()
    pan_ms = measure(pan)
    def overview():
        page.get_by_role("button",name="Fit entire network").click()
        page.get_by_label("Complete network overview").wait_for()
    overview_ms = measure(overview)
    def search():
        page.get_by_label("Find facility").fill(payload["nodes"][0]["name"])
        page.wait_for_function("document.querySelectorAll('.react-flow__node').length > 0 && document.querySelectorAll('.react-flow__node').length < 150")
    search_ms = measure(search)
    longest = page.evaluate("Math.max(0,...window.reviewLongTasks)")
    page.close()
    assert not errors, errors
    return dict(nodes=size,edges=len(payload["edges"]),mounted=count,first_view_ms=round(first),
                longest_task_ms=round(longest),zoom_ms=zoom,pan_ms=pan_ms,full_overview_ms=overview_ms,search_ms=search_ms)


def main():
    # This executable only uses a disposable localhost server for the optional Neo4j run.
    app.mount("/", StaticFiles(directory="frontend/dist",html=True),name="review-ui")
    with ExitStack() as stack, tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{"GRAPH_SOURCE":"sample","ATMOGRAPH_LEDGER":folder+"/ledger.sqlite3","GDELT_INTERVAL_SECONDS":"0"}):
        if os.getenv("REVIEW_LOCAL_NEO4J") == "1":
            stack.enter_context(patch("backend.main.configure",return_value="neo4j"))
            stack.enter_context(patch("backend.main.open_driver",side_effect=lambda:GraphDatabase.driver("bolt://127.0.0.1:17687")))
        server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=18117,log_level="warning"))
        thread = threading.Thread(target=server.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            assert server.started
            with sync_playwright() as p:
                browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"),headless=True)
                print("Browser",browser.version,flush=True)
                page=browser.new_page(viewport={"width":1440,"height":900})
                check_workflow(page)
                page.close()
                results=[]
                for size in (1000,3000,5000):
                    row=benchmark(browser,size)
                    results.append(row)
                    print(row,flush=True)
                Path("test-results/timings.json").write_text(json.dumps(results,indent=2))
                browser.close()
        finally:
            server.should_exit=True
            thread.join(15)


if __name__ == "__main__":
    main()
