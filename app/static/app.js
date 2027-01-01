'use strict';
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
const zones = document.querySelector('#zones');
if (zones && Intl.supportedValuesOf) {
  for (const zone of Intl.supportedValuesOf('timeZone')) zones.append(new Option(zone,zone));
}
const editor = document.querySelector('#editor');
if (editor) {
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
    const rule = 'Completa tutti i trofei obbligatori della collezione';
    if (platinum && !fields.criterion.value) fields.criterion.value = rule;
    if (!platinum && fields.criterion.value === rule) fields.criterion.value = '';
  }
  editor.addEventListener('change', adjust);
  adjust();
}
function payload(form) {
  const data = Object.fromEntries(new FormData(form));
  for (const field of form.querySelectorAll('input:not(:disabled), select')) {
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
for (const form of document.querySelectorAll('form[data-api]')) {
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
      const response = await fetch('/api/v1'+form.dataset.api,{
        method: form.dataset.method || 'POST',
        headers: {'Content-Type':'application/json','X-Life-CSRF':'1'},
        body: file ? await file.text() : JSON.stringify(payload(form))
      });
      const result = await response.json();
      if (!response.ok) throw Error(result.detail || 'Salvataggio non riuscito');
      if (result.token) {
        const panel = document.querySelector('#issued');
        panel.hidden = false;
        panel.querySelector('textarea').value = result.token;
        panel.querySelector('textarea').select();
        return;
      }
      const celebration = form.hasAttribute('data-record') && result.unlocked_at && !form.dataset.api.endsWith('corrections');
      sessionStorage.setItem('notice', celebration ? '✦  Trofeo sbloccato!' : 'Operazione completata');
      location.assign((form.dataset.next || location.pathname).replace('{id}',result.id));
    } catch (e) {
      error.textContent = e instanceof TypeError ? 'Connessione assente. Riprova.' : e.message;
      button.disabled = false;
    }
  });
}
const notice = sessionStorage.getItem('notice');
if (notice) {
  sessionStorage.removeItem('notice');
  const toast = document.querySelector('#toast');
  toast.hidden = false;
  toast.textContent = notice;
  setTimeout(() => toast.hidden = true, 2500);
}
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
