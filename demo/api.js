/* Browser-only API adapter. Loaded exclusively by the static demo build. */
(() => {
  const KEY = 'mealio-demo-v1';
  const copy = x => JSON.parse(JSON.stringify(x));
  const fail = message => { throw new Error(message); };
  const requireItem = (items,id) => items.find(x=>x.id===Number(id)) || fail('Elemento no encontrado');
  const nextId = items => Math.max(0,...items.map(x=>x.id))+1;
  const slots = ['lunch','dinner'];
  const date = s => new Date(s+'T12:00:00');
  const key = d => [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
  const add = (s,n) => {const d=date(s);d.setDate(d.getDate()+n);return key(d)};
  const monday = s => add(s,-((date(s).getDay()+6)%7));
  const today = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  const shuffle = a => {for(let i=a.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a};
  function allocate(state, ids, kind, start){
    const days=kind==='week'?7:kind==='triweek'?21:fail('Duración inválida');
    if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||date(start).getDay()!==1)fail('El plan debe empezar en lunes');
    if(ids.length!==days*2)fail('Se necesitan exactamente '+days*2+' platos');
    const groups={lunch:[],dinner:[],any:[]};
    for(const id of ids){const d=requireItem(state.dishes,id);groups[d.default_slot].push(d.id)}
    if(slots.some(s=>groups[s].length>days))fail('Demasiadas comidas o cenas');
    let best=null;
    for(let n=0;n<160;n++){
      const pool=copy(groups);shuffle(pool.any);
      for(const s of slots)while(pool[s].length<days)pool[s].push(pool.any.pop());
      const items=[];let previous=new Set(),repetitions=0;
      for(let d=0;d<days;d++){
        const current=new Set();
        for(const s of slots){
          const a=pool[s];let candidates=a.filter(id=>!previous.has(id)&&!current.has(id));
          if(!candidates.length)candidates=a.filter(id=>!previous.has(id));
          if(!candidates.length)candidates=a;
          const counts=new Map();for(const id of a)counts.set(id,(counts.get(id)||0)+1);
          const max=Math.max(...candidates.map(id=>counts.get(id)));
          const id=shuffle([...new Set(candidates.filter(id=>counts.get(id)===max))])[0];
          a.splice(a.indexOf(id),1);repetitions+=Number(previous.has(id))+Number(current.has(id));current.add(id);
          items.push({date:add(start,d),slot:s,dish_id:id});
        }
        previous=current;
      }
      if(!best||repetitions<best.repetitions)best={items,repetitions};
      if(!repetitions)break;
    }
    return best;
  }
  function seed(){
    const records=[
      ['Lentejas estofadas','lunch','Legumbres'],['Pollo al curry','lunch','Pollo','Pechuga de pollo',12],
      ['Pasta al pesto','lunch','Pasta'],['Salmón al horno','lunch','Pescado','Salmón',10],
      ['Arroz con verduras','lunch','Vegetariano'],['Albóndigas caseras','lunch','Carne','Carne picada',12],
      ['Paella de verduras','lunch','Arroz'],['Tortilla de patatas','dinner','Huevos'],
      ['Crema de calabaza','dinner','Verduras'],['Tacos de pollo','dinner','Pollo','Pollo',8],
      ['Ensalada de burrata','dinner','Ensalada'],['Pizza casera','dinner','Horno'],
      ['Merluza con patatas','dinner','Pescado','Merluza',12],['Sándwich de aguacate','dinner','Rápido'],
      ['Comer fuera','any',''],['Cena con amigos','any','']
    ];
    const dishes=records.map(([name,default_slot,tag,ingredient,hours],i)=>({id:i+1,name,kind:i>=14?'event':'meal',default_slot,tags:tag?[tag]:[],ingredients:ingredient?[{id:1,name:ingredient,defrost_hours:hours,needs_defrost:true}]:[]}));
    const ids=dishes.slice(0,14).map(d=>d.id);
    const plans=[{id:1,name:'Semana de clásicos',kind:'week',dish_ids:ids},{id:2,name:'Menú de tres semanas',kind:'triweek',dish_ids:[...ids,...ids,...ids.slice(0,12),15,16]}];
    const state={dishes,plans,menu:[]};
    state.menu=allocate(state,plans[1].dish_ids,'triweek',monday(today())).items;
    return state;
  }
  function load(){const saved=localStorage.getItem(KEY);if(saved)return JSON.parse(saved);const s=seed();save(s);return s}
  function save(s){localStorage.setItem(KEY,JSON.stringify(s))}
  function setCell(s,day,slot,id){
    if(!slots.includes(slot))fail('Turno inválido');
    if(id!==null)requireItem(s.dishes,id);
    s.menu=s.menu.filter(x=>x.date!==day||x.slot!==slot);
    if(id!==null)s.menu.push({date:day,slot,dish_id:Number(id)});
  }
  const sorted = items => [...items].sort((a,b)=>a.name.localeCompare(b.name,'es'));
  const tally = ids => JSON.stringify([...ids].sort((a,b)=>a-b));
  window.mealioDemo=async(path,method='GET',body)=>{
    const s=load(),url=new URL(path,'https://demo.invalid'),parts=url.pathname.split('/').filter(Boolean),[resource,id,action]=parts;
    let result;
    if(resource==='dishes'){
      if(method==='GET')return sorted(s.dishes);
      if(method==='DELETE'){
        requireItem(s.dishes,id);
        if(s.menu.some(x=>x.dish_id===+id)||s.plans.some(p=>p.dish_ids.includes(+id)))fail('El plato está en uso');
        s.dishes=s.dishes.filter(d=>d.id!==+id);result=null;
      }else{
        if(!body.name.trim())fail('Nombre vacío');
        if(method==='PUT')requireItem(s.dishes,id);
        result={...body,id:method==='PUT'?+id:nextId(s.dishes),name:body.name.trim(),ingredients:body.kind==='meal'?body.ingredients.map((i,n)=>({...i,id:n+1})):[]};
        s.dishes=s.dishes.filter(d=>d.id!==result.id);s.dishes.push(result);
      }
    }else if(resource==='plans'){
      if(method==='GET')return sorted(s.plans);
      if(id==='generate')return allocate(s,body.dish_ids,body.kind,body.start);
      if(action==='apply'){
        const p=requireItem(s.plans,id),days=p.kind==='week'?7:21;
        if(!['fill','overwrite'].includes(body.mode)||date(body.start).getDay()!==1||body.items.length!==days*2||tally(body.items.map(i=>i.dish_id))!==tally(p.dish_ids))fail('Previsualización inválida');
        const expected=new Set(Array.from({length:days},(_,n)=>slots.map(slot=>add(body.start,n)+slot)).flat());
        for(const i of body.items){if(!expected.delete(i.date+i.slot)||!['any',i.slot].includes(requireItem(s.dishes,i.dish_id).default_slot))fail('Previsualización inválida')}
        let applied=0;
        for(const i of body.items){if(body.mode==='fill'&&s.menu.some(x=>x.date===i.date&&x.slot===i.slot))continue;setCell(s,i.date,i.slot,i.dish_id);applied++}
        result={applied};
      }else if(method==='DELETE'){requireItem(s.plans,id);s.plans=s.plans.filter(p=>p.id!==+id);result=null}
      else{
        if(!body.name.trim())fail('Nombre vacío');
        allocate(s,body.dish_ids,body.kind,monday(today()));
        if(method==='PUT')requireItem(s.plans,id);
        result={...body,id:method==='PUT'?+id:nextId(s.plans),name:body.name.trim()};
        s.plans=s.plans.filter(p=>p.id!==result.id);s.plans.push(result);
      }
    }else if(resource==='menu'){
      if(method==='GET')return s.menu.filter(i=>i.date>=url.searchParams.get('from')&&i.date<=url.searchParams.get('to'));
      if(id==='swap'){
        const a=body.source,b=body.target,find=c=>s.menu.find(i=>i.date===c.date&&i.slot===c.slot)?.dish_id??null;
        const x=find(a),y=find(b);setCell(s,a.date,a.slot,y);setCell(s,b.date,b.slot,x);
      }else setCell(s,id,action,body.dish_id);
      result={ok:true};
    }else fail('Operación no disponible en la demo');
    save(s);return copy(result);
  };
  window.resetMealioDemo=()=>{if(confirm('¿Restablecer todos los datos de demostración?')){localStorage.removeItem(KEY);location.href='/'}};
})();
