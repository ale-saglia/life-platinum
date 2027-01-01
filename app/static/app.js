'use strict';
const workerReady = 'serviceWorker' in navigator
  ? navigator.serviceWorker.register('/sw.js', {updateViaCache:'none'}).then(() => navigator.serviceWorker.ready).catch(() => null)
  : Promise.resolve(null);
let t;
const translationsReady = Locale.initialize().then(strings => {
  t = strings;
  const editor = document.querySelector('#editor');
  if (editor) configureEditor(editor);
  const notice = sessionStorage.getItem('notice');
  if (notice) {
    sessionStorage.removeItem('notice');
    const toast = document.querySelector('#toast');
    toast.hidden = false;
    toast.textContent = notice === 'celebrate' ? t.celebrate : t.done;
    setTimeout(() => toast.hidden = true, 2500);
  }
});
const zones = document.querySelector('#zones');
if (zones && Intl.supportedValuesOf) {
  for (const zone of Intl.supportedValuesOf('timeZone')) zones.append(new Option(zone,zone));
}
function configureEditor(editor) {
  const fields = editor.elements;
  function show(field, visible) {
    if (!field) return;
    field.disabled = !visible;
    field.closest('label').hidden = !visible;
  }
  function adjust() {
    const platinum = fields.rarity.value === 'platinum';
    show(fields.namedItem('type'), !platinum);
    show(fields.target, !platinum && (!fields.namedItem('type') || fields.namedItem('type').value === 'count'));
    show(fields.required_for_platinum, !platinum);
    document.querySelector('#platinum-rule').hidden = !platinum;
    const rule = t.platinumCriterion;
    if (platinum && !fields.criterion.value) fields.criterion.value = rule;
    if (!platinum && fields.criterion.value === rule) fields.criterion.value = '';
  }
  editor.addEventListener('change', adjust);
  adjust();
}

function payload(form) {
  const data = Object.fromEntries(new FormData(form));
  for (const field of form.querySelectorAll('input:not(:disabled), select:not(:disabled)')) {
    if (field.type === 'checkbox') data[field.name] = field.checked;
    if (field.type === 'number' || field.hasAttribute('data-number')) data[field.name] = Number(field.value);
    if (field.hasAttribute('data-bool')) data[field.name] = field.value === 'true';
  }
  // Localize the typed confirmation while retaining the v1 API literal.
  if (form.dataset.api === '/me' && form.dataset.method === 'DELETE') {
    if (data.confirmation !== t.deleteWord) throw Error(t.typeDelete);
    data.confirmation = 'ELIMINA';
  }
  if (form.hasAttribute('data-record')) {
    form.dataset.key ||= crypto.randomUUID();
    data.idempotency_key = form.dataset.key;
    if (!data.evidence_url) delete data.evidence_url;
  }
  return data;
}
function bindForms(container) {
  for (const form of container.querySelectorAll('form[data-api]')) {
    const button = form.querySelector('button');
    const error = document.createElement('span');
    error.setAttribute('role','alert');
    form.append(error);
    form.addEventListener('input', () => delete form.dataset.key);
    form.addEventListener('submit',async event => {
      event.preventDefault();
      if (!t) {
        try { await translationsReady; } catch { return; }
      }
      if (button.disabled || (form.dataset.confirm && !confirm(form.dataset.confirm))) return;
      button.disabled = true;
      error.textContent = '';
      const path = form.dataset.api;
      const recordable = /^\/achievements\/[^/]+\/(progress|unlock)$/.test(path);
      const onlineOnly = !recordable && /^\/(collections|achievements)(\/|$)/.test(path);
      // Explain a slow request without aborting it, since it may still succeed.
      const slow = onlineOnly && setTimeout(() => error.textContent = t.needsConnection, 5000);
      try {
        const file = form.elements.backup?.files[0];
        if (file && file.size > 16*1024*1024) throw Error(t.fileLimit);
        const method = form.dataset.method || 'POST';
        const account = document.body.dataset.account;
        const data = file ? null : payload(form);
        const clears = ['/logout','/password'].includes(path) ||
          (method === 'DELETE' && (path === '/me' || form.hasAttribute('data-current')));
        if (clears && account && LifeSync.available && (await LifeSync.read(account))?.queue.length &&
            !confirm(t.loseChanges)) {
          button.disabled = false;
          return;
        }

        let result;
        const device = (recordable || onlineOnly) && await LifeSync.current(account);
        // Send earlier work first, so this change cannot make it conflict.
        if (onlineOnly && device?.queue.length && (await LifeSync.sync(account)).offline) {
          throw new TypeError('Server unavailable');
        }
        if (recordable && (device || document.body.hasAttribute('data-shell'))) {
          result = await Device.submit(form,data);
          if (!result) return;
        } else {
          if (path === '/me' && method === 'PATCH') await Locale.catalog(data.language);
          const headers = {'Content-Type':'application/json','X-Life-CSRF':'1'};
          if (account) headers['X-Life-Account'] = account;
          const response = await fetch('/api/v1'+path,{
            method,headers,body:file ? await file.text() : JSON.stringify(data)
          });
          result = await response.json();
          if (!response.ok) {
            if (response.status === 401 && account) await LifeSync.pause(account);
            throw Error(result.detail || t.saveFailed);
          }
        }
        if (onlineOnly && device) {
          // The change is saved. Give the local copy a moment to include it.
          await Promise.race([LifeSync.sync(account).catch(() => {}),
            new Promise(resolve => setTimeout(resolve,1200))]);
        }
        if (path === '/me' && method === 'PATCH') await LifeSync.preferences(account,result);
        if (clears) await LifeSync.forget(account);
        if (result.token) {
          const panel = document.querySelector('#issued');
          panel.hidden = false;
          panel.querySelector('textarea').value = result.token;
          panel.querySelector('textarea').select();
          return;
        }
        const celebration = form.hasAttribute('data-record') && (result.unlocked_at || result.unlocked) && !path.endsWith('corrections');
        sessionStorage.setItem('notice', celebration ? 'celebrate' : 'done');
        location.assign((form.dataset.next || location.pathname).replace('{id}',result.id));
      } catch (e) {
        error.textContent = e instanceof TypeError || e instanceof SyntaxError
          ? (onlineOnly ? t.needsConnection : t.unreachable) : t[e.message] || e.message;
        button.disabled = false;
      } finally { clearTimeout(slow); }
    });
  }
}
bindForms(document);
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
