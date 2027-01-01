'use strict';
const Device = (() => {
  const page = document.body;
  const shell = page.hasAttribute('data-shell');
  const status = document.querySelector('#sync-status');
  const banner = document.querySelector('#connection');
  const syncButton = document.querySelector('#sync-now');
  const deviceButton = document.querySelector('#device-toggle');
  const deviceStatus = document.querySelector('#device-status');
  const view = document.querySelector('#local-view');
  const waiting = document.querySelector('#waiting');
  const pending = document.querySelector('#pending');
  const owner = () => page.dataset.account;
  let delay = 2000, timer, expiry, busy = false, rerun = false, dirty = false, connected = false;

  function message(text) {
    banner.hidden = false;
    status.textContent = text;
    if (deviceStatus) deviceStatus.textContent = text;
  }

  function unavailable(error) {
    console.warn('Life Platinum offline:',error.name);
    message(t.noStorage);
  }

  function locked() {
    clearTimeout(timer);
    if (shell) {
      view.replaceChildren();
      pending.replaceChildren();
      pending.hidden = true;
      waiting.hidden = false;
      document.querySelector('#offline-info').textContent = t.noCopy;
      waiting.querySelector('a').href = '/login';
      waiting.querySelector('a').textContent = t.onlineLogin;
    }
    if (owner()) {
      message(t.signInSync);
      document.querySelector('#open-device').href = '/login';
      document.querySelector('#open-device').textContent = t.signIn;
    }
  }

  function display(state) {
    if (!state) return locked();
    if (shell && !dirty && state.board.language && state.board.language !== document.documentElement.lang) {
      location.reload();
      return;
    }
    clearTimeout(expiry);
    const remaining = Date.parse(state.board.expires) - Date.now();
    expiry = setTimeout(() => refresh().catch(unavailable), Math.min(remaining + 50, 2147483647));
    const total = state.queue.length;
    const age = new Date(state.updated).toLocaleString(document.documentElement.lang,{dateStyle:'short',timeStyle:'short'});
    const label = !navigator.onLine ? t.offline : connected ? t.online : t.copy;
    const detail = state.queue[0]?.error ? t.review : total ? Locale.number(total) + ' ' + t.waiting : age;
    message(label + ' · ' + detail);
    banner.hidden = !shell && connected && !total && navigator.onLine;
    if (deviceButton) {
      deviceButton.textContent = t.disable;
      deviceButton.disabled = false;
    }
    if (shell) {
      waiting.hidden = true;
      LocalView.pending(pending,state,resolve);
      if (!dirty && !view.querySelector('form :focus')) LocalView.render(view,state);
      const link = document.querySelector('#open-device');
      link.textContent = connected ? t.openOnline : t.board;
      link.href = connected ? '/?online=1' : '/';
    }
  }

  async function refresh() {
    if (!owner()) return;
    const state = await LifeSync.current(owner());
    if (!state && !shell) {
      if (await LifeSync.read(owner())) locked();
      else if (deviceButton) {
        deviceStatus.textContent = t.disabled;
        deviceButton.textContent = t.enableOffline;
        deviceButton.disabled = false;
        banner.hidden = true;
      }
    } else display(state);
  }

  function retry(pendingWork) {
    clearTimeout(timer);
    if (!navigator.onLine || document.hidden) return;
    // Back off only after failed work. Never issue periodic keep-alives.
    if (delay > 120000 && !pendingWork) return;
    timer = setTimeout(() => run(), Math.min(delay,120000));
    delay *= 2;
  }

  async function run() {
    if (!owner() || document.hidden) return;
    if (busy) { rerun = true; return; }
    clearTimeout(timer);
    busy = true;
    syncButton.disabled = true;
    try {
      if (!await LifeSync.read(owner())) return;
      if (navigator.onLine) message(t.syncing);
      const response = await LifeSync.sync(owner());
      if (response.locked) return locked();
      connected = !response.offline;
      if (connected || response.applied) await refresh();
      if (!connected) retry((await LifeSync.current(owner()))?.queue.length);
      else {
        delay = 2000;
        if (response.applied && !shell && !dirty && !response.conflict) location.reload();
      }
    } catch (error) { unavailable(error); }
    finally {
      busy = false;
      syncButton.disabled = false;
      if (rerun) { rerun = false; run(); }
    }
  }

  async function resolve(key, retryChange) {
    const prompt = retryChange
      ? t.confirmApply
      : t.confirmDiscard;
    if (!confirm(prompt)) return;
    await LifeSync.resolve(owner(),key,retryChange);
    await refresh();
    await run();
  }

  async function submit(form,data) {
    const [,resource,id,operation] = form.dataset.api.split('/');
    const kind = operation || (id ? 'edit' : 'new') + (resource === 'collections' ? 'Collection' : 'Trophy');
    const key = form.dataset.key ||= crypto.randomUUID();
    const change = {kind,key,account:owner(),data};
    if (id) Object.assign(change,{id,base:form.dataset.revision || page.dataset.revision});
    await LifeSync.enqueue(change);
    message(t.savedLocally);
    // Keep the app usable even if a cold server accepts connections very slowly.
    const response = await Promise.race([
      LifeSync.sync(owner(),key),
      new Promise(resolve => setTimeout(() => resolve({offline:true}), 1200))
    ]);
    if (response.result) return response.result;
    if (response.locked) {
      locked();
      return;
    }
    workerReady.then(reg => reg?.sync?.register('life-replay')).catch(() => {});
    const next = resource === 'collections' ? '/collections' : '/achievements';
    location.assign('/offline?view=' + encodeURIComponent(next));
  }

  async function toggle() {
    deviceButton.disabled = true;
    try {
      const current = await LifeSync.read(owner());
      if (current) {
        if (!confirm(current.queue.length
            ? t.removePending
            : t.removeData)) return;
        await LifeSync.forget(owner());
      } else {
        deviceStatus.textContent = t.preparing;
        const worker = await Promise.race([workerReady,new Promise(resolve => setTimeout(resolve,10000))]);
        if (!worker || !await caches.match('/offline')) throw Error(t.reload);
        await LifeSync.enable(owner());
        connected = true;
      }
      await refresh();
    } catch (error) {
      deviceStatus.textContent = error.name === 'Error' ? error.message : t.storageError;
    } finally { deviceButton.disabled = false; }
  }

  async function start() {
    if (!LifeSync.available || !('serviceWorker' in navigator)) {
      if (deviceStatus) deviceStatus.textContent = t.unsupported;
      if (shell) locked();
      return;
    }
    if (!shell && !owner()) {
      await LifeSync.pause();
      return;
    }
    const selected = await LifeSync.active();
    if (shell) {
      const state = await LifeSync.current();
      if (!state) return locked();
      page.dataset.account = state.account;
    } else if (selected && selected !== owner()) {
      await LifeSync.pause(selected);
    }
    deviceButton?.addEventListener('click',toggle);
    syncButton.addEventListener('click',() => {delay = 2000; run();});
    document.addEventListener('input',event => { if (event.target.closest('form')) dirty = true; });
    window.addEventListener('offline', () => { connected = false; refresh().catch(unavailable); });
    window.addEventListener('online', () => { delay = 2000; run(); });
    document.addEventListener('visibilitychange',() => {
      if (!document.hidden) { delay = 2000; run(); }
    });
    LifeSync.channel?.addEventListener('message',async () => {
      if (await LifeSync.active() !== owner()) {
        if (shell) locked();
        else location.reload();
      } else await refresh();
    });
    await refresh();
    await run();
  }
  translationsReady.then(() => start().catch(unavailable)).catch(() => {
    // A missing catalog must never submit a form or expose an unfilled shell.
    const retry = document.createElement('a');
    retry.href = '/';
    retry.textContent = '↻ Life Platinum';
    if (shell) page.replaceChildren(retry);
    else page.prepend(retry);
    page.hidden = false;
  });
  return {submit};
})();
