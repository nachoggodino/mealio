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
    if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||key(date(start))!==start)fail('Fecha inválida');
    const dishes=ids.map(id=>requireItem(state.dishes,id)).filter(d=>!d.archived);
    if(dishes.length>days*2||slots.some(s=>dishes.filter(d=>d.default_slot===s).length>days))fail('Demasiados platos para los huecos');
    const cells=Array.from({length:days},(_,n)=>slots.map(slot=>({date:add(start,n),slot,n}))).flat();
    const rows=[...dishes,...Array(cells.length-dishes.length).fill(null)];
    const costs=rows.map(d=>cells.map(c=>{if(!d)return 0;if(!['any',c.slot].includes(d.default_slot))return 1000000;const r=d.rules||{},weekday=(date(c.date).getDay()+6)%7;return Number(!!r.weekdays?.length&&!r.weekdays.includes(weekday))+Number(!!r.weekend&&weekday<5)+Number(!!r.first_days&&c.n>=r.first_days)}));
    const scale=days*2*(days-1)+1;
    const placement=costs.map((row,r)=>row.map((c,j)=>c*scale+(rows[r]?cells[j].n:0)));
    function hungarian(cost){
      const n=cost.length,u=Array(n+1).fill(0),v=u.slice(),p=u.slice(),way=u.slice();
      for(let i=1;i<=n;i++){p[0]=i;let j0=0;const dist=Array(n+1).fill(Infinity),used=Array(n+1).fill(false);
        do{used[j0]=true;const i0=p[j0];let delta=Infinity,j1=0;
          for(let j=1;j<=n;j++)if(!used[j]){const cur=cost[i0-1][j-1]-u[i0]-v[j];if(cur<dist[j]){dist[j]=cur;way[j]=j0}if(dist[j]<delta){delta=dist[j];j1=j}}
          for(let j=0;j<=n;j++){if(used[j]){u[p[j]]+=delta;v[j]-=delta}else dist[j]-=delta}j0=j1;
        }while(p[j0]!==0);
        do{const j1=way[j0];p[j0]=p[j1];j0=j1}while(j0);
      }return p.slice(1).map(r=>r-1)
    }
    function score(a){let rules=0,repetitions=0,previous=new Set(),current=new Set();a.forEach((r,j)=>{if(j%2===0){previous=current;current=new Set()}rules+=placement[r][j];if(rows[r]){const id=rows[r].id;repetitions+=Number(previous.has(id))+Number(current.has(id));current.add(id)}});return {rules,repetitions}}
    let best=null,quality=null;
    for(let n=0;n<24;n++){
      const a=hungarian(placement.map(row=>row.map(c=>c*1000+Math.floor(Math.random()*20))));let q=score(a);
      for(let k=0;k<100&&q.repetitions;k++){const x=Math.floor(Math.random()*a.length),y=Math.floor(Math.random()*a.length);[a[x],a[y]]=[a[y],a[x]];const next=score(a);if(next.rules===q.rules&&next.repetitions<=q.repetitions)q=next;else [a[x],a[y]]=[a[y],a[x]]}
      if(!quality||q.rules<quality.rules||q.rules===quality.rules&&q.repetitions<quality.repetitions){best=a;quality=q}if(!quality.repetitions)break
    }
    if(quality.rules>=1000000*scale)fail('No hay suficientes huecos compatibles');
    return {items:best.flatMap((r,j)=>rows[r]?[{date:cells[j].date,slot:cells[j].slot,dish_id:rows[r].id}]:[]),repetitions:quality.repetitions,rule_violations:best.reduce((sum,r,j)=>sum+costs[r][j],0)};
  }
  function legacyCategory(name,tags=[]){
    const text=[name,...tags].join(' ').toLowerCase().normalize('NFD').replace(/\p{M}/gu,'');
    if(/pasta|espagueti|macarron|tallarines|lasana|ravioli/.test(text))return 'pasta';
    if(/pescado|salmon|merluza|atun|bacalao|marisco|sardina|dorada|lubina/.test(text))return 'fish';
    if(/pollo/.test(text))return 'chicken';
    if(/carne|ternera|cerdo|albondiga|jamon|chorizo|cordero|bacon/.test(text))return 'meat';
    if(/vegetariano|vegano|verdura|ensalada|calabaza|aguacate|legumbre|lenteja/.test(text))return 'vegetarian';
    return null;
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
    const dishes=records.map(([name,default_slot,tag,ingredient,hours],i)=>({id:i+1,name,kind:i>=14?'event':'meal',default_slot,rules:{weekdays:[],weekend:false,first_days:null},category:i>=14?null:legacyCategory(name,tag?[tag]:[]),ingredients:ingredient?[{id:1,name:ingredient,needs_defrost:true}]:[]}));
    const ids=dishes.slice(0,14).map(d=>d.id);
    const plans=[{id:1,name:'Semana de clásicos',kind:'week',dish_ids:ids},{id:2,name:'Menú de tres semanas',kind:'triweek',dish_ids:[...ids,...ids,...ids.slice(0,12),15,16]}];
    const state={dishes,plans,menu:[]};
    state.menu=allocate(state,plans[1].dish_ids,'triweek',monday(today())).items;
    return state;
  }
  function monthShift(s,n){const d=date(s),day=d.getDate();d.setDate(1);d.setMonth(d.getMonth()+n);const end=new Date(d.getFullYear(),d.getMonth()+1,0).getDate();d.setDate(Math.min(day,end));return key(d)}
  function windowCheck(a,b=a){if(a<monthShift(today(),-6)||b>monthShift(today(),6))fail('El calendario admite seis meses anteriores y posteriores a hoy')}
  function load(){const saved=localStorage.getItem(KEY);if(saved){const s=JSON.parse(saved);for(const d of s.dishes){d.archived=!!d.archived;if(!('category' in d))d.category=d.kind==='meal'?legacyCategory(d.name,d.tags||[]):null;delete d.tags;d.rules={weekdays:[],weekend:false,first_days:null,...d.rules};for(const i of d.ingredients)delete i.defrost_hours}const low=monthShift(today(),-6),high=monthShift(today(),6);s.menu=s.menu.filter(i=>i.date>=low&&i.date<=high);save(s);return s}const s=seed();save(s);return s}
  function save(s){localStorage.setItem(KEY,JSON.stringify(s))}
  function cellIds(s,day,slot){return s.menu.filter(x=>x.date===day&&x.slot===slot).map(x=>x.dish_id)}
  function setCell(s,day,slot,ids){
    windowCheck(day);
    if(!slots.includes(slot))fail('Turno inválido');
    if(ids.length>2||new Set(ids).size!==ids.length)fail('Selecciona hasta dos platos distintos');
    for(const id of ids)requireItem(s.dishes,id);
    s.menu=s.menu.filter(x=>x.date!==day||x.slot!==slot);
    for(const id of ids)s.menu.push({date:day,slot,dish_id:Number(id)});
  }
  function validateAssignment(s,day,slot,ids){
    for(const id of ids)if(requireItem(s.dishes,id).archived&&!cellIds(s,day,slot).includes(id))fail('El plato está archivado');
  }
  function saveDish(s,body,id=null){
    if(!body.name.trim())fail('Nombre vacío');
    if(body.category!=null&&!['meat','fish','chicken','vegetarian','pasta'].includes(body.category))fail('Categoría inválida');
    const result={...body,category:body.kind==='meal'?(body.category??null):null,archived:id!==null?!!requireItem(s.dishes,id).archived:false,id:id!==null?id:nextId(s.dishes),name:body.name.trim(),ingredients:body.kind==='meal'?body.ingredients.map((i,n)=>({...i,id:n+1})):[]};
    s.dishes=s.dishes.filter(d=>d.id!==result.id);s.dishes.push(result);return result;
  }
  const sorted = items => [...items].sort((a,b)=>a.name.localeCompare(b.name,'es'));
  const tally = ids => JSON.stringify([...ids].sort((a,b)=>a-b));
  window.mealioDemo=async(path,method='GET',body)=>{
    const s=load(),url=new URL(path,'https://demo.invalid'),parts=url.pathname.split('/').filter(Boolean),[resource,id,action]=parts;
    let result;
    if(resource==='dishes'){
      if(method==='GET')return [...s.dishes].sort((a,b)=>Number(!!a.archived)-Number(!!b.archived)||b.id-a.id);
      if(method==='PATCH'&&action==='archive'){result=requireItem(s.dishes,id);result.archived=!!body.archived;save(s);return copy(result)}
      if(method==='DELETE'){
        requireItem(s.dishes,id);
        if(s.menu.some(x=>x.dish_id===+id)||s.plans.some(p=>p.dish_ids.includes(+id)))fail('El plato está en uso');
        s.dishes=s.dishes.filter(d=>d.id!==+id);result=null;
      }else{
        result=saveDish(s,body,method==='PUT'?+id:null);
      }
    }else if(resource==='plans'){
      if(method==='GET')return sorted(s.plans);
      if(id==='generate')return allocate(s,body.dish_ids,body.kind,body.start);
      if(action==='apply'){
        const p=requireItem(s.plans,id),days=p.kind==='week'?7:21;
        if(!['fill','overwrite'].includes(body.mode)||body.items.length>days*2||tally(body.items.map(i=>i.dish_id))!==tally(p.dish_ids.filter(id=>!requireItem(s.dishes,id).archived)))fail('Previsualización inválida');
        const expected=new Set(Array.from({length:days},(_,n)=>slots.map(slot=>add(body.start,n)+slot)).flat());
        for(const i of body.items){if(!expected.delete(i.date+i.slot)||!['any',i.slot].includes(requireItem(s.dishes,i.dish_id).default_slot))fail('Previsualización inválida')}
        windowCheck(body.start,add(body.start,days-1));
        if(body.mode==='overwrite')s.menu=s.menu.filter(i=>i.date<body.start||i.date>add(body.start,days-1));
        let applied=0;
        for(const i of body.items){if(body.mode==='fill'&&s.menu.some(x=>x.date===i.date&&x.slot===i.slot))continue;setCell(s,i.date,i.slot,[i.dish_id]);applied++}
        result={applied};
      }else if(method==='DELETE'){requireItem(s.plans,id);s.plans=s.plans.filter(p=>p.id!==+id);result=null}
      else{
        if(!body.name.trim())fail('Nombre vacío');
        if(body.dish_ids.some(id=>requireItem(s.dishes,id).archived))fail("No se pueden añadir platos archivados a un plan");
        allocate(s,body.dish_ids,body.kind,monday(today()));
        if(method==='PUT')requireItem(s.plans,id);
        result={...body,id:method==='PUT'?+id:nextId(s.plans),name:body.name.trim()};
        s.plans=s.plans.filter(p=>p.id!==result.id);s.plans.push(result);
      }
    }else if(resource==='menu'){
      if(method==='GET')return s.menu.filter(i=>i.date>=url.searchParams.get('from')&&i.date<=url.searchParams.get('to'));
      if(id==='swap'){
        const a=body.source,b=body.target,find=c=>cellIds(s,c.date,c.slot);
        const x=find(a),y=find(b);setCell(s,a.date,a.slot,y);setCell(s,b.date,b.slot,x);
        result={ok:true};
      }else if(parts[3]==='dish'&&method==='POST'){
        const ids=body.dish_ids||[];
        if(ids.length>1)fail('Selecciona hasta dos platos distintos');
        validateAssignment(s,id,action,ids);
        result=saveDish(s,body.dish);
        setCell(s,id,action,[...ids,result.id]);
      }else{
        const ids=body.dish_ids??(body.dish_id==null?[]:[body.dish_id]);
        validateAssignment(s,id,action,ids);
        setCell(s,id,action,ids);
        result={ok:true};
      }
    }else fail('Operación no disponible en la demo');
    save(s);return copy(result);
  };
  window.resetMealioDemo=()=>{if(confirm('¿Restablecer todos los datos de demostración?')){localStorage.removeItem(KEY);location.href='/'}};
})();
