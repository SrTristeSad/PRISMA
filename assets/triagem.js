(() => {
  'use strict';
  const el=id=>document.getElementById(id);
  const add=(parent,tag,cls,txt)=>{
    const n=document.createElement(tag);
    if(cls)n.className=cls;
    if(txt!==undefined)n.textContent=txt;
    return parent.appendChild(n);
  };
  const report=window.PRISMA_TRIAGEM;
  if(!report || report.versao!==1){
    el('empty').hidden=false;
    el('empty').textContent='Nenhum relatório de triagem publicado.';
    return;
  }
  const labels={
    'url-ja-cadastrada':'URL já cadastrada',
    'formato-fora-da-triagem':'Formato fora da triagem',
    'metadados-insuficientes':'Metadados insuficientes',
    'sem-comparacao':'Sem comparação possível',
    'sugestao-forte-revisar':'Sugestão forte · revisar',
    'inconclusiva-revisar':'Inconclusiva · revisar',
    'sugestao-fraca-revisar':'Sugestão fraca · revisar',
    'ja-revisada':'Já revisada'
  };
  const label=v=>labels[v]||v.replaceAll('-',' ');
  const norm=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
  const rows=report.registros;
  const status=report.situacoes;
  el('total').textContent=report.total;
  el('compared').textContent=report.comparadas;
  el('known').textContent=status['url-ja-cadastrada']||0;
  el('strong').textContent=status['sugestao-forte-revisar']||0;
  function link(parent,url,text){
    try{
      const u=new URL(url);
      if(u.protocol!=='https:'||!['g1.globo.com','ge.globo.com','gshow.globo.com','memoriaglobo.globo.com','oglobo.globo.com','globoplay.globo.com'].includes(u.hostname)||u.username||u.password)return;
      const a=add(parent,'a','source-link',text);
      a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';
    }catch{}
  }
  function fill(id,values){
    for(const v of [...new Set(values.filter(Boolean))].sort()){
      add(el(id),'option','',label(v)).value=v;
    }
  }
  fill('status',rows.map(r=>r.situacao));
  fill('sector',rows.map(r=>r.setor_sugerido));
  function render(){
    const q=norm(el('search').value.trim());
    const selected=rows.filter(x=>(!q||norm([x.titulo,x.url,...x.sugestoes.map(s=>s.rotulo)].join(' ')).includes(q))&&
      (!el('status').value||x.situacao===el('status').value)&&(!el('sector').value||x.setor_sugerido===el('sector').value));
    const target=el('cards');target.replaceChildren();
    // Priorizar os pares que o verificador pede para revisar.
    selected.sort((a,b)=>(b.sugestoes[0]?.pontuacao_verificadora??-1)-(a.sugestoes[0]?.pontuacao_verificadora??-1));
    for(const r of selected){
      const card=add(target,'article','item');
      add(card,'span','chip warning',label(r.situacao));
      add(card,'h3','',r.titulo||'Título ainda indisponível');
      add(card,'div','meta',r.setor_sugerido||'Não classificado');
      if(r.data_publicacao)add(card,'p','meta',r.data_publicacao+' · informação do editor, pendente de revisão');
      else if(r.data_indicada_url)add(card,'p','meta',r.data_indicada_url+' · data indicada na URL');
      link(card,r.url,'Abrir publicação');
      if(r.eventos_existentes?.length)add(card,'p','meta','Vínculos existentes: '+r.eventos_existentes.join(', '));
      for(const s of r.sugestoes){
        const detail=add(card,'div','source');
        add(detail,'div','meta',s.tipo==='acervo'?'Acontecimento do acervo':'Outra publicação pendente');
        add(detail,'h4','event-title',s.rotulo);
        add(detail,'div','meta','Exploradora: '+s.semelhanca_exploradora.toFixed(2)+' · Verificadora: '+s.pontuacao_verificadora.toFixed(2));
        add(detail,'span','chip',s.prioridade+' · não confirmada');
        if(s.aviso)add(detail,'p','meta',s.aviso);
        link(detail,s.url,'Consultar fonte sugerida');
      }
    }
    el('count').textContent=selected.length+' candidato(s)';
    el('empty').hidden=selected.length>0;
    el('empty').textContent='Nenhum candidato corresponde aos filtros.';
  }
  for(const id of ['search','status','sector'])el(id).addEventListener('input',render);
  render();
})();
