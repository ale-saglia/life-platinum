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

ONLINE_ONLY = "Creare, modificare, archiviare e correggere richiede la connessione."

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


def create(d, resource, **data):
    response = d.page.request.post(
        f"{d.base}/api/v1/{resource}", headers={"X-Life-CSRF": "1"}, data=data
    )
    assert response.ok, response.text()
    return response.json()["id"]


def find(board, id):
    return next(x for x in board["achievements"] + board["collections"] if x["id"] == id)


def needs_connection(d, path, label):
    """The local copy explains what needs a connection and offers no form for it."""
    d.visit(path)
    d.page.locator("#local-view").get_by_text(ONLINE_ONLY, exact=True).wait_for()
    assert not d.page.locator("form[data-api]").count(), path
    assert d.page.locator("h1:visible").inner_text() == label


def interrupted(d, path, button, values, server=None):
    """Lose the connection with the form open, then save the same text later."""
    page = d.page
    d.online(path)
    form = page.locator("form[data-api]").filter(
        has=page.get_by_role("button", name=button, exact=True, include_hidden=True)
    )
    if not form.is_visible():
        form.locator("xpath=..").locator("summary").click()
    for name, value in values.items():
        form.locator(f'[name="{name}"]').fill(value)
    for box in form.locator('[name="confirmed"]').all():
        box.check()
    if server:
        server.send_signal(signal.SIGSTOP)
    else:
        page.context.set_offline(True)
    try:
        form.get_by_role("button", name=button, exact=True).click()
        alert = form.get_by_role("alert")
        alert.filter(has_text="Questa modifica richiede la connessione").wait_for()
        for name, value in values.items():
            assert form.locator(f'[name="{name}"]').input_value() == value, name
        assert not page.evaluate("async () => (await LifeSync.current()).queue.length")
    finally:
        if server:
            server.send_signal(signal.SIGCONT)
        else:
            page.context.set_offline(False)
    if not server:
        form.get_by_role("button", name=button, exact=True).click()
    # A stalled request completes by itself and must not be sent twice.
    d.until("path => location.pathname + location.search !== path", path + "?online=1")
    d.until(READY)
    return d.synchronized()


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
    route = create(
        d,
        "achievements",
        title="Offline route",
        criterion="Visit three lakes",
        rarity="bronze",
        type="count",
        target=3,
    )
    manual = create(
        d, "achievements", title="Offline manual", criterion="Sing on stage", rarity="bronze"
    )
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
    needs_connection(d, "/collections/new", "Nuova collezione")
    needs_connection(d, "/achievements/new", "Nuovo trofeo")
    needs_connection(d, english_path + "/edit", "Modifica trofeo")
    d.visit("/achievements/" + route)
    assert page.locator("form[data-api]").count() == 1
    d.fill("delta", "2")
    d.queue("Aggiungi progresso", 2)
    page.reload()
    page.locator(".row", has_text="2 / 3").wait_for()
    page.locator(".row", has_text="Offline route").click()
    page.locator('input[name="delta"]').first.wait_for()
    d.queue("Aggiungi progresso", 3)
    page.locator(".row", has_text="Offline manual").click()
    page.locator('[name="confirmed"]').first.check()
    d.queue("Sblocca trofeo", 4)
    d.until("() => document.querySelector('#pending').childElementCount === 5")
    page.set_viewport_size({"width": 1280, "height": 920})
    d.visit("/")
    page.locator("#local-view .hero").wait_for()
    page.context.set_offline(False)

    board = d.synchronized()
    assert board["stats"]["unlocked"] == 2 and len(board["history"]) == 4, board["stats"]
    assert len(board["collections"]) == 1 and len(board["achievements"]) == 3
    assert find(board, route)["progress"] == 3 and find(board, manual)["unlocked_at"]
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

    # Everything else is saved online, and a lost connection keeps the typed text.
    board = interrupted(
        d, "/achievements/new", "Salva trofeo", {"title": "Typed once", "criterion": "Keep me"}
    )
    assert [a["title"] for a in board["achievements"]].count("Typed once") == 1
    path = "/achievements/" + route
    board = interrupted(d, path + "/edit", "Salva trofeo", {"title": "Edited online"})
    assert find(board, route)["title"] == "Edited online"
    board = interrupted(d, path, "Registra correzione", {"value": "1", "note": "Counted twice"})
    assert find(board, route)["progress"] == 1 and len(board["history"]) == 5
    board = interrupted(d, "/collections/new", "Salva collezione", {"name": "Slow server"}, server)
    assert [c["name"] for c in board["collections"]].count("Slow server") == 1
    board = interrupted(d, path + "/edit", "Archivia", {})
    assert find(board, route)["archived_at"]

    d.online("/settings")
    d.press("Esci")
    d.until("() => !document.body.dataset.account")
    d.until(READY)
    assert page.evaluate("async () => !(await LifeSync.current())")
    page.context.set_offline(True)
    d.visit("/")
    d.text("Sign in online")
    assert "Edited online" not in page.inner_text("body")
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


def enable(d):
    d.until("() => navigator.serviceWorker.ready.then(Boolean)")
    d.online("/settings")
    d.press("Attiva offline")
    d.text("Disattiva e rimuovi la copia")
    return d.synchronized()


def release(d, files):
    """Publish changed CSS. It must reach the browser and keep the queue."""
    page = d.page
    before = page.evaluate("document.documentElement.dataset.version")
    queued = page.evaluate("async () => (await LifeSync.current()).queue")
    with (files / "app/static/app.css").open("a") as css:
        css.write(f"\n:root {{ --offline-test: after-{before} }}\n")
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
    assert page.evaluate(style) == "after-" + before
    assert page.evaluate("async () => (await LifeSync.current()).queue") == queued


def recovery(d, password, files):
    page = d.page
    d.sign_in(password)
    board = enable(d)
    events = len(board["history"])
    id = next(a["id"] for a in board["achievements"] if a["target"] == 1000)
    path = "/achievements/" + id

    # Drop a successful POST response before the page can read its receipt.
    d.online(path)
    page.evaluate("sessionStorage.setItem('test-lose', 'true')")
    d.press("Aggiungi progresso")
    d.until("() => sessionStorage.getItem('test-lost') && location.pathname === '/offline'")
    board = d.synchronized()
    assert len(board["history"]) == events + 1
    assert find(board, id)["progress"] == 21

    # Two updates of one trophy wait on the device while another client renames it.
    page.context.set_offline(True)
    d.visit(path)
    d.queue("Aggiungi progresso", 1)
    d.visit(path)
    d.fill("delta", "2")
    d.queue("Aggiungi progresso", 2)
    page.locator(".row", has_text="24 / 1.000").wait_for()
    rename(d, path, "Remote draft")
    page.evaluate("sessionStorage.setItem('test-hold', 'true')")
    page.context.set_offline(False)
    d.until("() => sessionStorage.getItem('test-held')")
    # Never offer a decision against the state that preceded the other edit.
    redraw(d)
    assert not page.locator(".conflict").count(), page.locator(".conflict").inner_text()
    page.evaluate("sessionStorage.removeItem('test-hold')")
    page.locator(".conflict", has_text="Remote draft").wait_for()
    d.text("Questo elemento è cambiato sul server. Controlla la versione aggiornata.")

    release(d, files)
    page.context.set_offline(False)

    # A refresh while the button is held down must not swallow the click.
    d.text("Apri online")
    button = page.get_by_role("button", name="Applica la mia modifica")
    button.hover()
    page.mouse.down()
    redraw(d)
    page.mouse.up()
    board = d.synchronized()
    assert find(board, id)["title"] == "Remote draft" and find(board, id)["progress"] == 24
    assert len(board["history"]) == events + 3


def upgrade(d, password, files):
    """Replay a full queue saved by 0.2.0, which also stored creations and edits offline."""
    page = d.page
    d.sign_in(password)
    goal = {"criterion": "Done", "rarity": "bronze", "type": "count", "target": 9}
    count = create(d, "achievements", title="Old count", **goal)
    edited = create(d, "achievements", title="Old name", **goal)
    group = create(d, "collections", name="Old group")
    full = create(d, "collections", name="Has platinum")
    create(d, "achievements", title="First", criterion="All", rarity="platinum", collection_id=full)
    board = enable(d)
    events = len(board["history"])
    page.context.set_offline(True)
    d.visit("/")

    def entry(kind, key, data, id=None, base=None):
        key = "upgrade-" + key
        if kind in ("progress", "corrections"):
            data = data | {"idempotency_key": key, "occurred_on": "2024-12-17"}
        change = {"kind": kind, "key": key, "account": board["account"], "data": data}
        return {"change": change | ({"id": id, "base": base} if id else {})}

    def after(key):
        return "after-upgrade-" + key

    new = goal | {"description": "", "icon": "star", "required_for_platinum": True}
    queue = [
        entry("newCollection", "group", {"name": "Made offline", "season": "", "icon": "peak"}),
        entry(
            "newTrophy",
            "trophy",
            new | {"title": "Private goal", "hidden": True, "collection_id": "local-upgrade-group"},
        ),
        entry(
            "progress", "created", {"delta": 2, "note": ""}, "local-upgrade-trophy", after("trophy")
        ),
        # The server rejects a second platinum. Discarding it also discards its edit.
        entry(
            "newTrophy",
            "rejected",
            {
                "title": "Second",
                "criterion": "All",
                "rarity": "platinum",
                "icon": "star",
                "collection_id": full,
            },
        ),
        entry(
            "editTrophy",
            "dependent",
            {"title": "Never"},
            "local-upgrade-rejected",
            after("rejected"),
        ),
        entry("editTrophy", "hide", {"hidden": True}, count, find(board, count)["revision"]),
        entry(
            "corrections",
            "correct",
            {"value": 4, "note": "Private reason", "confirmed": True},
            count,
            after("hide"),
        ),
        entry(
            "editCollection", "rename", {"name": "New group"}, group, find(board, group)["revision"]
        ),
        entry(
            "editTrophy", "title", {"title": "New name"}, edited, find(board, edited)["revision"]
        ),
        entry("editTrophy", "archive", {"archived": True}, edited, after("title")),
    ]
    page.evaluate(
        """queue => new Promise((resolve, reject) => {
            const request = indexedDB.open('life-device', 1);
            request.onsuccess = () => {
                const tx = request.result.transaction('boards', 'readwrite');
                const store = tx.objectStore('boards');
                const account = document.body.dataset.account;
                store.get(account).onsuccess = e => store.put({...e.target.result, queue}, account);
                tx.oncomplete = () => { request.result.close(); resolve(); };
                tx.onabort = () => reject(tx.error);
            };
        })""",
        queue,
    )
    # Load the release without connectivity to the API, so the queue is still full afterwards.
    page.route("**/api/v1/offline", lambda route: route.abort())
    page.context.set_offline(False)
    release(d, files)

    page.locator("#pending").get_by_text("Made offline").wait_for()
    assert page.locator("#pending > small").count() == len(queue)
    text = page.inner_text("body")
    assert "Private goal" not in text and "Private reason" not in text
    # New progress follows the saved edit and correction of the same trophy.
    d.visit("/achievements/" + count)
    d.text("4 / 9")
    assert page.locator("h1:visible").inner_text() == "Trofeo segreto"
    d.fill("delta", "2")
    d.queue("Aggiungi progresso", len(queue) + 1)
    rename(d, "/achievements/" + edited, "Remote name")
    page.unroute("**/api/v1/offline")
    page.context.set_offline(False)

    page.locator(".conflict", has_text="Esiste già un platino attivo").wait_for()
    d.press("Scarta modifica")
    page.locator(".conflict", has_text="Remote name").wait_for()
    assert "New name" in page.locator(".conflict").inner_text()
    assert page.evaluate("async () => (await LifeSync.current()).queue.length") == 3
    d.press("Applica la mia modifica")
    board = d.synchronized()
    made = next(c for c in board["collections"] if c["name"] == "Made offline")
    [trophy] = [a for a in board["achievements"] if a["collection_id"] == made["id"]]
    assert trophy["masked"] and trophy["progress"] == 2
    assert find(board, count)["masked"] and find(board, count)["progress"] == 6
    assert find(board, group)["name"] == "New group"
    assert find(board, edited)["title"] == "New name" and find(board, edited)["archived_at"]
    assert sum(a["rarity"] == "platinum" for a in board["achievements"]) == 1
    assert len(board["history"]) == events + 3
    assert "Private" not in str(board)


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
                    check(browser, "upgrade", base, upgrade, password, files, script=HOOKS)
                    print("Offline browser checks passed")
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
