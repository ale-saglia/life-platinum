"""Run a real browser against a disposable local instance. No deployment data is used."""

import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
TRACES = ROOT / "test-results"
TIMEOUT = 30
LOGIN = "offline-test"

# The app has loaded its texts and, in the offline shell, filled them in.
READY = "() => document.readyState === 'complete' && typeof t !== 'undefined' && !!t && !document.body.hidden"

# Control the exact moment of a lost response or a slow snapshot. Replay from the
# worker would bypass these hooks, so these scenarios turn off background sync.
HOOKS = """
if (self.SyncManager) SyncManager.prototype.register = async () => {};
const send = window.fetch;
let rejected = false;
window.fetch = async (...args) => {
  if (args[0] !== '/api/v1/offline') return send(...args);
  const post = args[1].method === 'POST';
  if (!post && rejected) {
    while (sessionStorage.getItem('test-hold')) {
      sessionStorage.setItem('test-held','true');
      await new Promise(resolve => setTimeout(resolve,20));
    }
  }
  const response = await send(...args);
  rejected = post && response.status === 412;
  if (post && response.ok && sessionStorage.getItem('test-lose')) {
    sessionStorage.removeItem('test-lose');
    sessionStorage.setItem('test-lost','true');
    throw new TypeError('Response lost');
  }
  return response;
};
"""


class Driver:
    """Every step waits for the state it needs, never for a navigation event."""

    def __init__(self, page, base):
        self.page, self.base, self.errors = page, base, []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda dialog: dialog.accept())
        page.set_default_timeout(TIMEOUT * 1000)

    def until(self, expression, arg=None):
        # page.wait_for_function polls with eval, which the app's CSP blocks.
        deadline = time.monotonic() + TIMEOUT
        last = None
        while time.monotonic() < deadline:
            try:
                last = self.page.evaluate(expression, arg)
                if last:
                    return last
            except BrowserError as e:
                # The document can be replaced while the expression runs.
                last = e
            self.page.wait_for_timeout(50)
        raise AssertionError(f"Timed out on {expression} ({arg}): {last}, {self.errors}")

    def visit(self, path):
        self.page.goto(self.base + path)
        self.until(READY)
        assert self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path

    def online(self, path):
        # Without this parameter a slow server makes the worker show the local copy.
        self.visit(path + "?online=1")
        assert not self.page.evaluate("document.body.hasAttribute('data-shell')")

    def fill(self, name, value):
        self.page.locator(f'[name="{name}"]').first.fill(value)

    def press(self, name):
        self.page.get_by_role("button", name=name, exact=True).click()

    def text(self, value):
        self.page.get_by_text(value, exact=True).wait_for()

    def queue(self, name, total):
        """Submit a form and wait until the change is stored and the next page is open."""
        self.press(name)
        self.until(
            """async total => location.pathname === '/offline' &&
                (await LifeSync.current())?.queue.length === total""",
            total,
        )
        self.until(READY)

    def synchronized(self):
        return self.until(
            """async () => {
                const state = await LifeSync.current();
                if (state?.queue.length) throw Error(JSON.stringify(state.queue[0]));
                return state?.board;
            }"""
        )

    def sign_in(self, password):
        self.visit("/login")
        self.fill("login", LOGIN)
        self.fill("password", password)
        self.press("Sign in")
        self.page.get_by_role("heading", name="Bacheca").wait_for()
        self.until(READY)


def offline_board(d, key, password, server):
    page = d.page
    d.visit("/")
    d.fill("login", LOGIN)
    d.fill("display_name", "Offline test")
    d.fill("setup_key", key)
    d.fill("password", password)
    d.press("Create account")
    d.until("() => !!document.body.dataset.account")
    d.until("() => navigator.serviceWorker.ready.then(Boolean)")
    d.visit("/achievements/new")
    assert page.locator("select[name=collection_id] option:checked").inner_text() == "Uncategorized"
    title = "English trophy [[board]]"
    d.fill("title", title)
    d.fill("criterion", "Walk a thousand miles")
    page.locator('select[name="type"]').select_option("count")
    d.fill("target", "1000")
    d.press("Save trophy")
    d.text("0 / 1,000")
    english_path = d.until("() => location.pathname")
    assert re.fullmatch(r"/achievements/[0-9a-f-]{36}", english_path), english_path
    d.online("/settings")
    d.press("Enable offline access")
    d.text("Disable and remove copy")
    page.context.set_offline(True)
    d.visit(english_path)
    page.get_by_role("button", name="Add progress").wait_for()
    d.text("0 / 1,000")
    assert page.locator("html").get_attribute("lang") == "en"
    assert not page.evaluate("caches.match('/static/locales/it.json').then(Boolean)")
    page.context.set_offline(False)
    d.online("/settings")
    page.locator('form[data-api="/me"] select[name=language]').select_option("it")
    d.press("Save preferences")
    d.until("() => document.documentElement.lang === 'it'")
    d.until(READY)
    # The notice hides itself after a moment, so check only that it was shown.
    page.locator("#toast", has_text="Operazione completata").wait_for(state="attached")
    cached = page.evaluate("""async () => (await Promise.all((await caches.keys()).map(async key =>
        (await (await caches.open(key)).keys()).map(r=>new URL(r.url).pathname)))).flat()""")
    assert "/offline" in cached and all(p.startswith("/static/") or p == "/offline" for p in cached)

    page.context.set_offline(True)
    d.visit(english_path)
    d.text("0 / 1.000")
    assert page.locator("h1:visible").inner_text() == title
    d.fill("delta", "20")
    d.fill("occurred_on", "2024-12-17")
    d.queue("Aggiungi progresso", 1)
    page.locator("#pending").wait_for()
    d.visit("/")
    page.locator("#local-view .hero").wait_for()
    d.visit("/collections/new")
    d.fill("name", "Offline collection")
    d.queue("Salva collezione", 2)
    page.get_by_role("link", name="Offline collection").click()
    page.get_by_role("link", name="Nuovo trofeo").click()
    d.fill("title", "Offline route")
    d.fill("criterion", "Visit three lakes")
    page.locator('select[name="type"]').select_option("count")
    d.fill("target", "3")
    d.queue("Salva trofeo", 3)
    page.locator(".row", has_text="Offline route").click()
    d.fill("delta", "2")
    d.queue("Aggiungi progresso", 4)
    page.reload()
    page.locator(".row", has_text="2 / 3").wait_for()
    page.locator(".row", has_text="Offline route").click()
    page.locator('input[name="delta"]').first.wait_for()
    d.queue("Aggiungi progresso", 5)
    d.visit("/achievements/new")
    d.fill("title", "Offline manual")
    d.fill("criterion", "Sing on stage")
    d.queue("Salva trofeo", 6)
    page.locator(".row", has_text="Offline manual").click()
    page.locator('[name="confirmed"]').first.check()
    d.queue("Sblocca trofeo", 7)
    d.until("() => document.querySelector('#pending').childElementCount === 8")
    page.set_viewport_size({"width": 1280, "height": 920})
    d.visit("/")
    page.locator("#local-view .hero").wait_for()
    page.context.set_offline(False)

    board = d.synchronized()
    assert board["stats"]["unlocked"] == 2 and len(board["history"]) == 4, board["stats"]
    assert len(board["collections"]) == 2 and len(board["achievements"]) == 3
    assert board["language"] == "it"
    saved = next(a for a in board["achievements"] if a["title"] == title)
    assert saved["progress"] == 20
    assert sum(e["achievement_id"] == saved["id"] for e in board["history"]) == 1
    d.visit(english_path)
    d.text("20 / 1.000")
    assert "17/12/2024" in page.inner_text("body")
    # The browser still has connectivity while the application process stalls.
    server.send_signal(signal.SIGSTOP)
    try:
        d.visit("/")
        page.locator("#local-view .hero").wait_for()
        assert page.evaluate("navigator.onLine")
    finally:
        server.send_signal(signal.SIGCONT)
    d.text("Apri online")

    # An edit from another client must stop replay until the user decides.
    path = "/achievements/" + next(a["id"] for a in board["achievements"] if a["target"] == 3)
    page.context.set_offline(True)
    d.visit(path + "/edit")
    d.fill("title", "Local name")
    d.queue("Salva trofeo", 1)
    rename(d, path, "Remote name")
    page.context.set_offline(False)
    page.locator(".conflict", has_text="Remote name").wait_for()
    d.text("Questo elemento è cambiato sul server. Controlla la versione aggiornata.")
    d.press("Applica la mia modifica")
    board = d.synchronized()
    assert next(a for a in board["achievements"] if a["target"] == 3)["title"] == "Local name"

    d.online("/settings")
    d.press("Esci")
    d.until("() => !document.body.dataset.account")
    d.until(READY)
    assert page.evaluate("async () => !(await LifeSync.current())")
    page.context.set_offline(True)
    d.visit("/")
    d.text("Sign in online")
    assert "Offline route" not in page.inner_text("body")
    page.context.set_offline(False)
    d.sign_in(password)
    assert page.locator("html").get_attribute("lang") == "it"


def rename(d, path, title):
    response = d.page.request.patch(
        d.base + "/api/v1" + path, headers={"X-Life-CSRF": "1"}, data={"title": title}
    )
    assert response.ok, response.text()


def redraw(d):
    """Announce a change as another tab would, then wait until this page handled it."""
    d.page.evaluate("""() => {
        document.querySelector('#sync-status').textContent = 'test-redraw';
        const channel = new BroadcastChannel('life-device');
        channel.postMessage('changed');
        channel.close();
    }""")
    d.until("() => document.querySelector('#sync-status').textContent !== 'test-redraw'")


def recovery(d, password, files):
    page = d.page
    d.sign_in(password)
    d.until("() => navigator.serviceWorker.ready.then(Boolean)")
    d.online("/settings")
    d.press("Attiva offline")
    d.text("Disattiva e rimuovi la copia")
    board = d.synchronized()
    events = len(board["history"])

    def trophy(state):
        return next(a for a in state["achievements"] if a["target"] == 3)

    path = "/achievements/" + trophy(board)["id"]

    # Drop a successful POST response before the page can read its receipt.
    d.online(path)
    page.evaluate("sessionStorage.setItem('test-lose', 'true')")
    page.get_by_text("Correggi un errore", exact=True).click()
    d.fill("value", "1")
    d.fill("note", "Counted twice")
    page.locator('[name="confirmed"]').check()
    d.press("Registra correzione")
    d.until("() => sessionStorage.getItem('test-lost') && location.pathname === '/offline'")
    board = d.synchronized()
    assert len(board["history"]) == events + 1
    assert trophy(board)["progress"] == 1

    # Two edits of one trophy wait on the device while another client renames it.
    page.context.set_offline(True)
    d.visit(path + "/edit")
    d.fill("title", "Local draft")
    d.queue("Salva trofeo", 1)
    d.visit(path)
    d.fill("delta", "1")
    d.queue("Aggiungi progresso", 2)
    rename(d, path, "Remote draft")
    page.evaluate("sessionStorage.setItem('test-hold', 'true')")
    page.context.set_offline(False)
    d.until("() => sessionStorage.getItem('test-held')")
    # Never offer a decision against the state that preceded the other edit.
    redraw(d)
    assert not page.locator(".conflict").count(), page.locator(".conflict").inner_text()
    page.evaluate("sessionStorage.removeItem('test-hold')")
    page.locator(".conflict", has_text="Remote draft").wait_for()

    # A release that only changes CSS must reach the browser and keep the queue.
    before = page.evaluate("document.documentElement.dataset.version")
    queued = page.evaluate("async () => (await LifeSync.current()).queue")
    assert len(queued) == 2
    with (files / "app/static/app.css").open("a") as css:
        css.write("\n:root { --offline-test: updated }\n")
    page.reload()
    d.until(
        """async before => {
            const old = await caches.has('life-public-' + before) &&
                await (await caches.open('life-public-' + before)).match('/offline');
            return !old && !!(await caches.match('/offline'));
        }""",
        before,
    )
    page.context.set_offline(True)
    d.visit("/")
    assert page.evaluate("document.documentElement.dataset.version") != before
    style = "getComputedStyle(document.documentElement).getPropertyValue('--offline-test').trim()"
    assert page.evaluate(style) == "updated"
    assert page.evaluate("async () => (await LifeSync.current()).queue") == queued
    page.context.set_offline(False)

    # A refresh while the button is held down must not swallow the click.
    d.text("Apri online")
    button = page.get_by_role("button", name="Applica la mia modifica")
    button.hover()
    page.mouse.down()
    redraw(d)
    page.mouse.up()
    board = d.synchronized()
    assert trophy(board)["title"] == "Local draft" and trophy(board)["progress"] == 2
    assert len(board["history"]) == events + 2


def check(browser, name, base, scenario, *args, script=None):
    context = browser.new_context(locale="en-US", viewport={"width": 390, "height": 844})
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    if script:
        context.add_init_script(f"(() => {{{script}}})()")
    page = context.new_page()
    slowdown = float(os.getenv("CPU_SLOWDOWN", "1"))
    if slowdown > 1:
        session = context.new_cdp_session(page)
        session.send("Emulation.setCPUThrottlingRate", {"rate": slowdown})
    try:
        driver = Driver(page, base)
        scenario(driver, *args)
        assert not driver.errors, driver.errors
    except Exception:
        TRACES.mkdir(exist_ok=True)
        trace = TRACES / f"{name}.zip"
        context.tracing.stop(path=trace)
        print(f"Trace saved to {trace}", file=sys.stderr)
        with suppress(BrowserError):
            print(page.url, page.inner_text("body", timeout=1000)[:600], file=sys.stderr)
        raise
    finally:
        context.close()


def main():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = f"http://127.0.0.1:{port}"
        key, password = secrets.token_urlsafe(), secrets.token_urlsafe(24)
        # Serve a copy, so a test can publish changed assets.
        files = Path(tmp)
        for name in ("app", "alembic"):
            shutil.copytree(ROOT / name, files / name)
        shutil.copy(ROOT / "alembic.ini", files)
        env = dict(
            os.environ,
            DATABASE_URL=f"sqlite:///{tmp}/test.db",
            PUBLIC_URL=base,
            SETUP_KEY=key,
            MCP_ENABLED="false",
            OAUTH_ISSUER="",
            OAUTH_SUBJECTS="{}",
        )
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, cwd=tmp, check=True
        )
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
            cwd=tmp,
        )
        try:
            for _ in range(300):
                try:
                    with urlopen(base + "/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("The test server did not start")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                try:
                    check(browser, "offline-board", base, offline_board, key, password, server)
                    check(browser, "recovery", base, recovery, password, files, script=HOOKS)
                    print("Offline browser checks passed")
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
