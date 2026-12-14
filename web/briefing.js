'use strict';
// Source text is rendered only as text nodes.
const $=id=>document.getElementById(id);
function el(tag,cls,...parts){
    const n=document.createElement(tag);
    if(cls)n.className=cls;
    for(const x of parts.flat(Infinity))if(x!==null && x!==false && x!==undefined)n.append(x);
    return n;
}
const p=(t,c)=>el('p',c,t), small=t=>el('small','',t), title=t=>el('h2','',t);
const fold=(t,...items)=>el('details','',el('summary','',t),items);
function btn(t,f,c='quiet'){
    const b=el('button',c,t);
    b.type='button';
    b.onclick=async()=>{b.disabled=true;try{await f()}catch(e){say(e.message)}finally{b.disabled=false}};
    return b;
}
function link(url,t){
    try{
        const u=new URL(url);
        if(u.protocol!=='https:'||u.username||u.password)throw Error();
        const a=el('a','',t+' ↗');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';return a;
    }catch{return small('Source unavailable')}
}
const day=v=>v?.length>=10?new Date(v.slice(0,10)+'T12:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}):v||'';
const uniq=a=>[...new Set(a.filter(Boolean))];
const norm=v=>String(v).normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
const markets={AE:'UAE',SA:'Saudi Arabia',QA:'Qatar',OM:'Oman',KW:'Kuwait',BH:'Bahrain',GCC:'Gulf'};
const overlay=$('detail'), screenNode=$('screen');
let data, sources, entries, selected='Briefing', storage=true;
let companion=null;
const state={saved:[]};
const storeKey='GII-public-bookmarks-1';
function localBookmarks(){
try{
    const read=JSON.parse(localStorage.getItem(storeKey));
    if(Array.isArray(read?.saved))state.saved=read.saved.filter(k=>typeof k==='string');
    localStorage.setItem(storeKey,JSON.stringify(state));
}catch{storage=false}
}
function persist(){try{localStorage.setItem(storeKey,JSON.stringify(state))}catch{storage=false}}
function say(text){$('message').textContent=text}
function close(){overlay.close();$('inside').replaceChildren()}
$('back').onclick=close;
overlay.addEventListener('cancel',close);
function show(...items){
    $('inside').replaceChildren(...items.flat().filter(Boolean));
    if(!overlay.open)overlay.showModal();
    overlay.scrollTop=0;
}
function evidence(r){
    if(!r)return small('The cited version is unavailable.');
    return el('article','evidence',el('b','',r.title),p(r.fact),
        small([markets[r.country],r.event_date&&'Event '+r.event_date,r.published&&'Published '+r.published,'Checked '+day(r.retrieved)].filter(Boolean).join(' · ')),
        r.conflict&&p(r.conflict,'warn'),p(r.limits,'muted'),link(r.url,r.publisher),r.credit&&small(r.credit));
}
function bookmarks(x){
    const b=btn('',async()=>{
        if(companion)await companion.toggle(x,!state.saved.includes(x.key));
        if(state.saved.includes(x.key))state.saved=state.saved.filter(k=>k!==x.key);
        else state.saved.push(x.key);
        if(!companion)persist();
        update();
        if(selected==='Saved')saved();
    },'quiet save');
    function update(){
        const on=state.saved.includes(x.key);
        b.textContent=on?'★ Saved':'☆ Save';b.setAttribute('aria-pressed',on);
    }
    update();return b;
}
function tools(x){
    return el('div','actions',bookmarks(x),companion?.note(x));
}
function node(x){
    const rows=x.rows;
    if(x.type==='Opportunities'){
        const b=x.body;
        return el('article','card',el('div','kicker',x.region.map(c=>markets[c]).join(' · ')+(b.project?' · Inventory':' · For review')+' · '+day(b.issued)),
            el('h3','',x.name),
            p(b.finding),b.check&&el('div','next',el('b','','Next check'),b.check),
            p(b.stop||b.limits,'muted'),fold('Evidence ('+rows.length+')',rows.map(evidence)),tools(x));
    }
    if(x.type==='Deadlines'){
        const n=x.body;
        const dateRows=Object.entries(n.dates).map(([kind,t])=>{
            const timed=t.includes('T');
            const passed=timed?Date.now()>=Date.parse(t):new Date(Date.now()+4*3600000).toISOString().slice(0,10)>t;
            return el('div','pair',kind,el('strong','',day(t)+(timed?' · '+t.slice(11,16):'')+(passed?' · passed':'')));
        });
        return el('article','card',el('div','kicker',markets[n.country]+' · '+n.ref),el('h3','',n.title),p(n.buyer,'muted'),
            n.stale||n.caution||Date.now()-Date.parse(n.checked)>9*3600000?p('Listing needs a fresh check. These are the last dates seen.','warn'):null,
            n.changed?p('Calendar changed on '+day(n.changed)+'. Recheck amendments.','warn'):null,
            dateRows,el('div','next',small('Oman dates · Confirm the exact time and eligibility.')),
            link(n.url,'Buyer calendar'),small('Last seen '+day(n.checked)),tools(x));
    }
    const items=[title(x.name),p(x.desc,'muted'),tools(x)];
    if(x.type==='Companies'){
        const assets=uniq(rows.map(r=>r.project));
        if(assets.length)items.push(fold('Projects and assets ('+assets.length+')',assets.map(n=>btn(n,()=>{close();navigate('Explore',n,'Projects')},'result'))));
    }
    if(x.type==='Companies'||x.type==='Projects'){
        const rels=rows.filter(r=>r.relationship?.length && (x.type!=='Companies'||[r.relationship[0],r.relationship[2]].includes(x.name)));
        if(rels.length)items.push(el('h3','','Relationships'),rels.map(r=>fold(r.relationship.join(' '),evidence(r))));
    }
    if(x.type==='Projects'){
        const steps=[];
        for(const r of rows){
            if(r.conflict){items.push(p(r.conflict,'warn'));continue}
            if(r.milestones?.length)for(const [when,what] of r.milestones)steps.push([when,what,r]);
            else if(r.event_date)steps.push([r.event_date,r.fact,r]);
            else if(r.published&&!['GEM','WRI'].includes(r.source_group))steps.push([r.published,'Published · '+r.fact,r]);
        }
        if(steps.length)items.push(el('h3','','Timeline'),steps.sort((a,b)=>a[0].localeCompare(b[0])).map(([d,t,r])=>
            el('div','line',el('strong','',d),p(t),fold('Source',evidence(r)))));
        else items.push(small('No dated milestone in this edition.'));
    }
    if(rows.length)items.push(el('h3','','Evidence'),rows.map(evidence));
    return el('div','',items);
}
function indexCards(d){
    const map=new Map(),companies=new Map(),projects=new Map();
    const group=(m,k,r)=>{if(k)m.set(k,[...(m.get(k)||[]),r])};
    const text=new Map(d.cards.map(r=>[r.id,norm([r.title,r.project,r.entities,r.aliases,r.product,r.sector,r.fact,r.publisher,r.relationship,r.id,markets[r.country]].join(' '))]));
    function add(type,id,name,rows,desc,body){
        const key=type+'/'+id;
        const region=uniq([body?.country,...rows.map(x=>x.country)]);
        map.set(key,{key,type,name,desc,region,rows,body,search:norm([name,desc,body?.finding,body?.ref].join(' '))+' '+rows.map(r=>text.get(r.id)).join(' ')});
    }
    for(const n of d.notices)add('Deadlines',n.id,n.title,[],[n.ref,'Documents by '+day(n.dates.Documents),n.buyer].join(' · '),n);
    for(const b of [...d.brief,...d.events]){
        const rows=b.ids.map(i=>sources.get(i)).filter(Boolean);
        add('Opportunities',b.id,b.title||b.project,rows,b.check||b.limits,b);
    }
    for(const r of d.cards){
        for(const name of uniq(r.entities))group(companies,name,r);
        if(r.project)group(projects,r.country+' '+r.project,r);
        if(r.relationship?.length)add('Relationships',r.id,r.relationship.join(' '),[r],[r.project,markets[r.country],r.event_date||r.published].filter(Boolean).join(' · '));
        add('Sources',r.id,r.title,[r],[markets[r.country],r.publisher,r.published].filter(Boolean).join(' · '));
    }
    for(const [name,rows] of companies){
        const sorted=rows.sort((a,b)=>(b.event_date||b.published||'').localeCompare(a.event_date||a.published||''));
        const role=sorted.find(r=>r.relationship?.length&&[r.relationship[0],r.relationship[2]].includes(name));
        add('Companies',name,name,rows,uniq(rows.map(r=>markets[r.country])).join(', ')+' · '+(role?role.relationship.join(' '):uniq(rows.map(r=>r.sector)).slice(0,3).join(', ')));
    }
    for(const [key,rows] of projects)add('Projects',key,rows[0].project,rows,markets[rows[0].country]+' · '+uniq(rows.map(r=>r.sector)).join(', '));
    return map;
}
function result(x){
    return btn([el('b','',x.name),small(x.type+' · '+x.desc)],()=>show(node(x)),'result');
}
function explore(q='',kind='All'){
    const query=el('input');query.type='search';query.placeholder='Company, asset, product or tender';query.value=q;query.setAttribute('aria-label','Search');
    const category=el('select'),country=el('select');
    category.setAttribute('aria-label','Type');country.setAttribute('aria-label','Market');
    for(const t of ['All','Companies','Projects','Relationships','Sources','Opportunities','Deadlines'])category.add(new Option(t,t));
    category.value=kind;
    country.add(new Option('All markets',''));
    for(const [k,v] of Object.entries(markets))country.add(new Option(v,k));
    const list=el('div'),count=small('');count.setAttribute('role','status');
    let limit=20;
    function display(){
        const s=norm(query.value),terms=s.split(' '),cat=category.value;
        const hits=[...entries.values()].filter(x=>(cat==='All'||x.type===cat)&&(!country.value||x.region.includes(country.value))&&terms.every(t=>x.search.includes(t)));
        const rank=x=>(s&&norm(x.name)===s?100:s&&norm(x.name).includes(s)?50:0)+({Opportunities:13,Deadlines:12,Companies:10,Projects:8,Relationships:6,Sources:1}[x.type]);
        hits.sort((a,b)=>rank(b)-rank(a)||a.name.localeCompare(b.name));
        count.textContent=hits.length?hits.length+' results':'No matches. Try a shorter name or another market.';
        list.replaceChildren(...hits.slice(0,limit).map(result));
        if(hits.length>limit)list.append(btn('Show more',()=>{limit+=20;display()},'more wide'));
    }
    for(const n of [query,category,country])n.oninput=()=>{limit=20;display()};
    screenNode.append(el('div','tools',query,category,country),el('div','rowhead',count,btn('Clear',()=>navigate('Explore'))),list);display();
}
// Keep questions on the device. Retrieve evidence without inferring buyer intent.
const skip=new Set(('a an the of and or this with from is it in on for to at have has had as by when who how '+
    'any there was are what do does can would could should be me about tell find show did why will i our we '+
    'new current today latest now where which any need needs evidence market opportunity opportunities '+
    'projects project confirmed confirm status won awarded award contract contracts qualification bidder').split(' '));
function words(s){
    return norm(s).replace(/united arab emirates/g,'uae').replace(/saudi arabia|ksa/g,'saudi')
        .replace(/liquefied natural gas/g,'lng').replace(/photovoltaic/g,'solar')
        .replace(/\b(bids?|tenders?|notices?)\b/g,'tender').split(' ')
        .filter(t=>t.length>1&&!skip.has(t)).map(t=>t.replace(/^(.{4,})s$/,'$1'));
}
function investigate(question){
    const terms=uniq(words(question)), scope=Object.keys(markets).filter(c=>terms.includes(words(markets[c])[0]));
    const keys=terms.filter(t=>!scope.some(c=>words(markets[c])[0]===t));
    if(!keys.length)return [];
    const ref=question.match(/\b[\w]*\d[\w]*(?:[\/-][\w]+)+\b/i);
    const hits=[];
    for(const x of entries.values()){
        if(!['Sources','Deadlines'].includes(x.type)||scope.length&&!scope.some(c=>x.region.includes(c)))continue;
        const r=x.rows[0], n=x.body;
        const main=norm([x.name,n?.ref,n?.buyer,r?.project,r?.entities,r?.aliases].join(' '));
        const all=new Set(words([main,r?.sector,r?.product,r?.fact,r?.relationship,n?'tender':''].join(' ')));
        if(ref&&!(' '+main+' ').includes(' '+norm(ref[0])+' '))continue;
        const matched=keys.filter(t=>all.has(t));
        if(!matched.length||matched.length<Math.ceil(keys.length/2))continue;
        const titleTerms=new Set(words(main));
        const score=matched.reduce((total,t)=>total+(titleTerms.has(t)?3:1),0);
        hits.push({x,score,matched,when:r?.published||n?.checked||''});
    }
    return hits.sort((a,b)=>b.score-a.score||b.when.localeCompare(a.when)).slice(0,6);
}
function ask(q){
    const query=el('input'),list=el('section');
    query.type='search';query.maxLength=360;query.placeholder='Ask about a company, asset or tender';
    query.setAttribute('aria-label','Question');query.value=q;
    const run=()=>{
        const text=query.value.trim();
        if(!text){list.replaceChildren();return}
        const hits=investigate(text);
        list.replaceChildren(p(hits.length?
            'Related evidence only. Confirm any award, deadline or eligibility with the buyer.':
            'No specific evidence found. Try a company, product or tender number.','note'));
        if(companion)list.append(companion.watch(text,hits));
        for(const {x,matched} of hits){
            const r=x.rows[0];
            list.append(el('article','card',small('Matched · '+matched.join(', ')),result(x),
                r?[p(r.fact),small(r.limits),link(r.url,r.publisher)]:
                [p('Documents by '+day(x.body.dates.Documents)+' · Verify with the buyer.'),link(x.body.url,'Buyer calendar')]));
        }
    };
    query.onkeydown=e=>{if(e.key==='Enter')run()};
    screenNode.append(el('div','ask',query,btn('Check',run,'check')),list);
    if(q)run();else query.focus();
}
function saved(){
    if(companion){companion.saved();return}
    screenNode.replaceChildren(el('div','rowhead',title('Saved')),
        p(storage?'Stored in this browser.':'Temporary storage on this device.','muted'));
    if(!state.saved.length)screenNode.append(p('Save a finding or source to see it here.'));
    for(const k of state.saved){const x=entries.get(k);if(x)screenNode.append(result(x))}
}
function navigate(t,q='',kind){
    selected=t;say('');screenNode.replaceChildren();
    for(const b of $('tabs').children)b.setAttribute('aria-current',b.textContent===t?'page':'false');
    const all=[...entries.values()],ideas=all.filter(x=>x.type==='Opportunities'),dates=all.filter(x=>x.type==='Deadlines');
    if(t==='Ask')ask(q);
    if(t==='Explore')explore(q,kind);
    if(t==='Saved')saved();
    if(['Briefing','Opportunities'].includes(t)){
        const delayed=Date.now()-Date.parse(data.checked)>12*3600000;
        if(delayed)screenNode.append(p('Dated snapshot. Confirm deadlines with the buyer.','warn'));
        if(data.missing.length)screenNode.append(p('Unavailable at last check · '+data.missing.join(', '),'warn'));
    }
    if(t==='Briefing'){
        const active=dates.filter(x=>{
            const n=x.body,d=n.dates.Documents;
            return d.includes('T')?Date.parse(d)>Date.now():d>=new Date(Date.now()+14400000).toISOString().slice(0,10);
        });
        if(active.length){
            screenNode.append(title('Upcoming document deadlines'));
            for(const x of active.slice(0,3)){
                const n=x.body;
                screenNode.append(btn([small('Oman · Documents by '+day(n.dates.Documents)),
                    el('b','',n.title),small(n.buyer+' · Check eligibility')],()=>show(node(x)),'result'));
            }
        }
        if(data.brief.length)screenNode.append(title('Industry signals'));
        screenNode.append(...ideas.slice(0,data.brief.length).map(node));
        if(ideas.length>data.brief.length)screenNode.append(title('Project history'),...ideas.slice(data.brief.length).map(node));
    }
    if(t==='Opportunities'){
        screenNode.append(title('Tender calendar'),p('Check eligibility and amendments with the buyer before acting.','muted'));
        if(!dates.length)screenNode.append(p('No current dates in this edition.'));
        screenNode.append(...dates.map(node),title('Industry and asset context'),...ideas.map(result));
    }
    window.scrollTo(0,0);
}
function start(d,extra=null){
    companion=extra;
    if(!companion)localBookmarks();
    data=d;sources=new Map(d.cards.map(r=>[r.id,r]));entries=indexCards(d);
    $('date').textContent=day(d.date);
    $('reader').hidden=false;
    $('tabs').replaceChildren(...['Briefing','Opportunities','Ask','Explore','Saved'].map(t=>btn(t,()=>navigate(t),'')));
    $('mode').textContent='Public sources';
    $('date').textContent=day(d.date)+' · '+d.checked.slice(11,16)+' UTC';
    $('foot').replaceChildren(small('Checked every eight hours · Search and bookmarks stay in this browser.'),
        fold('Sources and credits',p(d.cards.length+' sources. Dates shown reflect each source’s coverage.'),
        link('https://etendering.tenderboard.gov.om/product/publicDash?CTRL_STRDIRECTION=LTR&viewFlag=NewTenders','Oman procurement dashboard · selected notices'),
        link('https://www.crossref.org/','Crossref · bibliographic metadata'),
        p('Filtered and adapted under CC BY 4.0'),
        link('https://www.wri.org/research/global-database-power-plants','Global Energy Observatory, Google, KTH, Enipedia and WRI · Global Power Plant Database v1.3.0'),
        link('https://lngatlas.org/data-sources/','Global Energy Monitor · Global Gas Infrastructure Tracker via LNG Atlas'),
        link('https://data.worldbank.org/indicator/NV.IND.MANF.KD','World Bank · World Development Indicators'),
        link('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')));
    navigate('Briefing');
}
start(JSON.parse($('edition-data').textContent));
