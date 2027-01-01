'use strict';
// Render only ordinary, masked data. User text is always assigned via DOM properties.
const LocalView = (() => {
  const labels = {bronze:'Bronzo',silver:'Argento',gold:'Oro',platinum:'Platino',
    locked:'Bloccato',in_progress:'In corso',unlocked:'Sbloccato',progress:'Progresso',
    unlock:'Sblocco',correction:'Correzione',corrections:'Correzione',
    newCollection:'Nuova collezione',editCollection:'Modifica collezione',
    newTrophy:'Nuovo trofeo',editTrophy:'Modifica trofeo'};
  const fieldLabels = {title:'Titolo',name:'Nome',description:'Descrizione',criterion:'Criterio',
    season:'Campagna',rarity:'Rarità',icon:'Icona',target:'Obiettivo',hidden:'Segreto',
    required_for_platinum:'Necessario per il platino',archived:'Archiviato'};
  const showValue = value => typeof value === 'boolean' ? (value ? 'Sì' : 'No') : (value || '—');
  const url = new URL(location.pathname === '/offline'
    ? new URLSearchParams(location.search).get('view') || '/' : location.href,location.origin);
  const path = url.pathname;
  const query = url.searchParams;
  const template = id => document.getElementById(id).content.cloneNode(true);
  function node(tag,text,css) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (css) element.className = css;
    return element;
  }
  function link(label,href,css) {
    const a = node('a',label,css);
    a.href = href;
    return a;
  }
  function icon(name,rarity='') {
    const badge = node('span',undefined,'symbol ' + rarity);
    const index = ['star','peak','music','compass','heart','bolt','cup','moon','lock'].indexOf(name);
    badge.append(template('local-icons').children[Math.max(0,index)]);
    return badge;
  }
  function heading(title,action) {
    const box = node('div',undefined,'between heading');
    box.append(node('h1',title));
    if (action) box.append(action);
    return box;
  }
  function meter(value,max) {
    const bar = node('progress');
    bar.max = max || 1;
    bar.value = value;
    bar.setAttribute('aria-label','Progresso');
    return bar;
  }

  let drawn;
  function pending(container,state,resolve) {
    // Another tab or the worker can trigger a refresh while a button is pressed.
    // Replacing unchanged buttons would swallow that click.
    const ids = new Set(state.queue.map(({change}) => change.id));
    const content = JSON.stringify([state.queue,
      [...state.board.achievements,...state.board.collections].filter(x => ids.has(x.id))]);
    if (container.childElementCount && content === drawn) return;
    drawn = content;
    container.replaceChildren();
    container.hidden = !state.queue.length;
    if (container.hidden) return;
    container.append(node('h2','Da sincronizzare'));
    for (const {change,error,status} of state.queue) {
      const current = [...state.board.achievements,...state.board.collections].find(x => x.id === change.id);
      const data = change.data;
      const title = data.hidden || current?.masked ? 'Trofeo segreto' :
        data.title || data.name || current?.title || current?.name || 'Modifica locale';
      const text = labels[change.kind] + ' · ' + title + (data.delta ? ' +' + data.delta : '');
      container.append(node('small',text));
      if (!error) continue;
      const box = node('div',undefined,'conflict');
      box.append(node('p',error));
      if (current) box.append(node('p','Sul server · ' + (current.title || current.name) +
        (current.target ? ' · ' + current.progress + ' / ' + current.target : '') +
        (current.status ? ' · ' + labels[current.status] : '')));
      if (data.note && !current?.masked) box.append(node('p',data.note));
      if (data.value !== undefined) box.append(node('p','Valore locale · ' + data.value));
      if (status === 412 && current) {
        if (change.kind.startsWith('edit') && !current.masked && !data.hidden) {
          for (const [field,label] of Object.entries(fieldLabels)) {
            const server = field === 'archived' ? !!current.archived_at : current[field];
            if (field in data && showValue(server) !== showValue(data[field])) {
              box.append(node('p',label + ' · ' + showValue(server) + ' → ' + showValue(data[field])));
            }
          }
        }
        const retry = node('button','Applica la mia modifica');
        retry.onclick = () => resolve(change.key,true);
        box.append(retry);
      }
      const discard = node('button','Scarta modifica','sub');
      discard.onclick = () => resolve(change.key,false);
      box.append(discard);
      container.append(box);
    }
  }

  function project(state) {
    const board = structuredClone(state.board);
    // Provisional values only. The server confirms unlocks and platinum awards.
    for (const {change,error} of state.queue) {
      if (error) break;
      const data = change.data;
      const id = LifeSync.target(change);
      if (change.kind === 'newCollection') {
        board.collections.unshift({...data,id,required:0,completed:0,pending:true});
      } else if (change.kind === 'newTrophy') {
        board.achievements.unshift({...data,id,status:'locked',progress:0,pending:true});
      } else {
        const item = [...board.achievements,...board.collections].find(x => x.id === id);
        if (!item) continue;
        item.pending = true;
        if (change.kind.startsWith('edit')) {
          Object.assign(item,data);
          if ('archived' in data) item.archived_at = data.archived;
        } else if (change.kind === 'progress') item.progress += data.delta;
        else if (change.kind === 'corrections') {
          if (item.target) item.progress = data.value;
          if (data.value < (item.target || 1)) item.unlocked_at = item.achieved_on = null;
        }
        if (change.kind === 'unlock' || (item.target && item.progress >= item.target)) item.awaiting = true;
      }
    }
    const secrets = new Set();
    for (const a of board.achievements) {
      if (!a.hidden || a.unlocked_at) continue;
      secrets.add(a.id);
      Object.assign(a,{masked:true,title:'Trofeo segreto',
        description:'',criterion:'Contenuto nascosto',icon:'lock'});
    }
    for (const event of board.history) {
      if (secrets.has(event.achievement_id)) Object.assign(event,{title:'Trofeo segreto',icon:'lock',note:''});
    }
    return board;
  }

  function rows(container,items) {
    const list = node('div',undefined,'card list');
    if (!items.length) list.append(node('p','Nessun trofeo in questa vista.','empty'));
    for (const a of items) {
      const row = link(undefined,'/achievements/'+a.id,'row');
      const body = node('span',undefined,'grow');
      body.append(node('b',a.title),node('small',labels[a.rarity] + ' · ' +
        (a.pending ? 'In attesa' : labels[a.status]) +
        (a.target ? ' · '+a.progress+' / '+a.target : '')));
      if (a.target) body.append(meter(a.progress,a.target));
      row.append(icon(a.icon,a.rarity),body);
      list.append(row);
    }
    container.append(list);
  }

  function journal(container,events) {
    const list = node('div',undefined,'card list');
    if (!events.length) list.append(node('p','Nessuna attività recente.','empty'));
    for (const event of events) {
      const row = node('div',undefined,'row');
      const body = node('div',undefined,'grow');
      body.append(link(event.title,'/achievements/'+event.achievement_id),
        node('small',labels[event.event_type]+' · '+event.occurred_on));
      if (event.note) body.append(node('p',event.note));
      row.append(icon(event.icon,event.rarity),body);
      list.append(row);
    }
    container.append(list);
  }

  function editor(container,board,collection,item) {
    const resource = collection ? 'collections' : 'achievements';
    const form = template(collection ? 'collection-fields' : 'trophy-fields').querySelector('form');
    const fields = form.elements;
    if (!collection) {
      for (const c of board.collections.filter(x => !x.archived_at)) {
        const selected = query.get('collection_id') ? query.get('collection_id') === c.id : c.is_default;
        fields.collection_id.add(new Option(c.name,c.id,selected,selected));
      }
    }
    if (item) {
      if (item.masked) {
        container.append(node('p','Per rivelare un segreto apri l’editor online.'));
        return;
      }
      form.dataset.api = '/' + resource + '/' + item.id;
      form.dataset.method = 'PATCH';
      form.dataset.revision = item.revision || '';
      form.dataset.next = '/' + resource + (collection ? '' : '/' + item.id);
      if (!collection) {
        fields.collection_id.closest('label').remove();
        fields.namedItem('type').dataset.fixed = '';
        for (const option of fields.rarity.options) {
          option.disabled = (item.rarity === 'platinum') !== (option.value === 'platinum');
        }
      }
      for (const field of form.querySelectorAll('[name]')) {
        const value = item[field.name];
        if (field.type === 'checkbox') field.checked = !!value;
        else if (field.type === 'radio') field.checked = field.value === value;
        else field.value = value ?? '';
      }
    }
    container.append(heading(item ? 'Modifica' : collection ? 'Nuova collezione' : 'Nuovo trofeo'),form);
    if (!collection) configureEditor(form);
    if (item && !item.is_default) {
      const archive = node('form');
      Object.assign(archive.dataset,{api:form.dataset.api,method:'PATCH',next:'/'+resource,
        revision:form.dataset.revision,confirm:'Confermi la modifica dell’archivio?'});
      const field = node('input');
      Object.assign(field,{type:'hidden',name:'archived',value:String(!item.archived_at)});
      field.dataset.bool = '';
      archive.append(field,node('button',item.archived_at ? 'Ripristina' : 'Archivia','sub'));
      container.append(archive);
    }
  }

  function detail(container,board,item,group) {
    const card = node('section',undefined,'card feature');
    card.append(icon(item.icon,item.rarity),node('h1',item.title),
      node('small',labels[item.rarity]+' · '+(item.pending ? 'In attesa' : labels[item.status])),
      node('p',item.description),node('b',item.criterion));
    if (item.target) card.append(node('p',item.progress+' / '+item.target),meter(item.progress,item.target));
    if (item.achieved_on) card.append(node('p','Conquistato il '+item.achieved_on));
    if (!item.masked && !group.archived_at) card.append(link('Modifica trofeo →',path+'/edit'));
    container.append(link('← '+group.name,'/achievements?collection_id='+group.id),card);
    if (!group.archived_at && !item.archived_at && !item.awaiting) {
      const parts = new Intl.DateTimeFormat('en-CA',{timeZone:board.timezone,
        year:'numeric', month:'2-digit',day:'2-digit'}).formatToParts(new Date());
      const today = ['year','month','day'].map(k => parts.find(x => x.type === k).value).join('-');
      for (const mode of ['activity','correction']) {
        const correction = mode === 'correction';
        if (!correction && (item.unlocked_at || item.rarity === 'platinum')) continue;
        const form = template((item.target ? 'count-' : 'manual-') + mode).querySelector('form');
        form.dataset.api = form.dataset.api.replace('pending',item.id);
        form.dataset.next = path;
        form.dataset.revision = item.revision || '';
        form.elements.occurred_on.max = form.elements.occurred_on.value = today;
        if (correction && item.target) form.elements.namedItem('value').value = item.progress;
        if (correction && item.rarity === 'platinum') form.querySelector('option[value="1"]').remove();
        const section = node('details',undefined,'card');
        section.open = !correction;
        section.append(node('summary',correction ? 'Correggi un errore' :
          item.target ? 'Avanzamento' : 'Conferma sblocco'),form);
        container.append(section);
      }
    }
    container.append(node('h2','Attività recenti'));
    journal(container,board.history.filter(e => e.achievement_id === item.id));
  }

  function render(container,state) {
    const board = project(state);
    const groups = board.collections;
    const active = a => !a.archived_at && !groups.find(c => c.id === a.collection_id)?.archived_at;
    const [,section,id,edit] = path.split('/');
    const collection = section === 'collections';
    const item = (collection ? groups : board.achievements).find(x => x.id === id);
    const group = groups.find(c => c.id === (item?.collection_id || query.get('collection_id')));
    document.querySelectorAll('nav a').forEach(a => {
      if (a.pathname === '/'+section) a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    });
    const search = container.querySelector('input[type=search]')?.value;
    container.replaceChildren();
    container.classList.toggle('narrow',!!id || section === 'history');
    if ((collection || section === 'achievements') && id) {
      if (id === 'new' || (item && edit)) editor(container,board,collection,item);
      else if (item && group) detail(container,board,item,group);
      else container.append(node('p','Elemento non disponibile nella copia locale.'),link('Vai ai trofei','/achievements'));
    } else if (section === 'achievements') {
      container.append(heading(group?.name || 'Trofei',link('+ Nuovo trofeo',
        '/achievements/new'+(group && !group.archived_at ? '?collection_id='+group.id : ''),'button')));
      const input = node('input');
      input.type='search';
      input.placeholder='Cerca nella copia locale…';
      input.value=search ?? query.get('q') ?? '';
      const list=node('section');
      function filter() {
        list.replaceChildren();
        const items=board.achievements.filter(a =>
          active(a) !== (query.get('archived')==='true') && (!group || a.collection_id===group.id) &&
          (!query.get('rarity') || query.get('rarity') === a.rarity) &&
          (!query.get('status') || query.get('status') === a.status) &&
          (!query.get('season') || groups.find(c=>c.id===a.collection_id)?.season===query.get('season')) &&
          [a.title,a.criterion,a.description].join(' ').toLowerCase().includes(input.value.toLowerCase()));
        rows(list,items);
      }
      input.oninput=filter;
      container.append(input,list);
      filter();
    } else if (section === 'history') {
      container.append(heading('Diario'),node('p','Ultimi 100 eventi sincronizzati'));
      journal(container,board.history.filter(e => !query.get('achievement_id') || e.achievement_id === query.get('achievement_id')));
    } else if (section === 'settings' || section === 'login') {
      container.append(heading('Profilo'),node('p','Per gestire l’account e i backup torna online.'),
        link('Apri il profilo online','/settings?online=1'));
    } else {
      if (!collection) {
        const home = template('local-home');
        const stats = board.stats;
        home.querySelector('.score').append(String(stats.unlocked),node('span',' / '+stats.total));
        home.querySelector('progress').max = stats.total || 1;
        home.querySelector('progress').value = stats.unlocked;
        home.querySelectorAll('[data-count]').forEach(x => x.textContent=stats.rarities[x.dataset.count]);
        container.append(home);
      }
      container.append(heading('Collezioni',link('+ Nuova','/collections/new','button')));
      const cards = node('div',undefined,'groups');
      for (const c of groups.filter(g => !!g.archived_at === (query.get('archived') === 'true'))) {
        const card = node('article',undefined,'card group');
        card.append(icon(c.icon),link(c.name,'/achievements?collection_id='+c.id+(c.archived_at?'&archived=true':'')),
          node('small',c.pending ? 'In attesa' : c.completed+' / '+c.required+' obbligatori'),
          meter(c.completed,c.required),link('Modifica','/collections/'+c.id+'/edit'));
        cards.append(card);
      }
      container.append(cards);
      if (collection) container.append(link('Archivio','/collections?archived=true'));
      else {
        container.append(node('h2','Trofei recenti'));
        rows(container,board.achievements.filter(active).slice(0,5));
      }
    }
    bindForms(container);
  }
  return {render,pending};
})();
