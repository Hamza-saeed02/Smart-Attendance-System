"""Verify the built React SPA is served by the FastAPI app.

Prereq: `npm --prefix web run build` and `uvicorn server.app:app --port 8000`.

    python scripts/smoke_ui.py
"""

import re
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"


def get(path):
    return urllib.request.urlopen(BASE + path)


def main():
    failures = []

    def check(name, condition, detail=""):
        print(("PASS " if condition else "FAIL ") + name + (" :: " + str(detail) if detail else ""))
        if not condition:
            failures.append(name)

    html = get("/").read().decode()
    check("SPA index served", '<div id="root">' in html, len(html))
    check("title set", "<title>Attend" in html)

    match = re.search(r'src="(/assets/[^"]+\.js)"', html)
    check("hashed bundle linked", bool(match), match.group(1) if match else "")
    if match:
        response = get(match.group(1))
        body = response.read()
        check("bundle served", response.status == 200 and len(body) > 100_000, len(body))

    css = re.search(r'href="(/assets/[^"]+\.css)"', html)
    if css:
        response = get(css.group(1))
        check("stylesheet served", response.status == 200, len(response.read()))

    for route in ("/mark", "/review", "/students", "/sessions", "/liveness", "/results"):
        response = get(route)
        body = response.read().decode()
        check(f"spa route {route}", response.status == 200 and '<div id="root">' in body)

    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
