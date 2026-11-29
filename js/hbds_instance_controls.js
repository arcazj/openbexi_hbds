// Generic optional parameters for saved-instance functors. No domain-specific fields.
export function renderInstanceParameters(container, index, step, changed, prefix) {
  container.replaceChildren(); container.className = 'mq-instance-parameters';
  const row = document.createElement('div'); row.className = 'mq-filter-fields';
  const field = (label, key, choices, value, update, type = 'text') => {
    const wrap = document.createElement('div'); wrap.className = 'mq-field';
    const caption = document.createElement('label'); caption.textContent = label; caption.htmlFor = `${prefix}-${key}`;
    const input = document.createElement(choices ? 'select' : 'input'); input.id = caption.htmlFor;
    if (choices) for (const [id, text] of choices) { const option = document.createElement('option'); option.value = id; option.textContent = text; input.append(option); }
    else input.type = type;
    input.value = value ?? ''; input.addEventListener('change', () => update(input.value));
    wrap.append(caption,input); row.append(wrap); return input;
  };
  const rerender = () => { renderInstanceParameters(container,index,step,changed,prefix); changed(); };
  if (step.functor === 'OATTN') {
    step.filter ||= {mode:'any',valueType:'text',value:'',min:'',max:''};
    const f = step.filter;
    field('Match','match',[['any','Any value'],['equals','Equals'],['range','Inclusive range']],f.mode,v=>{f.mode=v;rerender();});
    if (f.mode !== 'any') {
      field('Value type','value-type',[['text','Text'],['date','Date'],['number','Number'],['boolean','Boolean'],['null','Null'],['json','JSON value']],f.valueType,v=>{f.valueType=v;rerender();});
      if (f.mode === 'equals' && f.valueType !== 'null')
        field('Value','value',f.valueType==='boolean'?[['','Select…'],['true','true'],['false','false']]:null,f.value,v=>{f.value=v;changed();},f.valueType==='date'?'date':'text');
      if (f.mode === 'range') for (const key of ['min','max'])
        field(key==='min'?'Minimum (inclusive)':'Maximum (inclusive)',key,null,f[key],v=>{f[key]=v;changed();},f.valueType==='date'?'date':'text');
    }
  }
  if (['OPSCR','ONSCR','OPSCRC','ONSCRC'].includes(step.functor)) {
    field('Relationship','relation',[['','Choose a relationship…'],...index.byType.get('definition').map(r=>[r.id,`${r.name} · ${r.ownerName}`])],
      step.relationId,v=>{step.relationId=v;changed();});
  }
  if (['OPSCC','ONSCC','OPSCRC','ONSCRC'].includes(step.functor)) {
    field('Opposite endpoint class','class',[['','Choose a class…'],...index.byType.get('class').map(r=>[r.id,r.name])],
      step.classId,v=>{step.classId=v;changed();});
  }
  container.hidden = !row.children.length;
  if (!container.hidden) container.append(row);
}
