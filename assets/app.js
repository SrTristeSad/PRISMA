(() => {
  'use strict';
  const db = window.PRISMA_ACERVO;
  const el = id => document.getElementById(id);
  const node = (tag, cls, txt) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt !== undefined) e.textContent = txt;
    return e;
  };
  const add = (parent, tag, cls, txt) => parent.appendChild(node(tag, cls, txt));
  if (!db || db.versao !== 1) {
    el('empty').hidden = false;
    el('empty').textContent = 'Não foi possível carregar o catálogo.';
    return;
  }
  const events = new Map(db.eventos.map(e => [e.id, e]));
  const sources = new Map(db.fontes.map(s => [s.id, s]));
  const rows = db.registros.map(r => ({r, e: events.get(r.evento_id), s: sources.get(r.fonte_id)}));
  const labels = {saude:'Saúde', ambiente:'Meio ambiente', ciencia:'Ciência', educacao:'Educação', politica:'Política', instituicoes:'Instituições', seguranca:'Segurança', 'nao-classificado':'Não classificado'};
  const label = key => labels[key] || key.charAt(0).toUpperCase() + key.slice(1);
  const norm = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const unknown = 'Sem data';
  const sourceDate = s => s.data_publicacao || s.data_indicada_url || null;
  const dateLabel = s => s.data_publicacao ? s.data_publicacao + ' · confirmada' :
    s.data_indicada_url ? s.data_indicada_url + ' · indicada na URL (não confirmada)' : 'Data de publicação desconhecida';
  const year = x => el('mode').value === 'event' ? String(x.e.ano) : (sourceDate(x.s)?.slice(0,4) || unknown);
  function fill(id, values, text = x => x) {
    const select = el(id), prev = select.value;
    select.replaceChildren(node('option', '', 'Todos'));
    select.firstChild.value = '';
    for (const v of [...new Set(values)].sort((a,b)=>a.localeCompare(b,'pt-BR'))) {
      const opt = add(select, 'option', '', text(v));
      opt.value = v;
    }
    select.value = [...select.options].some(o => o.value === prev) ? prev : '';
  }
  fill('sector', rows.map(x=>x.e.setor), label);
  fill('vehicle', rows.map(x=>x.s.veiculo));
  const group = (items, key) => {
    const result = new Map();
    for (const item of items) {
      const k = key(item);
      if (!result.has(k)) result.set(k, []);
      result.get(k).push(item);
    }
    return result;
  };
  function sourceCard(parent, items) {
    const {s} = items[0];
    const card = add(parent, 'div', 'source');
    add(card,'div','meta',s.veiculo + ' · ' + dateLabel(s));
    const a = add(card,'a','source-link',s.titulo_original || 'Abrir fonte original');
    a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    const details = add(card,'details','details');
    add(details,'summary','',items.length + (items.length === 1 ? ' resumo autoral' : ' resumos autorais'));
    for (const {r,e} of items) {
      add(details,'p','',r.resumo);
      add(details,'small','meta',e.ano + ' · ' + r.id + ' · ' + r.origem);
    }
    if (s.autor) add(details,'p','meta','Autoria: '+s.autor);
    add(details,'p','meta','Metadados: '+(s.verificacao === 'metadados-pendentes' ? 'revisão pendente' : s.verificacao));
  }
  function render() {
    const q = norm(el('search').value.trim());
    const pool = rows.filter(x => (!q || norm([x.r.resumo,x.e.rotulo,x.e.setor,label(x.e.setor),x.s.veiculo,x.s.titulo_original,x.s.url].join(' ')).includes(q)) &&
      (!el('sector').value || x.e.setor === el('sector').value) &&
      (!el('vehicle').value || x.s.veiculo === el('vehicle').value) &&
      (!el('scope').value || (el('scope').value === 'intensivo' ? x.e.ano >= 2000 : x.e.ano < 2000)));
    fill('period', pool.map(year));
    const selected = pool.filter(x=>!el('period').value || year(x)===el('period').value);
    const sourceSet = new Set(selected.map(x=>x.s.id));
    el('event-count').textContent = new Set(selected.map(x=>x.e.id)).size;
    el('source-count').textContent = sourceSet.size;
    el('record-count').textContent = selected.length;
    el('dated-count').textContent = [...sourceSet].filter(id=>sources.get(id).data_publicacao).length;
    el('count').textContent = selected.length+' resumo(s)';
    const nav = el('years'); nav.replaceChildren();
    const years = group(pool,year);
    const order = (a,b) => a === unknown ? 1 : b === unknown ? -1 : b.localeCompare(a);
    for (const key of [...years.keys()].sort(order)) {
      const n = new Set(years.get(key).map(x=>el('mode').value === 'event' ? x.e.id : x.s.id)).size;
      const btn = add(nav,'button','year-btn',key+' · '+n);
      btn.type = 'button'; btn.setAttribute('aria-pressed',String(el('period').value===key));
      btn.addEventListener('click',()=>{el('period').value=el('period').value===key?'':key;render();});
    }
    const target=el('cards'); target.replaceChildren();
    for (const [key, items] of [...group(selected,year)].sort((a,b)=>order(a[0],b[0]))) {
      const section=add(target,'section','year-section');
      add(section,'h3','year-title',key);
      if(el('mode').value==='event'){
        for(const [,eventRows] of group(items,x=>x.e.id)){
          const e=eventRows[0].e, card=add(section,'article','item');
          add(card,'h4','event-title',e.rotulo.charAt(0).toUpperCase()+e.rotulo.slice(1));
          add(card,'span','chip',label(e.setor));
          add(card,'p','meta',new Set(eventRows.map(x=>x.s.id)).size+' fonte(s) · '+eventRows.length+' resumo(s)');
          for(const [,sourceRows] of group(eventRows,x=>x.s.id)) sourceCard(card,sourceRows);
        }
      }else{
        const sorted=[...group(items,x=>x.s.id).values()].sort((a,b)=>(sourceDate(b[0].s)||'').localeCompare(sourceDate(a[0].s)||''));
        for(const sourceRows of sorted) sourceCard(add(section,'article','item'),sourceRows);
      }
    }
    el('empty').hidden=selected.length!==0;
  }
  for (const id of ['search','sector','vehicle','scope','period']) el(id).addEventListener('input',render);
  el('mode').addEventListener('change',()=>{el('period').value='';render();});
  render();
})();
