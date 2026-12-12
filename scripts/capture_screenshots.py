"""Capture the report/demo screenshots by driving the real UI in Chrome.

    python scripts/capture_screenshots.py   (server must be running on :8000)

Writes deliverables/screenshots/*.png. Uses the system Chrome via Playwright
(no browser download needed). The marking screenshot uses a throwaway session
that is deleted afterwards, so the demo database is left untouched.
"""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "deliverables" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

res = requests.post(BASE + "/api/sessions", json={
    "course_id": 1, "date": "2026-12-12",
    "start_time": datetime.now().strftime("%H:%M:%S") + "S", "room": "Lab 3",
})
sid = res.json()["id"]
print("shot session", sid)

group1 = str(ROOT / "dataset/test/IMG-20261210-WA0015.jpg")
group2 = str(ROOT / "dataset/test/IMG-20261210-WA0020.jpg")
print_photo = str(ROOT / "runs/spoof_images/print/IMG-20261210-WA0015.jpg")


def shot(page, name):
    page.wait_for_timeout(1200)
    page.screenshot(path=str(OUT / name))
    print("shot", name)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    page = browser.new_page(viewport={"width": 1600, "height": 1050})
    page.goto(BASE + "/", wait_until="networkidle"); shot(page, "01_dashboard.png")
    page.goto(BASE + "/students", wait_until="networkidle"); shot(page, "02_students.png")
    page.goto(BASE + "/sessions", wait_until="networkidle"); shot(page, "03_courses_sessions.png")

    page.goto(BASE + f"/mark?session={sid}", wait_until="networkidle"); shot(page, "04_mark_photos_empty.png")
    page.set_input_files("input[type='file'][multiple]", [group1, group2])
    page.wait_for_timeout(800)
    page.get_by_role("button", name="Mark 2 photos").click()
    page.get_by_text("Faces detected").wait_for(timeout=30000)
    page.wait_for_timeout(1500); shot(page, "05_mark_result.png")

    page.goto(BASE + f"/mark?mode=manual&session={sid}", wait_until="networkidle"); shot(page, "06_mark_manual.png")
    page.goto(BASE + f"/mark?mode=live&session={sid}", wait_until="networkidle"); shot(page, "07_mark_live.png")

    page.goto(BASE + "/liveness", wait_until="networkidle"); shot(page, "08_liveness.png")
    page.set_input_files("input[type='file']", print_photo)
    page.wait_for_timeout(600)
    page.get_by_role("button", name="Check photo").click()
    page.get_by_text("Printed photo suspected").wait_for(timeout=30000)
    page.wait_for_timeout(1000); shot(page, "09_liveness_print_verdict.png")

    page.goto(BASE + "/liveness", wait_until="networkidle")
    page.set_input_files("input[type='file']", group1)
    page.wait_for_timeout(600)
    page.get_by_role("button", name="Check photo").click()
    page.get_by_text("Real person").first.wait_for(timeout=30000)
    page.wait_for_timeout(1000); shot(page, "10_liveness_real_verdict.png")

    page.goto(BASE + "/review", wait_until="networkidle"); shot(page, "11_review.png")
    page.goto(BASE + "/results", wait_until="networkidle"); page.wait_for_timeout(1500); shot(page, "12_evaluation.png")
    browser.close()

conn = sqlite3.connect(ROOT / "attendance.db")
conn.execute("DELETE FROM attendance WHERE session_id=?", (sid,))
conn.execute("DELETE FROM sessions WHERE id=?", (sid,))
conn.commit(); conn.close()
print("cleaned shot session; screenshots in", OUT)
