"""Exercise the production dashboard against the pinned SAMPOQ snapshot."""

import os
import tempfile
import threading
import time

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect, sync_playwright

from backend.main import app

BASE = "http://127.0.0.1:18118"


def check_workflow(page):
    page.goto(BASE)
    expect(page.get_by_text("45 disclosed relationships", exact=True)).to_be_visible()
    news = page.get_by_role("link", name="News & disruptions", exact=True)
    news.click()
    page.get_by_label("Headline").fill("Confirmed severe strike at Lithium Americas")
    page.get_by_role("button", name="Analyze news").click()
    page.get_by_role("button", name="View affected network").click()
    page.locator("#facility").select_option(label="General Motors Co")
    path = page.locator(".exposure-path")
    expect(path).to_contain_text("General Motors Co")
    expect(path.get_by_role("link")).to_have_attribute(
        "href", "https://www.sec.gov/Archives/edgar/data/1966983/000119312526115081/0001193125-26-115081-index.html"
    )
    search = page.get_by_placeholder("Company name or ticker")
    search.fill("General Motors")
    result = page.get_by_role("link", name="General Motors Co (GM)", exact=True)
    expect(result).to_be_visible()
    search.fill("GM")
    result.click()
    expect(page.get_by_text("Current ticker GM", exact=True)).to_be_visible()
    expect(page.locator("#facility")).to_have_value("SEC-0001467858")
    news.click()
    expect(page.get_by_text("No articles yet", exact=True)).to_be_visible()
    page.goto(BASE + "/?sec_ticker=NOT-REAL")
    expect(page.get_by_role("alert")).to_contain_text("Ticker is unavailable")
    page.get_by_role("link", name="Open default company").click()
    expect(page.get_by_text("Current ticker LAC", exact=True)).to_be_visible()


def main():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True))
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(GRAPH_SOURCE="sec", ATMOGRAPH_SEC_TICKER="LAC",
                          ATMOGRAPH_LEDGER=folder + "/review.sqlite3", GDELT_INTERVAL_SECONDS="0")
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18118, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"), headless=True)
                check_workflow(browser.new_page(viewport={"width": 1440, "height": 900}))
                browser.close()
            print("SEC browser review passed: filing-backed route, company search, isolated ledgers, and unknown ticker recovery.")
        finally:
            server.should_exit = True
            thread.join(15)


if __name__ == "__main__":
    main()
