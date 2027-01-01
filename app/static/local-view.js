'use strict';
// Render only ordinary, masked data. User text is always assigned via DOM properties.
const LocalView = (() => {
  const {number,day} = Locale;
  const fields = ['title','name','description','criterion','season','rarity','icon','target',
    'hidden','required_for_platinum','archived'];
  function showValue(field,value) {
    if (typeof value === 'boolean') return value ? t.yes : t.no;
    if (typeof value === 'number') return number(value);
    if (field === 'rarity' || field === 'icon') return t[value];
    return value || '—';
  }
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
    bar.setAttribute('aria-label',t.progress);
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
    container.append(node('h2',t.pendingChanges));
    for (const {change,error,status} of state.queue) {
      const current = [...state.board.achievements,...state.board.collections].find(x => x.id === change.id);
      const data = change.data;
      const title = data.hidden || current?.masked ? t.secretTitle :
        data.title || data.name || current?.title || current?.name || t.localChange;
      const text = (change.kind === 'corrections' ? t.correction : t[change.kind]) + ' · ' + title + (data.delta ? ' +' + number(data.delta) : '');
      container.append(node('small',text));
      if (!error) continue;
      const box = node('div',undefined,'conflict');
      box.append(node('p',t[error] || (status === 412 ? t.conflict : t.invalid)));
      if (current) box.append(node('p',t.server+' · ' + (current.masked ? t.secretTitle : current.title || current.name) +
        (current.target ? ' · ' + number(current.progress) + ' / ' + number(current.target) : '') +
        (current.status ? ' · ' + t[current.status] : '')));
      if (data.note && !current?.masked) box.append(node('p',data.note));
      if (data.value !== undefined) box.append(node('p',t.localValue+' · ' + number(data.value)));
      if (status === 412 && current) {
        if (change.kind.startsWith('edit') && !current.masked && !data.hidden) {
          for (const field of fields) {
            const server = field === 'archived' ? !!current.archived_at : current[field];
            if (field in data && server !== data[field]) {
              box.append(node('p',t[field] + ' · ' + showValue(field,server) + ' → ' + showValue(field,data[field])));
            }
          }
        }
        const retry = node('button',t.apply);
        retry.onclick = () => resolve(change.key,true);
        box.append(retry);
      }
      const discard = node('button',t.discard,'sub');
      discard.onclick = () => resolve(change.key,false);
      box.append(discard);
      container.append(box);
    }
  }

  function project(state) {
    const board = structuredClone(state.board);
    // Provisional values only. The server confirms unlocks and platinum awards.
    // Edits and corrections come from queues saved by earlier versions. Show them
    // so that a pending secret stays masked and later progress adds up.
    for (const {change,error} of state.queue) {
      if (error) break;
      const data = change.data;
      const item = [...board.achievements,...board.collections].find(x => x.id === change.id);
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
    const secrets = new Set();
    for (const a of board.achievements) {
      if (!a.hidden || a.unlocked_at) continue;
      secrets.add(a.id);
      Object.assign(a,{masked:true,title:t.secretTitle,
        description:'',criterion:t.secretContent,icon:'lock'});
    }
    for (const event of board.history) {
      if (secrets.has(event.achievement_id)) Object.assign(event,{title:t.secretTitle,icon:'lock',note:''});
    }
    return board;
  }

  function rows(container,items) {
    const list = node('div',undefined,'card list');
    if (!items.length) list.append(node('p',t.emptyTrophies,'empty'));
    for (const a of items) {
      const row = link(undefined,'/achievements/'+a.id,'row');
      const body = node('span',undefined,'grow');
      body.append(node('b',a.title),node('small',t[a.rarity] + ' · ' +
        (a.pending ? t.pending : t[a.status]) +
        (a.target ? ' · '+number(a.progress)+' / '+number(a.target) : '')));
      if (a.target) body.append(meter(a.progress,a.target));
      row.append(icon(a.icon,a.rarity),body);
      list.append(row);
    }
    container.append(list);
  }

  function journal(container,events) {
    const list = node('div',undefined,'card list');
    if (!events.length) list.append(node('p',t.emptyRecent,'empty'));
    for (const event of events) {
      const row = node('div',undefined,'row');
      const body = node('div',undefined,'grow');
      body.append(link(event.title,'/achievements/'+event.achievement_id),
        node('small',t[event.event_type]+' · '+day(event.occurred_on)));
      if (event.note) body.append(node('p',event.note));
      row.append(icon(event.icon,event.rarity),body);
      list.append(row);
    }
    container.append(list);
  }

  function onlineLink(label) {
    const target = new URL(url);
    target.searchParams.set('online','1');
    return link(label,target.pathname+target.search);
  }

  function onlineOnly(container,title) {
    const card = node('section',undefined,'card');
    card.append(node('p',t.onlineOnly),onlineLink(t.openOnline));
    container.append(heading(title),card);
  }

  function detail(container,board,item,group) {
    const card = node('section',undefined,'card feature');
    card.append(icon(item.icon,item.rarity),node('h1',item.title),
      node('small',t[item.rarity]+' · '+(item.pending ? t.pending : t[item.status])),
      node('p',item.description),node('b',item.criterion));
    if (item.target) card.append(node('p',number(item.progress)+' / '+number(item.target)),meter(item.progress,item.target));
    if (item.achieved_on) card.append(node('p',t.achieved+' '+day(item.achieved_on)));
    if (!item.masked && !group.archived_at) card.append(link(t.editTrophy+' →',path+'/edit'));
    container.append(link('← '+group.name,'/achievements?collection_id='+group.id),card);
    if (!group.archived_at && !item.archived_at) {
      if (!item.awaiting && !item.unlocked_at && item.rarity !== 'platinum') {
        const parts = new Intl.DateTimeFormat('en-CA',{timeZone:board.timezone,
          year:'numeric', month:'2-digit',day:'2-digit'}).formatToParts(new Date());
        const today = ['year','month','day'].map(k => parts.find(x => x.type === k).value).join('-');
        const form = template((item.target ? 'count' : 'manual') + '-activity').querySelector('form');
        form.dataset.api = form.dataset.api.replace('pending',item.id);
        form.dataset.next = path;
        form.dataset.revision = item.revision || '';
        form.elements.occurred_on.max = form.elements.occurred_on.value = today;
        const section = node('details',undefined,'card');
        section.open = true;
        section.append(node('summary',item.target ? t.advance : t.confirmUnlock),form);
        container.append(section);
      }
      const note = node('p',t.onlineOnly+' ');
      note.append(onlineLink(t.openOnline));
      container.append(note);
    }
    container.append(node('h2',t.recent));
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
      if (id === 'new') onlineOnly(container,collection ? t.newCollection : t.newTrophy);
      else if (edit) onlineOnly(container,collection ? t.editCollection : t.editTrophy);
      else if (item && group) detail(container,board,item,group);
      else container.append(node('p',t.missingLocal),link(t.goTrophies,'/achievements'));
    } else if (section === 'achievements') {
      container.append(heading(group?.name || t.trophies,link('+ '+t.newTrophy,
        '/achievements/new'+(group && !group.archived_at ? '?collection_id='+group.id : ''),'button')));
      const input = node('input');
      input.type='search';
      input.placeholder=t.localSearch;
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
      container.append(heading(t.journal),node('p',t.recentEvents));
      journal(container,board.history.filter(e => !query.get('achievement_id') || e.achievement_id === query.get('achievement_id')));
    } else if (section === 'settings' || section === 'login') {
      container.append(heading(t.profile),node('p',t.profileOnline),
        link(t.openProfile,'/settings?online=1'));
    } else {
      if (!collection) {
        const home = template('local-home');
        const stats = board.stats;
        home.querySelector('.score').append(number(stats.unlocked),node('span',' / '+number(stats.total)));
        home.querySelector('progress').max = stats.total || 1;
        home.querySelector('progress').value = stats.unlocked;
        home.querySelectorAll('[data-count]').forEach(x => x.textContent=number(stats.rarities[x.dataset.count]));
        container.append(home);
      }
      container.append(heading(t.collections,link('+ '+t.newGroup,'/collections/new','button')));
      const cards = node('div',undefined,'groups');
      for (const c of groups.filter(g => !!g.archived_at === (query.get('archived') === 'true'))) {
        const card = node('article',undefined,'card group');
        card.append(icon(c.icon),link(c.name,'/achievements?collection_id='+c.id+(c.archived_at?'&archived=true':'')),
          node('small',c.pending ? t.pending : number(c.completed)+' / '+number(c.required)+' '+t.required),
          meter(c.completed,c.required),link(t.edit,'/collections/'+c.id+'/edit'));
        cards.append(card);
      }
      container.append(cards);
      if (collection) container.append(link(t.archive,'/collections?archived=true'));
      else {
        container.append(node('h2',t.recentTrophies));
        rows(container,board.achievements.filter(active).slice(0,5));
      }
    }
    bindForms(container);
  }
  return {render,pending};
})();
