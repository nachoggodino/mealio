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
  theme:window.mealioTheme.preference,
  setTheme(mode){window.mealioTheme.set(mode);this.theme=window.mealioTheme.preference},
  today:new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),
  anchor:dateKey(new Date()), page:'calendar',view:'week', slots:['lunch','dinner'], dishes:[],plans:[],menu:[], search:'',
  moving:false,selected:null,gesture:null,ignoreClickUntil:0,wheelLatched:false,wheelDelta:0,wheelReset:0,pickerSearch:'',pickerFilters:[],editingArchivedCount:0,error:'',message:'',dialogError:'',loadVersion:0,
  cell:{date:dateKey(new Date()),slot:'lunch',dish_ids:[]},pickerDouble:false,creatingForCell:false,dishForm:{ingredients:[],kind:'meal',category:null,rules:{weekdays:[],weekend:false,first_days:null}},planForm:{dish_ids:[],kind:'week'},
  applying:null,applyStart:'',applyMode:'fill',preview:null,
  async init(){this.route();const viewport=window.visualViewport;const update=()=>this.syncPickerViewport();viewport?.addEventListener('resize',update);viewport?.addEventListener('scroll',update);window.addEventListener('resize',update);window.addEventListener('popstate',()=>{this.route();this.loadMenu()});await this.run(async()=>{await this.refreshCatalog();await this.loadMenu()})},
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
  swipeStart(e){if(e.pointerType==='mouse'||!e.isPrimary){this.gesture=null;return}this.gesture={id:e.pointerId,x:e.clientX,y:e.clientY}},
  swipeEnd(e){const g=this.gesture;this.gesture=null;if(!g||g.id!==e.pointerId)return;const x=e.clientX-g.x,y=e.clientY-g.y;if(Math.abs(x)<60||Math.abs(x)<Math.abs(y)*1.5)return;this.ignoreClickUntil=performance.now()+450;this.shift(x<0?1:-1)},
  wheelNavigate(e){if(Math.abs(e.deltaX)<=Math.abs(e.deltaY)||!e.deltaX)return;const now=performance.now();if(now-this.wheelReset>220){this.wheelDelta=0;this.wheelLatched=false}this.wheelReset=now;if(this.wheelLatched)return;this.wheelDelta+=e.deltaX*(e.deltaMode===1?16:e.deltaMode===2?window.innerWidth:1);if(Math.abs(this.wheelDelta)>=60){const direction=Math.sign(this.wheelDelta);this.wheelDelta=0;this.wheelLatched=true;this.shift(direction)}},
  shift(n){this.go(this.view,addDays(this.anchor,n*(this.view==='day'?1:this.view==='week'?7:21)))},
  get start(){return this.view==='day'?this.anchor:monday(this.anchor)},
  get end(){return addDays(this.start,this.view==='day'?0:this.view==='week'?6:20)},
  get weeks(){const count=this.view==='triweek'?3:1;return Array.from({length:count},(_,w)=>Array.from({length:this.view==='day'?1:7},(_,d)=>addDays(this.start,w*7+d)))},
  get rangeLabel(){const a=dateObj(this.start),b=dateObj(this.end);const month=s=>this.format(s,{month:'short'}).replace('.','');if(this.start===this.end)return a.getDate()+' '+month(this.start)+' '+a.getFullYear();if(a.getFullYear()!==b.getFullYear())return a.getDate()+' '+month(this.start)+' '+a.getFullYear()+' – '+b.getDate()+' '+month(this.end)+' '+b.getFullYear();return a.getDate()+(a.getMonth()===b.getMonth()?'':' '+month(this.start))+' – '+b.getDate()+' '+month(this.end)+' '+b.getFullYear()},
  weekLabel(week){return this.format(week[0],{day:'numeric',month:'short'}).replace('.','')+' – '+this.format(week[6],{day:'numeric',month:'short'}).replace('.','')},
  categories:[{id:'meat',label:'Carne',tone:'tone-rose'},{id:'fish',label:'Pescado',tone:'tone-sea'},{id:'chicken',label:'Pollo',tone:'tone-chicken'},{id:'pasta',label:'Pasta',tone:'tone-grain'},{id:'vegetarian',label:'Vegetariano',tone:'tone-leaf'}],
  categoryLabel(id){return this.categories.find(c=>c.id===id)?.label||''},
  categoryTone(id){return this.categories.find(c=>c.id===id)?.tone||'tone-neutral'},
  dishTone(d){if(!d)return 'tone-empty';return d.kind==='event'?'tone-event':this.categoryTone(d.category)},
  
  format(s,opts){return validDate(s)?dateObj(s).toLocaleDateString('es-ES',opts):''},
  isoWeek(s){return iso(s).slice(-2)},
  slotLabel(s){return {lunch:'Comida',dinner:'Cena',any:'Ambas'}[s]||''},
  async loadMenu(){const version=++this.loadVersion;const rows=await api('/menu?from='+this.start+'&to='+this.end);if(version===this.loadVersion)this.menu=rows},
  dishesAt(day,slot){return this.menu.filter(i=>i.date===day&&i.slot===slot).map(i=>this.dishes.find(d=>d.id===i.dish_id)).filter(Boolean)},
  cellName(day,slot){return this.dishesAt(day,slot).map(d=>d.name).join(' + ')},
  ingredientsAt(day,slot){return this.dishesAt(day,slot).flatMap(d=>d.ingredients)},
  cellClass(day,slot){const ds=this.dishesAt(day,slot);return {[ds.length>1?'tone-neutral':this.dishTone(ds[0])]:true,[slot]:true,empty:!ds.length,multiple:ds.length>1,event:ds.length===1&&ds[0].kind==='event',selected:this.selected?.date===day&&this.selected?.slot===slot,moving:this.moving}},
  cellClick(day,slot){if(performance.now()<this.ignoreClickUntil)return;if(this.moving){if(this.selected){const source=this.selected;this.selected=null;if(source.date!==day||source.slot!==slot)this.swap(source,{date:day,slot})}else this.selected={date:day,slot};return}
    this.pickerSearch='';this.pickerFilters=[];this.cell={date:day,slot,dish_ids:this.dishesAt(day,slot).map(d=>d.id)};this.pickerDouble=this.cell.dish_ids.length===2;const open=()=>{this.syncPickerViewport();this.$refs.cellDialog.showModal()};
    if(document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches)document.startViewTransition(open);else open()},
  toggleDouble(){this.pickerDouble=!this.pickerDouble;if(!this.pickerDouble)this.cell.dish_ids=this.cell.dish_ids.slice(0,1)},
  selectDish(id){if(!this.pickerDouble){this.cell.dish_ids=[id];return}if(this.cell.dish_ids.includes(id)){this.cell.dish_ids=this.cell.dish_ids.filter(x=>x!==id)}else if(this.cell.dish_ids.length<2)this.cell.dish_ids.push(id)},
  get pickerIngredients(){return this.cell.dish_ids.flatMap(id=>this.dishes.find(d=>d.id===id)?.ingredients||[])},
  createForCell(){this.editDish();this.creatingForCell=true;this.dishForm.default_slot=this.cell.slot},
  async swap(source,target){await this.run(async()=>{await api('/menu/swap','POST',{source,target});await this.loadMenu()})},
  syncPickerViewport(){const dialog=this.$refs.cellDialog;if(!dialog)return;const v=window.visualViewport;dialog.style.setProperty('--picker-vh',(v?.height??window.innerHeight)+'px');dialog.style.setProperty('--picker-offset',(v?.offsetTop??0)+'px')},
  async saveCell(){await this.run(async()=>{await api('/menu/'+this.cell.date+'/'+this.cell.slot,'PUT',{dish_ids:this.cell.dish_ids});this.$refs.cellDialog.close();await this.loadMenu()},true)},
  normalizeSearch(text){return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'')},
  matchesDish(d,q){return this.normalizeSearch(d.name+' '+this.categoryLabel(d.category)).includes(this.normalizeSearch(q.trim()))},
  get activeDishes(){return this.dishes.filter(d=>!d.archived).sort((a,b)=>b.id-a.id)},
  get filteredDishes(){return this.dishes.filter(d=>this.matchesDish(d,this.search)).sort((a,b)=>Number(!!a.archived)-Number(!!b.archived)||b.id-a.id)},
  get activeCatalog(){return this.filteredDishes.filter(d=>!d.archived)},
  get archivedCatalog(){return this.filteredDishes.filter(d=>d.archived)},
  get pickerDishes(){return this.dishes.filter(d=>!d.archived||this.cell.dish_ids.includes(d.id)).filter(d=>this.matchesDish(d,this.pickerSearch)&&(!this.pickerFilters.length||d.default_slot==='any'||this.pickerFilters.includes(d.default_slot)))},
  get currentArchived(){return this.dishes.some(d=>this.cell.dish_ids.includes(d.id)&&d.archived)},
  togglePickerFilter(id){this.pickerFilters=this.pickerFilters.includes(id)?this.pickerFilters.filter(s=>s!==id):[...this.pickerFilters,id]},
  archivedPlanCount(p){return (p?.dish_ids||[]).filter(id=>this.dishes.some(d=>d.id===id&&d.archived)).length},
  async archiveDish(d,archived){await this.run(async()=>{await api('/dishes/'+d.id+'/archive','PATCH',{archived});await this.refreshCatalog();this.message=archived?'Plato archivado':'Plato recuperado'})},
  editDish(d){this.creatingForCell=false;this.dishForm=d?{...clone(d),category:d.category??null,rules:{weekdays:[],weekend:false,first_days:null,...clone(d.rules||{})}}:{name:'',kind:'meal',default_slot:'any',category:null,ingredients:[],rules:{weekdays:[],weekend:false,first_days:null}};this.$refs.dishDialog.showModal()},
  toggleWeekday(index){const a=this.dishForm.rules.weekdays;const i=a.indexOf(index);if(i<0)a.push(index);else a.splice(i,1)},
  async saveDish(){await this.run(async()=>{const f=this.dishForm;const dish={name:f.name,kind:f.kind,default_slot:f.default_slot,category:f.kind==='meal'?f.category:null,rules:{...f.rules,first_days:f.rules.first_days?Number(f.rules.first_days):null},ingredients:f.kind==='meal'?f.ingredients:[]};
    if(this.creatingForCell){await api('/menu/'+this.cell.date+'/'+this.cell.slot+'/dish','POST',{dish,dish_ids:this.pickerDouble?this.cell.dish_ids:[]});this.$refs.cellDialog.close();await this.loadMenu()}
    else await api('/dishes'+(f.id?'/'+f.id:''),f.id?'PUT':'POST',dish);
    await this.refreshCatalog();this.$refs.dishDialog.close();this.message='Plato guardado'},true)},
  async deleteDish(){if(!confirm('¿Eliminar este plato?'))return;await this.run(async()=>{await api('/dishes/'+this.dishForm.id,'DELETE');await this.refreshCatalog();this.$refs.dishDialog.close()},true)},
  editPlan(p){this.editingArchivedCount=p?this.archivedPlanCount(p):0;this.planForm=p?{...clone(p),dish_ids:p.dish_ids.filter(id=>this.activeDishes.some(d=>d.id===id))}:{name:'',kind:'week',dish_ids:[]};this.$refs.planDialog.showModal()},
  get capacity(){return this.planForm.kind==='week'?14:42},
  get counts(){const c={lunch:0,dinner:0,any:0};for(const id of this.planForm.dish_ids){const d=this.dishes.find(d=>d.id===id);if(d)c[d.default_slot]++}return c},
  get planValid(){return this.planForm.dish_ids.length<=this.capacity&&this.counts.lunch<=this.capacity/2&&this.counts.dinner<=this.capacity/2},
  count(id){return this.planForm.dish_ids.filter(i=>i===id).length},
  removeOne(id){const i=this.planForm.dish_ids.indexOf(id);if(i>=0)this.planForm.dish_ids.splice(i,1)},
  async savePlan(){await this.run(async()=>{const f=this.planForm;await api('/plans'+(f.id?'/'+f.id:''),f.id?'PUT':'POST',f);await this.refreshCatalog();this.$refs.planDialog.close();this.message='Plan guardado'},true)},
  async deletePlan(){if(!confirm('¿Eliminar este plan?'))return;await this.run(async()=>{await api('/plans/'+this.planForm.id,'DELETE');await this.refreshCatalog();this.$refs.planDialog.close()},true)},
  openApply(p){this.applying=p;this.applyStart=this.anchor;this.applyMode='fill';this.preview=null;this.$refs.applyDialog.showModal()},
  async generate(){await this.run(async()=>{this.preview=null;this.preview=await api('/plans/generate','POST',{start:this.applyStart,kind:this.applying.kind,dish_ids:this.applying.dish_ids})},true)},
  async applyPlan(){await this.run(async()=>{if(this.applyMode==='overwrite'&&!confirm('¿Sobrescribir todo el intervalo?'))return;await api('/plans/'+this.applying.id+'/apply','POST',{start:this.applyStart,mode:this.applyMode,items:this.preview.items});this.$refs.applyDialog.close();this.go(this.applyStart===monday(this.applyStart)?(this.applying.kind==='week'?'week':'triweek'):'day',this.applyStart);this.message='Plan aplicado'},true)}
})));
