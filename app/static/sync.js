'use strict';
// Page and worker share a short lock for local writes and a separate lock
// for replay. A slow server must never delay saving an offline action.
const LifeSync = (() => {
  const available = !!(self.indexedDB && navigator.locks && self.caches && self.crypto.randomUUID);
  const channel = self.BroadcastChannel && new BroadcastChannel('life-device');
  const exclusive = fn => navigator.locks.request('life-device-write', fn);
  let database;

  function open() {
    return database ||= new Promise((resolve, reject) => {
      const request = indexedDB.open('life-device', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('boards');
      request.onerror = () => reject(request.error);
      request.onsuccess = () => resolve(request.result);
    });
  }

  async function access(fn, mode = 'readonly') {
    const db = await open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('boards', mode);
      const query = fn(tx.objectStore('boards'));
      tx.oncomplete = () => resolve(query?.result);
      tx.onabort = () => reject(tx.error);
    });
  }
  const read = key => access(store => store.get(key));
  const save = state => access(store => store.put(state, state.account), 'readwrite');
  const active = () => read('active');
  const valid = state => state?.board && Date.parse(state.board.expires) > Date.now();
  const notify = () => channel?.postMessage('changed');

  async function current(account) {
    if (!available) return null;
    const owner = await active();
    if (!owner || (account && owner !== account)) return null;
    const state = await read(owner);
    return valid(state) ? state : null;
  }

  async function pause(account) {
    if (!available) return;
    await exclusive(async () => {
      const owner = await active();
      if (owner && (!account || owner === account)) {
        await access(store => store.delete('active'), 'readwrite');
        notify();
      }
    });
  }

  async function forget(account) {
    if (!available) return;
    await exclusive(async () => {
      const selected = await active() === account;
      await access(store => {
        if (selected) store.delete('active');
        store.delete(account);
      }, 'readwrite');
      notify();
    });
  }

  async function request(account, command) {
    const abort = new AbortController();
    const timeout = setTimeout(() => abort.abort(), 15000);
    try {
      const response = await fetch('/api/v1/offline', {
        headers: {'Content-Type':'application/json','X-Life-CSRF':'1','X-Life-Account':account},
        method: command ? 'POST' : 'GET',
        body: command ? JSON.stringify(command) : undefined,
        credentials: 'same-origin', cache: 'no-store', signal: abort.signal
      });
      if (!response.headers.has('X-Life-Platinum') || response.status >= 500 || response.status === 429) throw new TypeError('Server unavailable');
      const data = await response.json();
      if (!response.ok) throw Object.assign(new Error(data.detail), {status:response.status,code:data.code});
      if (command ? (!data.id || !data.revision) : data.account !== account) {
        throw new TypeError('Invalid response');
      }
      if (!command) await Locale.catalog(data.language || 'it');
      return data;
    } finally { clearTimeout(timeout); }
  }

  // Wait out an older in-flight snapshot without touching pending commands.
  async function preferences(account, {language,timezone}) {
    if (!available || !await current(account)) return;
    await navigator.locks.request('life-replay', () => exclusive(async () => {
      const state = await current(account);
      if (!state) return;
      Object.assign(state.board,{language,timezone});
      await save(state);
      notify();
    }));
  }

  async function enable(account) {
    return exclusive(async () => {
      const board = await request(account);
      const previous = await read(account);
      await access(store => {
        store.put({account, generation:crypto.randomUUID(), board, queue:previous?.queue || [], updated:Date.now()}, account);
        store.put(account, 'active');
      }, 'readwrite');
      notify();
    });
  }

  function acknowledge(queue, command, result) {
    queue.shift();
    // Earlier versions could create items offline and refer to them by a
    // provisional ID. New commands never do, but a saved queue still can.
    const id = command.id || 'local-' + command.key;
    for (const {change} of queue) {
      if (change.data.collection_id === id) change.data.collection_id = result.id;
      if (change.id === id) {
        change.id = result.id;
        // Only advance revisions along an explicit chain of local edits.
        if (change.base === 'after-' + command.key) change.base = result.revision;
      }
    }
  }

  async function enqueue(change) {
    await exclusive(async () => {
      const state = await current(change.account);
      if (!state) throw Error('signInSave');
      if (state.queue.some(entry => entry.change.key === change.key)) return;
      const previous = state.queue.filter(entry => entry.change.id === change.id).pop();
      if (previous) change.base = 'after-' + previous.change.key;
      if (!change.base) throw Error('reloadItem');
      state.queue.push({change});
      await save(state);
      notify();
    });
  }

  async function resolve(account, key, retry) {
    await exclusive(async () => {
      const state = await current(account);
      const first = state?.queue[0];
      if (!first?.error || first.change.key !== key) return;
      const change = first.change;
      if (retry) {
        const item = [...state.board.collections,...state.board.achievements].find(x => x.id === change.id);
        if (!item || first.status !== 412) return;
        change.base = item.revision;
        delete first.error;
        delete first.status;
      } else {
        const removed = new Set([key]);
        state.queue = state.queue.filter(({change:c}) => {
          // The collection can be a provisional ID in a queue from an earlier version.
          if (c.key === key || removed.has(c.base?.slice(6)) ||
              removed.has(c.data.collection_id?.slice(6))) {
            removed.add(c.key);
            return false;
          }
          return true;
        });
      }
      await save(state);
      notify();
    });
  }

  async function sync(account, wantedKey) {
    if (!available || !account) return {};
    return navigator.locks.request('life-replay', async () => {
      const initial = await read(account);
      if (!initial) return {};
      const selected = await active();
      if (selected && selected !== account) return {locked:true};
      if (!navigator.onLine) return {offline:true};
      const response = {};

      async function commit(update) {
        return exclusive(async () => {
          const state = await read(account);
          const owner = await active();
          if (state?.generation !== initial.generation || (owner && owner !== account)) return null;
          if (!update(state)) return null;
          await save(state);
          return state;
        });
      }

      try {
        let state = initial;
        if (!selected || !valid(state)) {
          const board = await request(account);
          state = await commit(s => Object.assign(s, {board,updated:Date.now()}));
          if (!state) return {locked:true};
          await exclusive(async () => {
            if (!(await active()) && (await read(account))?.generation === state.generation) {
              await access(store => store.put(account,'active'), 'readwrite');
            }
          });
        }
        let fresh = state !== initial, rejected;
        while (state.queue.length && !state.queue[0].error && await active() === account) {
          const command = state.queue[0].change;
          let result;
          try {
            result = await request(account, command);
          } catch (error) {
            if (![400,404,409,412,413,422].includes(error.status)) throw error;
            rejected = {key:command.key,error:error.code || 'invalid',status:error.status};
            fresh = false;
            break;
          }
          // Until both the receipt and snapshot arrive, a lost response is
          // replayed with the same key. Retain work added while awaiting fetch.
          const board = await request(account);
          state = await commit(s => {
            if (s.queue[0]?.change.key !== command.key) return false;
            acknowledge(s.queue,command,result);
            return Object.assign(s,{board,updated:Date.now()});
          });
          if (!state) return {locked:true};
          if (command.key === wantedKey) response.result = result;
          response.applied = true;
          fresh = true;
          notify();
        }
        if (!fresh) {
          const board = await request(account);
          // Record a rejection together with the state that explains it. Otherwise
          // the user could review, and retry against, an outdated revision.
          state = await commit(s => {
            const first = s.queue[0];
            if (rejected && first?.change.key === rejected.key) {
              Object.assign(first,{error:rejected.error,status:rejected.status});
            }
            return Object.assign(s,{board,updated:Date.now()});
          });
          if (state?.queue[0]?.error) notify();
        }
        if (state?.queue[0]?.error) response.conflict = true;
        return response;
      } catch (error) {
        if ([401,403].includes(error.status)) {
          await pause(account);
          return {locked:true};
        }
        if (error instanceof TypeError || error instanceof SyntaxError || error.name === 'AbortError') {
          return {...response, offline:true};
        }
        throw error;
      }
    });
  }
  return {available, channel, current, active, read, pause, forget, preferences, enable, enqueue, sync, resolve};
})();
