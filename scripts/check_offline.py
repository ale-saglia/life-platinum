"""Run a real browser against a disposable local instance. No deployment data is used."""

import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


def exercise(page, base, key, server):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.set_default_timeout(8000)
    page.goto(base + "/")

    def fill(name, value):
        page.locator(f'[name="{name}"]').first.fill(value)

    def submit(name):
        with page.expect_navigation():
            page.get_by_role("button", name=name, exact=True).click()

    def visit(path):
        page.goto(base + path)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    fill("login", "offline-test")
    fill("display_name", "Offline test")
    fill("setup_key", key)
    fill("password", secrets.token_urlsafe(24))
    submit("Crea account")
    page.evaluate("navigator.serviceWorker.ready")
    visit("/settings")
    page.get_by_role("button", name="Attiva offline").click()
    page.get_by_text("Disattiva e rimuovi la copia").wait_for()
    cached = page.evaluate("""async () => (await Promise.all((await caches.keys()).map(async key =>
        (await (await caches.open(key)).keys()).map(r=>new URL(r.url).pathname)))).flat()""")
    assert "/offline" in cached and all(p.startswith("/static/") or p == "/offline" for p in cached)
    page.context.set_offline(True)
    visit("/")
    page.locator("#local-view .hero").wait_for()
    visit("/collections/new")
    fill("name", "Offline collection")
    submit("Salva collezione")
    page.get_by_role("link", name="Offline collection").click()
    page.get_by_role("link", name="Nuovo trofeo").click()
    fill("title", "Offline route")
    fill("criterion", "Visit three lakes")
    page.locator('select[name="type"]').select_option("count")
    fill("target", "3")
    submit("Salva trofeo")
    page.locator(".row", has_text="Offline route").click()
    fill("delta", "2")
    submit("Aggiungi progresso")
    page.reload()
    page.locator(".row", has_text="2 / 3").wait_for()
    page.locator(".row", has_text="Offline route").click()
    page.locator('input[name="delta"]').first.wait_for()
    submit("Aggiungi progresso")
    visit("/achievements/new")
    fill("title", "Offline manual")
    fill("criterion", "Sing on stage")
    submit("Salva trofeo")
    page.locator(".row", has_text="Offline manual").click()
    page.locator('[name="confirmed"]').first.check()
    submit("Sblocca trofeo")
    page.wait_for_function("document.querySelector('#pending').childElementCount===7")
    page.set_viewport_size({"width": 1280, "height": 920})
    visit("/")
    page.locator("#local-view .hero").wait_for()
    page.context.set_offline(False)

    def synchronized():
        for _ in range(120):
            state = page.evaluate("async () => await LifeSync.current()")
            if not state["queue"]:
                return state["board"]
            page.wait_for_timeout(150)
        raise AssertionError((errors, state["queue"][0].get("error")))

    board = synchronized()
    assert board["stats"]["unlocked"] == 2 and len(board["history"]) == 3, board["stats"]
    assert len(board["collections"]) == 2 and len(board["achievements"]) == 2
    # The browser still has connectivity while the application process stalls.
    server.send_signal(signal.SIGSTOP)
    try:
        visit("/")
        page.locator("#local-view .hero").wait_for(timeout=4000)
        assert page.evaluate("navigator.onLine")
    finally:
        server.send_signal(signal.SIGCONT)
    page.get_by_text("Apri online", exact=True).wait_for()

    trophy = next(a for a in board["achievements"] if a["target"])
    path = "/achievements/" + trophy["id"]
    visit(path)
    # Drop a successful POST response before the page can read its receipt.
    page.evaluate("""() => {
        const send = window.fetch;
        window.fetch = async (...args) => {
            const response = await send(...args);
            if (args[0] === '/api/v1/offline' && args[1].method === 'POST' && response.ok) {
                window.fetch = send;
                sessionStorage.setItem('test-lost', 'true');
                throw new TypeError('Response lost');
            }
            return response;
        };
    }""")
    page.get_by_text("Correggi un errore", exact=True).click()
    fill("value", "1")
    fill("note", "Counted twice")
    page.locator('[name="confirmed"]').check()
    submit("Registra correzione")
    assert page.evaluate("sessionStorage.getItem('test-lost')") == "true"
    board = synchronized()
    assert len(board["history"]) == 4
    assert next(a for a in board["achievements"] if a["target"])["progress"] == 1

    # An edit from another client must stop replay until the user decides.
    page.context.set_offline(True)
    visit(path + "/edit")
    fill("title", "Local name")
    submit("Salva trofeo")
    page.locator("#pending").wait_for()
    response = page.request.patch(
        base + "/api/v1" + path, headers={"X-Life-CSRF": "1"}, data={"title": "Remote name"}
    )
    assert response.ok
    page.context.set_offline(False)
    page.locator(".conflict", has_text="Remote name").wait_for()
    page.get_by_role("button", name="Applica la mia modifica").click()
    board = synchronized()
    assert next(a for a in board["achievements"] if a["target"])["title"] == "Local name"
    visit("/settings")
    submit("Esci")
    assert page.evaluate("async () => !(await LifeSync.current())")
    page.context.set_offline(True)
    visit("/")
    page.get_by_text("Accedi online", exact=True).wait_for()
    assert "Offline route" not in page.inner_text("body")
    assert not errors, errors


def main():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = f"http://127.0.0.1:{port}"
        key = secrets.token_urlsafe()
        env = dict(
            os.environ,
            DATABASE_URL=f"sqlite:///{tmp}/test.db",
            PUBLIC_URL=base,
            SETUP_KEY=key,
            MCP_ENABLED="false",
            OAUTH_ISSUER="",
            OAUTH_SUBJECTS="{}",
        )
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--port",
                str(port),
                "--no-access-log",
            ],
            env=env,
        )
        try:
            for _ in range(100):
                try:
                    with urlopen(base + "/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                page = browser.new_page(viewport={"width": 390, "height": 844})
                try:
                    exercise(page, base, key, server)
                    print("Offline browser checks passed")
                except Exception:
                    print(page.url, page.inner_text("body")[:600])
                    raise
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
