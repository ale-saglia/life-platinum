'use strict';
const workerReady = 'serviceWorker' in navigator
  ? navigator.serviceWorker.register('/sw.js', {updateViaCache:'none'}).then(() => navigator.serviceWorker.ready).catch(() => null)
  : Promise.resolve(null);
const zones = document.querySelector('#zones');
if (zones && Intl.supportedValuesOf) {
  for (const zone of Intl.supportedValuesOf('timeZone')) zones.append(new Option(zone,zone));
}
function configureEditor(editor) {
  const fields = editor.elements;
  function show(field, visible) {
    if (!field) return;
    field.disabled = !visible || field.hasAttribute('data-fixed');
    field.closest('label').hidden = !visible;
  }
  function adjust() {
    const platinum = fields.rarity.value === 'platinum';
    show(fields.namedItem('type'), !platinum);
    show(fields.target, !platinum && (!fields.namedItem('type') || fields.namedItem('type').value === 'count'));
    show(fields.required_for_platinum, !platinum);
    document.querySelector('#platinum-rule').hidden = !platinum;
    const rule = 'Completa tutti i trofei obbligatori della collezione';
    if (platinum && !fields.criterion.value) fields.criterion.value = rule;
    if (!platinum && fields.criterion.value === rule) fields.criterion.value = '';
  }
  editor.addEventListener('change', adjust);
  adjust();
}
if (document.querySelector('#editor')) configureEditor(document.querySelector('#editor'));

function payload(form) {
  const data = Object.fromEntries(new FormData(form));
  for (const field of form.querySelectorAll('input:not(:disabled), select:not(:disabled)')) {
    if (field.type === 'checkbox') data[field.name] = field.checked;
    if (field.type === 'number' || field.hasAttribute('data-number')) data[field.name] = Number(field.value);
    if (field.hasAttribute('data-bool')) data[field.name] = field.value === 'true';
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
      if (button.disabled || (form.dataset.confirm && !confirm(form.dataset.confirm))) return;
      button.disabled = true;
      error.textContent = '';
      try {
        const file = form.elements.backup?.files[0];
        if (file && file.size > 16*1024*1024) throw Error('Il limite è 16 MiB.');
        const path = form.dataset.api;
        const method = form.dataset.method || 'POST';
        const account = document.body.dataset.account;
        const data = file ? null : payload(form);
        const clears = ['/logout','/password'].includes(path) ||
          (method === 'DELETE' && (path === '/me' || form.hasAttribute('data-current')));
        if (clears && account && LifeSync.available && (await LifeSync.read(account))?.queue.length &&
            !confirm('Hai modifiche non inviate. Continuando le perderai. Procedere?')) {
          button.disabled = false;
          return;
        }

        let result;
        const boardChange = /^\/(collections|achievements)(\/|$)/.test(path);
        if (boardChange && (document.body.hasAttribute('data-shell') || await LifeSync.current(account))) {
          result = await Device.submit(form,data);
          if (!result) return;
        } else {
          const headers = {'Content-Type':'application/json','X-Life-CSRF':'1'};
          if (account) headers['X-Life-Account'] = account;
          const response = await fetch('/api/v1'+path,{
            method,headers,body:file ? await file.text() : JSON.stringify(data)
          });
          result = await response.json();
          if (!response.ok) {
            if (response.status === 401 && account) await LifeSync.pause(account);
            throw Error(result.detail || 'Salvataggio non riuscito');
          }
        }
        if (clears) await LifeSync.forget(account);
        if (result.token) {
          const panel = document.querySelector('#issued');
          panel.hidden = false;
          panel.querySelector('textarea').value = result.token;
          panel.querySelector('textarea').select();
          return;
        }
        const celebration = form.hasAttribute('data-record') && (result.unlocked_at || result.unlocked) && !path.endsWith('corrections');
        sessionStorage.setItem('notice', celebration ? '✦  Trofeo sbloccato!' : 'Operazione completata');
        location.assign((form.dataset.next || location.pathname).replace('{id}',result.id));
      } catch (e) {
        error.textContent = e instanceof TypeError ? 'Server non raggiungibile. Riprova.' : e.message;
        button.disabled = false;
      }
    });
  }
}
bindForms(document);
const notice = sessionStorage.getItem('notice');
if (notice) {
  sessionStorage.removeItem('notice');
  const toast = document.querySelector('#toast');
  toast.hidden = false;
  toast.textContent = notice;
  setTimeout(() => toast.hidden = true, 2500);
}
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
