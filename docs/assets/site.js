// Compass and chart. Reads APP, which 03_website.py writes into index.html.
// Same data fields as before: APP.latest and APP.graph {red, black, teal, groups}.
const $=id=>document.getElementById(id);

// ---- Compass ----
const lim=[-15,-5,-1,1,5,15];
const label=['MUCH WEAKER','WEAKER','NEUTRAL','STRONGER','MUCH STRONGER'];
const verdict=['MUCH WEAKER','WEAKER','LITTLE CHANGED','STRONGER','MUCH STRONGER'];
const RED='#E5605F',GREY='#9AA5A2';
const zone=s=>s<-5?0:s<-1?1:s<=1?2:s<=5?3:4;
const angle=s=>{const v=Math.max(-14.5,Math.min(14.5,s)),i=zone(v);return -90+36*(i+(v-lim[i])/(lim[i+1]-lim[i]))};
const C=220,P=(a,l)=>{const t=a*Math.PI/180;return[C+l*Math.sin(t),C-l*Math.cos(t)]};
const arc=(r,a,b)=>`M${P(a,r)}A${r} ${r} 0 0 1 ${P(b,r)}`;
function drawCompass(s){
  const z=zone(s),a=angle(s);
  let h=`<defs><radialGradient id="disc"><stop offset="0" stop-color="#2C4642"/><stop offset="1" stop-color="#152321"/></radialGradient>
<linearGradient id="rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#55807A"/><stop offset="1" stop-color="#2B433F"/></linearGradient>
<filter id="sh" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="2" dy="4" stdDeviation="4" flood-opacity=".45"/></filter></defs>
<circle cx="220" cy="220" r="212" fill="url(#rim)"/><circle cx="220" cy="220" r="182" fill="url(#disc)"/>`;
  label.forEach((t,i)=>{const m=-72+36*i,on=i===z;
    h+=`<path d="${arc(174,m-17,m+17)}" fill="none" stroke="${on?RED:GREY}" stroke-width="${on?7:3}" opacity="${on?1:.5}"/>`;
    t.split(' ').forEach((w,n)=>{h+=`<path id="l${i}${n}" d="${arc(152-15*n,m-30,m+30)}" fill="none"/><text font-size="13" font-weight="700" letter-spacing=".4" fill="${on?RED:GREY}"><textPath href="#l${i}${n}" startOffset="50%" text-anchor="middle">${w}</textPath></text>`})});
  for(let k=0;k<16;k++){const b=k*22.5,l=k%4===0?118:k%2===0?92:58,w=k%2===0?11:7;
    h+=`<path d="M${P(b,l)}L${P(b+90,w)}L${P(b-90,w)}Z" fill="#7FB0A6" opacity="${k%2===0?.2:.12}"/>`}
  const T=P(a,122),B=P(a+180,82),L=P(a-90,15),R=P(a+90,15);
  h+=`<g filter="url(#sh)"><path d="M${T}L${L}L${C} ${C}Z" fill="${RED}"/><path d="M${T}L${R}L${C} ${C}Z" fill="${RED}" style="filter:brightness(.78)"/>
<path d="M${B}L${L}L${C} ${C}Z" fill="#DDE5E3"/><path d="M${B}L${R}L${C} ${C}Z" fill="#A9B8B5"/></g><circle cx="220" cy="220" r="6" fill="#152321" stroke="#fff" stroke-width="2"/>`;
  $('g').innerHTML=h;
  $('g').setAttribute('aria-label','Prediction: The CNY will be '+verdict[z].toLowerCase()+' in one year');
  $('verdict').textContent=verdict[z];
}
const lat=APP.latest;
drawCompass(lat.signal);
$('d1').textContent=lat.sd;$('d2').textContent=lat.zd;$('fx').textContent=lat.usdcny;
if(lat.hit2022!=null)$('track').innerHTML='TRACK RECORD: <b>'+lat.hit2022+'%</b> right since 2022';

// ---- Chart ----
const g=APP.graph;
let year=2025,group='all',adj=false;
const sgn=v=>(v>0?'+':v<0?'\u2212':'')+Math.abs(v);
const nice=m=>[4,10,20,30,40,60,80].find(n=>n>=m)||Math.ceil(m/20)*20;
const axis=M=>({range:[-M*1.02,M*1.02],tickvals:[-M,-M/2,0,M/2,M],ticktext:[-M,-M/2,0,M/2,M].map(sgn),
  tickfont:{size:13,color:'#46605B'},zeroline:true,zerolinecolor:'#6F817D',zerolinewidth:1,fixedrange:true});
function line(d,color,width,text){return{x:d.map(p=>p.x),y:d.map(p=>p.y),mode:'lines',line:{color,width},connectgaps:false,
  hoverinfo:text?'text':'skip',text:text?d.map(p=>p.y==null?'':text(p)):undefined}}
// Live days are drawn thicker. The live part starts at the last historical point, so that a single live day is visible.
function split(d){const i=d.findIndex(p=>p.live);return i<0?[d,[]]:[d.slice(0,i),d.slice(Math.max(0,i-1))]}
const hPred=p=>'Forecast for '+p.x+'<br>Date: '+p.sd+'<br>Prediction: '+sgn(p.y)+' points<br>Zone: '+p.sl+'<br>USD/CNY: '+p.cx;
const hAdj=p=>'Forecast for '+p.x+'<br>Date: '+p.sd+'<br>Adjusted: '+sgn(p.y)+' points<br>Exchange rate effect removed: '+sgn(p.ay)+' points';
const hGrp=p=>'Forecast for '+p.x+'<br>Date: '+p.sd+'<br>Prediction: '+sgn(p.y)+' points<br>Firms: '+p.n;
const hAct=p=>p.x+'<br>Actual change: '+sgn(Math.round(p.y*100)/100)+'%<br>USD/CNY: '+p.cx+'<br>One year earlier: '+p.cp;
function draw(){
  const iso=year+'-01-01',from=d=>(d||[]).filter(p=>p.x>=iso);
  const red=from(g.red),act=from(g.black),leg=[],tr=[];
  const grp=group!=='all'&&g.groups&&g.groups[group]?from(g.groups[group]):null;
  let pts=red;
  tr.push({...line(act,'#17211F',2,hAct),yaxis:'y2'});
  if(grp){
    tr.push(line(red,'#B4BDBB',1.3),line(grp,'#C23B37',2.4,hGrp));pts=pts.concat(grp);
    leg.push(['#C23B37',$('grpSel').selectedOptions[0].textContent],['#B4BDBB','All Firms']);
  }else{
    const[h,l]=split(red);tr.push(line(h,'#C23B37',2.4,hPred));if(l.length)tr.push(line(l,'#C23B37',4.5,hPred));
    leg.push(['#C23B37','Prediction shifted one year forward']);
    if(adj&&g.teal){const t=from(g.teal),[a,b]=split(t);tr.push(line(a,'#4DB397',2,hAdj));if(b.length)tr.push(line(b,'#4DB397',4.5,hAdj));pts=pts.concat(t);leg.push(['#4DB397','Adjusted'])}
  }
  leg.push(['#17211F','Actual USD/CNY change year-over-year']);
  const max=d=>Math.max(1,...d.filter(p=>p.y!=null).map(p=>Math.abs(p.y)));
  const end=g.red[g.red.length-1].x;
  Plotly.react('graph',tr,{margin:{l:44,r:40,t:8,b:34},paper_bgcolor:'#fff',plot_bgcolor:'#fff',showlegend:false,hovermode:'closest',
    font:{family:'Archivo,Helvetica Neue,Arial,sans-serif',color:'#17211F'},hoverlabel:{bgcolor:'#fff',bordercolor:'#2F4E49',font:{size:13,color:'#17211F'},align:'left'},
    xaxis:{type:'date',range:[iso,end],dtick:'M12',tick0:'2020-01-01',tickformat:'%Y',ticklabelposition:'outside right',tickfont:{size:13,color:'#46605B'},showgrid:false,fixedrange:true},
    yaxis:{...axis(nice(max(pts))),gridcolor:'#DDE3E2'},yaxis2:{...axis(nice(max(act))),overlaying:'y',side:'right',showgrid:false}
  },{responsive:true,displayModeBar:false});
  $('legend').innerHTML=leg.map(([c,t])=>'<li><i style="background:'+c+'"></i>'+t.replace(/&/g,'&amp;')+'</li>').join('');
  $('btn2025').setAttribute('aria-pressed',year===2025);$('btn2020').setAttribute('aria-pressed',year===2020);
  $('btnAdj').setAttribute('aria-pressed',adj&&!grp);$('btnAdj').disabled=!!grp;
}
$('btn2025').onclick=()=>{year=2025;draw()};
$('btn2020').onclick=()=>{year=2020;draw()};
$('btnAdj').onclick=()=>{adj=!adj;draw()};
$('grpSel').onchange=e=>{group=e.target.value;draw()};
if(!g.groups)$('grpSel').hidden=true;
draw();
