const dateKey = d => [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
const dateObj = s => new Date(s+'T12:00:00');
const addDays = (s,n) => {const d=dateObj(s); d.setDate(d.getDate()+n); return dateKey(d)};
const monday = s => addDays(s,-((dateObj(s).getDay()+6)%7));
const iso = s => {
  const d=dateObj(s); d.setDate(d.getDate()+4-(d.getDay()||7));
  const year=d.getFullYear(), first=monday(year+'-01-04');
  const weeks=Math.round((Date.UTC(d.getFullYear(),d.getMonth(),d.getDate())-Date.UTC(...first.split('-').map((x,i)=>Number(x)-(i===1?1:0))))/604800000);
  return year+'-W'+String(weeks+1).padStart(2,'0');
};
const weekDate = s => {const m=/^(\d{4})-W(\d{2})$/.exec(s); if(!m||+m[2]<1||+m[2]>53)return null;const day=addDays(monday(m[1]+'-01-04'),(+m[2]-1)*7);return iso(day)===s?day:null};
const validDate = s => /^\d{4}-\d{2}-\d{2}$/.test(s) && dateKey(dateObj(s))===s;
const clone = o => JSON.parse(JSON.stringify(o));
async function api(path, method='GET', body) {
  if (window.mealioDemo) return window.mealioDemo(path, method, body);
  const response=await fetch('/api'+path,{method,headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  if(!response.ok){const e=await response.json().catch(()=>({})); throw Error(typeof e.detail==='string'?e.detail:(e.detail?.map(x=>x.msg).join(', ') || 'Error '+response.status))}
  return response.status===204?null:response.json();
}
document.addEventListener('alpine:init',()=>Alpine.data('mealio',()=>({
  today:new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),
  anchor:dateKey(new Date()), page:'calendar',view:'week', slots:['lunch','dinner'], dishes:[],plans:[],menu:[], search:'',
  moving:false,selected:null,drag:null,suppressClick:false,error:'',message:'',dialogError:'',loadVersion:0,
  cell:{date:dateKey(new Date()),slot:'lunch',dish_id:''},dishForm:{ingredients:[],kind:'meal'},planForm:{dish_ids:[],kind:'week'},
  applying:null,applyStart:'',applyMode:'fill',preview:null,
  async init(){this.route();window.addEventListener('popstate',()=>{this.route();this.loadMenu()});await this.run(async()=>{await this.refreshCatalog();await this.loadMenu()})},
  async run(fn, dialog=false){this.error='';this.dialogError='';this.message='';try{await fn()}catch(e){if(dialog)this.dialogError=e.message;else this.error=e.message}},
  async refreshCatalog(){[this.dishes,this.plans]=await Promise.all([api('/dishes'),api('/plans')])},
  route(){
    const path=location.pathname, value=path.split('/')[2], query=new URLSearchParams(location.search).get('desde');
    this.page='calendar';this.moving=false;this.selected=null;
    if(path.startsWith('/dia/')&&validDate(value)){this.view='day';this.anchor=value}
    else if(path.startsWith('/semana/')&&weekDate(value)){this.view='week';this.anchor=weekDate(value)}
    else if(path==='/3semanas'){this.view='triweek';this.anchor=monday(validDate(query||'')?query:this.today)}
    else {this.view=matchMedia('(min-width: 760px) and (min-height: 500px) and (orientation: landscape)').matches?'triweek':'week';this.anchor=monday(this.today)}
  },
  go(view,day=this.today){
    if(view==='default'){view=matchMedia('(min-width: 760px) and (min-height: 500px) and (orientation: landscape)').matches?'triweek':'week';day=this.today}
    const path=view==='day'?'/dia/'+day:view==='week'?'/semana/'+iso(day):'/3semanas?desde='+monday(day);
    const change=()=>{history.pushState({},'',path);this.route();this.run(()=>this.loadMenu());return this.$nextTick()};
    if(document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches)document.startViewTransition(change);else change();
  },
  shift(n){this.go(this.view,addDays(this.anchor,n*(this.view==='day'?1:this.view==='week'?7:21)))},
  get start(){return this.view==='day'?this.anchor:monday(this.anchor)},
  get end(){return addDays(this.start,this.view==='day'?0:this.view==='week'?6:20)},
  get weeks(){const count=this.view==='triweek'?3:1;return Array.from({length:count},(_,w)=>Array.from({length:this.view==='day'?1:7},(_,d)=>addDays(this.start,w*7+d)))},
  get rangeLabel(){const a=dateObj(this.start),b=dateObj(this.end);const month=s=>this.format(s,{month:'short'}).replace('.','');if(this.start===this.end)return a.getDate()+' '+month(this.start)+' '+a.getFullYear();if(a.getFullYear()!==b.getFullYear())return a.getDate()+' '+month(this.start)+' '+a.getFullYear()+' – '+b.getDate()+' '+month(this.end)+' '+b.getFullYear();return a.getDate()+(a.getMonth()===b.getMonth()?'':' '+month(this.start))+' – '+b.getDate()+' '+month(this.end)+' '+b.getFullYear()},
  weekLabel(week){return this.format(week[0],{day:'numeric',month:'short'}).replace('.','')+' – '+this.format(week[6],{day:'numeric',month:'short'}).replace('.','')},
  dishTone(d){if(!d)return 'tone-empty';if(d.kind==='event')return 'tone-event';const text=(d.tags.join(' ')+' '+d.name).toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'');if(/pescado|salmon|merluza|atun|bacalao|marisco/.test(text))return 'tone-sea';if(/vegetariano|verdura|ensalada|calabaza|aguacate|legumbre|lenteja/.test(text))return 'tone-leaf';if(/pollo|carne|ternera|cerdo|albondiga/.test(text))return 'tone-rose';if(/pasta|pizza|arroz|paella|pan|sandwich/.test(text))return 'tone-grain';if(/huevo|tortilla/.test(text))return 'tone-egg';return ['tone-grain','tone-leaf','tone-sea','tone-rose','tone-egg','tone-plum'][Math.abs(d.id)%6]},
  
  format(s,opts){return validDate(s)?dateObj(s).toLocaleDateString('es-ES',opts):''},
  isoWeek(s){return iso(s).slice(-2)},
  slotLabel(s){return {lunch:'Comida',dinner:'Cena',any:'Cualquiera'}[s]||''},
  async loadMenu(){const version=++this.loadVersion;const rows=await api('/menu?from='+this.start+'&to='+this.end);if(version===this.loadVersion)this.menu=rows},
  dishAt(day,slot){return this.dishes.find(d=>d.id===this.menu.find(i=>i.date===day&&i.slot===slot)?.dish_id)},
  cellClass(day,slot){const d=this.dishAt(day,slot);return {[this.dishTone(d)]:true,[slot]:true,empty:!d,event:d?.kind==='event',selected:this.selected?.date===day&&this.selected?.slot===slot,moving:this.moving}},
  cellClick(day,slot){if(this.suppressClick){this.suppressClick=false;return}if(this.moving){if(this.selected){const source=this.selected;this.selected=null;this.swap(source,{date:day,slot})}else if(this.dishAt(day,slot))this.selected={date:day,slot};return}
    this.cell={date:day,slot,dish_id:String(this.dishAt(day,slot)?.id||'')};const open=()=>{this.$refs.cellDialog.showModal()};
    if(document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches)document.startViewTransition(open);else open()},
  pointerStart(e,day,slot){if(!this.moving||!this.dishAt(day,slot)||e.button!==0)return;this.drag={date:day,slot,x:e.clientX,y:e.clientY};e.currentTarget.setPointerCapture(e.pointerId)},
  pointerEnd(e){if(!this.drag)return;const from=this.drag;this.drag=null;if(Math.hypot(e.clientX-from.x,e.clientY-from.y)<12)return;this.suppressClick=true;setTimeout(()=>this.suppressClick=false,350);const dest=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-day][data-slot]');if(dest){this.selected=null;this.swap({date:from.date,slot:from.slot},{date:dest.dataset.day,slot:dest.dataset.slot})}},
  async swap(source,target){await this.run(async()=>{await api('/menu/swap','POST',{source,target});await this.loadMenu()})},
  async saveCell(){await this.run(async()=>{await api('/menu/'+this.cell.date+'/'+this.cell.slot,'PUT',{dish_id:this.cell.dish_id?Number(this.cell.dish_id):null});this.$refs.cellDialog.close();await this.loadMenu()},true)},
  get filteredDishes(){const q=this.search.toLowerCase();return this.dishes.filter(d=>(d.name+' '+d.tags.join(' ')).toLowerCase().includes(q))},
  editDish(d){this.dishForm=d?{...clone(d),tagText:d.tags.join(', ')}:{name:'',kind:'meal',default_slot:'any',tagText:'',ingredients:[]};this.$refs.dishDialog.showModal()},
  async saveDish(){await this.run(async()=>{const f=this.dishForm;await api('/dishes'+(f.id?'/'+f.id:''),f.id?'PUT':'POST',{name:f.name,kind:f.kind,default_slot:f.default_slot,tags:f.tagText.split(',').map(t=>t.trim()).filter(Boolean),ingredients:f.kind==='meal'?f.ingredients:[]});await this.refreshCatalog();this.$refs.dishDialog.close();this.message='Plato guardado'},true)},
  async deleteDish(){if(!confirm('¿Eliminar este plato?'))return;await this.run(async()=>{await api('/dishes/'+this.dishForm.id,'DELETE');await this.refreshCatalog();this.$refs.dishDialog.close()},true)},
  editPlan(p){this.planForm=p?clone(p):{name:'',kind:'week',dish_ids:[]};this.$refs.planDialog.showModal()},
  get capacity(){return this.planForm.kind==='week'?14:42},
  get counts(){const c={lunch:0,dinner:0,any:0};for(const id of this.planForm.dish_ids){const d=this.dishes.find(d=>d.id===id);if(d)c[d.default_slot]++}return c},
  get planValid(){return this.planForm.dish_ids.length===this.capacity&&this.counts.lunch<=this.capacity/2&&this.counts.dinner<=this.capacity/2},
  count(id){return this.planForm.dish_ids.filter(i=>i===id).length},
  removeOne(id){const i=this.planForm.dish_ids.indexOf(id);if(i>=0)this.planForm.dish_ids.splice(i,1)},
  async savePlan(){await this.run(async()=>{const f=this.planForm;await api('/plans'+(f.id?'/'+f.id:''),f.id?'PUT':'POST',f);await this.refreshCatalog();this.$refs.planDialog.close();this.message='Plan guardado'},true)},
  async deletePlan(){if(!confirm('¿Eliminar este plan?'))return;await this.run(async()=>{await api('/plans/'+this.planForm.id,'DELETE');await this.refreshCatalog();this.$refs.planDialog.close()},true)},
  openApply(p){this.applying=p;this.applyStart=monday(this.anchor);this.applyMode='fill';this.preview=null;this.$refs.applyDialog.showModal()},
  async generate(){await this.run(async()=>{this.preview=null;this.preview=await api('/plans/generate','POST',{start:this.applyStart,kind:this.applying.kind,dish_ids:this.applying.dish_ids})},true)},
  async applyPlan(){await this.run(async()=>{if(this.applyMode==='overwrite'&&!confirm('¿Sobrescribir todo el intervalo?'))return;await api('/plans/'+this.applying.id+'/apply','POST',{start:this.applyStart,mode:this.applyMode,items:this.preview.items});this.$refs.applyDialog.close();this.go(this.applying.kind==='week'?'week':'triweek',this.applyStart);this.message='Plan aplicado'},true)}
})));
