// Drive the same selectors, paging, parameter fields and clipboard button as a user.
window.h = (() => {
  const q=document.querySelector('#query-frame').contentDocument;
  const by=id=>q.getElementById(id);
  const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  async function wait(check,label,timeout=10000) {
    const start=Date.now();
    while(Date.now()-start<timeout){const result=check();if(result)return result;await sleep(16);}
    throw new Error(label+' · '+(by('sq-status')?.textContent||'')+' · '+(by('mq-notice')?.textContent||''));
  }
  function field(id,value) {
    const input=by(id);if(!input)throw new Error('Missing '+id);
    input.value=value;input.dispatchEvent(new Event('change',{bubbles:true}));
  }
  async function model(name) {
    const input=by('mq-model');input.focus();input.click();
    const val='HBDS/'+name+'/'+name+'.json';
    const opt=await wait(()=>[...by('mq-model-list').querySelectorAll('[role=option]')].find(n=>n.dataset.value===val),name);
    opt.click();
    await wait(()=>by('mq-model').dataset.value===val&&!by('mq-functor').disabled,'Source selection',50000);
    await wait(()=>by('sq-builder').dataset.model?.replace(/\.json$/,'')===name && by('sq-functor')&&!by('sq-functor').disabled,'Loaded '+name);
    by('sq-functor').focus();
  }
  async function pick(id,ref) {
    const control=await wait(()=>by(id),id),value=JSON.stringify([ref.type,ref.id,ref.direction||'forward']);
    if(![...control.options].some(o=>o.value===value)){
      const search=control.closest('.sq-picker').querySelector('input');search.value=ref.id;search.dispatchEvent(new Event('input'));
    }
    await wait(()=>[...control.options].some(o=>o.value===value),id+' '+value);
    field(id,value);
  }
  async function add(step,i) {
    by('sq-add').click();
    await wait(()=>by('sq-step-'+i),'Step '+i);field('sq-step-'+i,step.functor);
    for(const [name,value] of Object.entries(step.params||{})){
      const id='sq-step-'+i+'-';
      if(['relation','endpoint','attribute'].includes(name))await pick(id+name,value);
      if(name==='range'||name==='equals'){
        field(id+'match',name);
        const v=name==='range'?Object.values(value)[0]:value;
        const t=v===null?'null':typeof v==='string'?(/^\d{4}-\d{2}-\d{2}$/.test(v)?'date':'text'):typeof v;
        field(id+'value-type',t);
        if(name==='range')for(const [bound,n] of Object.entries(value))field(id+bound,n);
        else if(v!==null)field(id+'value',String(value));
      }
    }
  }
  async function result(){
    await wait(()=>!by('sq-copy').disabled,'Complete result');
    window.queryCopy=null;
    Object.defineProperty(q.defaultView.navigator,'clipboard',{configurable:true,value:{writeText:async value=>{window.queryCopy=value;}}});
    by('sq-copy').click();return JSON.parse(await wait(()=>window.queryCopy,'Copied result')).result;
  }
  async function run(query) {
    if(!by('sq-type')) by('sq-switch-input').click();
    field('sq-type',query.input.type);
    if(query.input.all){await wait(()=>[...by('sq-element').options].some(o=>o.value==='*'),'All choices');field('sq-element','*');}
    else for(const item of query.input.items)await pick('sq-element',item);
    for(const [i,step] of query.steps.entries())await add(step,i);
    return result();
  }
  function diagram(){return document.querySelector('#query-preview-frame').contentDocument;}
  return {q,by,wait,field,model,pick,add,result,run,diagram};
})();
