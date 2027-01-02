#!/usr/bin/env python3
"""
03_website.py — Generate docs/index.html from data/signal.csv.

Run after 01_daily.py:
  python scripts/03_website.py
"""

import bisect
import csv
import datetime
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

SIGNAL_CSV  = DATA / "signal.csv"
SIG_BER_CSV = DATA / "signal_bereinigt.csv"
INDEX_HTML  = DOCS / "index.html"
METHOD_MD   = ROOT / "METHOD.md"
METHOD_HTML = DOCS / "method.html"

LOOKBACK_DAYS   = 364
FALLBACK_DAYS   = 28
MIN_GROUP_FIRMS = 5
SIGNAL_START    = datetime.date(2019, 1, 1)
ABSCHLAEGE_CSV  = DATA / "abschlaege.csv"
PAIRS_CSV       = ROOT / "config" / "pairs_all.csv"

# Placeholders replaced at build time (avoids brace-escaping in JavaScript)
_PLACEHOLDER_DATA = "__DATA_JSON__"
_PLACEHOLDER_TODAY = "__TODAY_ISO__"

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CNY Prediction Project</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f8f8f8;color:#222;font-family:"Helvetica Neue",Arial,sans-serif}
header{text-align:center;padding:32px 16px 24px;border-bottom:1px solid #ddd}
header h1{font-size:clamp(28px,6vw,42px);line-height:1.15;margin:0 0 10px;color:#222}
header p{font-size:clamp(18px,3.8vw,25px);line-height:1.3;margin:0;color:#42645F;text-wrap:balance}
.card{background:#fff;border-radius:6px;border:1px solid #e0e0e0;margin:16px;padding:16px}
.compass-wrap{max-width:460px;margin:0 auto;text-align:center}
.compass-wrap svg{width:100%;height:auto;display:block}
#pred{font-size:clamp(19px,4.6vw,25px);margin:14px 0 4px;font-weight:600;text-wrap:balance}
#sub{margin:0 0 14px;color:#555;font-size:14px}
.facts{display:flex;justify-content:center;gap:12px 32px;flex-wrap:wrap}
.facts div{font-size:12px;color:#666;letter-spacing:.06em}
.facts b{display:block;font-size:17px;color:#222;font-weight:600;margin-top:2px}
.note{font-size:12px;color:#777;margin-top:16px}
.toggle-row{display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;align-items:center}
.btn{padding:5px 12px;border:1px solid #ccc;background:#fff;border-radius:4px;cursor:pointer;font-size:13px;color:#444}
.btn.active{background:#42645F;color:#fff;border-color:#42645F}
.grp-sel{font-size:13px;border:1px solid #ccc;border-radius:4px;padding:4px 8px;color:#444;background:#fff;cursor:pointer;margin-left:auto;max-width:260px}
#graph{width:100%;height:360px}
.comment{font-size:0.85rem;line-height:1.6;color:#444;margin-top:8px;
  border-top:1px solid #eee;padding-top:12px;min-height:60px}
footer{font-size:12px;color:#777;text-align:center;padding:20px 12px;line-height:1.7;text-wrap:balance}
footer a{color:#42645F}
@media(max-width:440px){.card{margin:8px;padding:12px}#graph{height:300px}}
</style></head>
<body>
<header>
  <h1>CNY Prediction Project</h1>
  <p>Where is the Chinese yuan heading in one year?</p>
</header>

<div class="card">
  <div class="compass-wrap">
    <svg id="g" viewBox="0 0 440 440" role="img"></svg>
    <h2 id="pred"></h2><p id="sub"></p>
    <div class="facts">
      <div>DATE<b id="d1"></b></div>
      <div>FORECAST FOR<b id="d2"></b></div>
      <div>USD/CNY TODAY<b id="fx"></b></div>
    </div>
    <p id="track" style="margin:14px 0 0;color:#666;font-size:13px;letter-spacing:.06em"></p>
    <p class="note">The compass shows a direction, not the size of the move.</p>
  </div>
</div>

<div class="card">
  <div class="toggle-row">
    <button class="btn active" id="btn2025" onclick="setStart(2025)">From Jan 2025</button>
    <button class="btn" id="btn2020" onclick="setStart(2020)">From Jan 2020</button>
    <button class="btn" id="btnAdj" onclick="toggleAdj()" style="margin-left:8px;border-color:#4DB397;color:#4DB397">Adjusted</button>
    <select class="grp-sel" id="grpSel" onchange="setGroup(this.value)">
      <option value="all">All firms</option>
      <optgroup label="Sectors">
        <option value="financials">Financials</option>
        <option value="energy">Energy &amp; materials</option>
        <option value="industrials">Industrials, construction &amp; real estate</option>
        <option value="transport">Transport &amp; utilities</option>
        <option value="consumer">Consumer &amp; autos</option>
        <option value="health">Health care</option>
        <option value="technology">Technology &amp; telecom</option>
      </optgroup>
      <optgroup label="Market orientation">
        <option value="export">Export-oriented (30%+ abroad)</option>
        <option value="mixed">Mixed (10–30%)</option>
        <option value="domestic">Domestic (under 10%)</option>
      </optgroup>
    </select>
  </div>
  <div id="graph"></div>
  <p style="font-size:11px;color:#999;margin:6px 0 0">
    Red: prediction shifted one year forward &nbsp;|&nbsp;
    Black: actual USD/CNY change year-over-year
  </p>
</div>

<div class="card">
  <p class="comment" id="comment"><!-- Hado's comment goes here --></p>
</div>

<footer>&copy; <a href="mailto:doisnews@gmail.com">D&oacute;i Ennoson</a> &nbsp;|&nbsp; <a href="method.html">Method</a> &nbsp;|&nbsp; Data: <a href="https://github.com/DoiEnnoson/CNY-Prediction">DoiEnnoson/CNY-Prediction</a> &nbsp;|&nbsp; Updated __TODAY_ISO__</footer>

<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<script>
const APP = __DATA_JSON__;

// ── Compass ──────────────────────────────────────────────────────────────────
const lim=[-15,-5,-1,1,5,15];
const label=['MUCH WEAKER','WEAKER','NEUTRAL','STRONGER','MUCH STRONGER'];
const verdict=['MUCH WEAKER','WEAKER','LITTLE CHANGED','STRONGER','MUCH STRONGER'];
const RED='#E5605F',GREY='#9AA5A2';
const REDTEXT='#911314';
const zone=s=>s<-5?0:s<-1?1:s<=1?2:s<=5?3:4;
const angle=s=>{const v=Math.max(-14.5,Math.min(14.5,s)),i=zone(v);return -90+36*(i+(v-lim[i])/(lim[i+1]-lim[i]))};
const C=220,P=(a,l)=>{const t=a*Math.PI/180;return[C+l*Math.sin(t),C-l*Math.cos(t)]};
const arc=(r,a,b)=>`M${P(a,r)}A${r} ${r} 0 0 1 ${P(b,r)}`;

function drawCompass(sig){
  const z=zone(sig),a=angle(sig);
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
  document.getElementById('g').innerHTML=h;
  document.getElementById('g').setAttribute('aria-label','Prediction: The CNY will be '+verdict[z].toLowerCase()+' in one year');
}

const lat=APP.latest;
drawCompass(lat.signal);
const z0=zone(lat.signal);
document.getElementById('pred').innerHTML='PREDICTION: The CNY will be <span style="color:'+REDTEXT+';letter-spacing:.06em;white-space:nowrap">'+verdict[z0]+'</span>';
document.getElementById('sub').textContent='in one year';
document.getElementById('d1').textContent=lat.sd;
document.getElementById('d2').textContent=lat.zd;
document.getElementById('fx').textContent=lat.usdcny;
if(lat.hit2022!=null)document.getElementById('track').innerHTML='TRACK RECORD: <b>'+lat.hit2022+'%</b> right since 2022';

// ── Graph ─────────────────────────────────────────────────────────────────────
const g=APP.graph;
const today='__TODAY_ISO__';

const GRP_LABELS={
  financials:'Financials',energy:'Energy & materials',
  industrials:'Industrials, construction & real estate',
  transport:'Transport & utilities',consumer:'Consumer & autos',
  health:'Health care',technology:'Technology & telecom',
  export:'Export-oriented',mixed:'Mixed',domestic:'Domestic'
};

let curYear=2025;
let curGroup='all';
let showAdj=false;

function makeTraces(startYear){
  const startISO=startYear+'-01-01';
  const red_h=g.red.filter(d=>d.x>=startISO&&!d.live);
  const red_l=g.red.filter(d=>d.x>=startISO&&d.live);
  const blk=g.black.filter(d=>d.x>=startISO);
  const mkHover=(d)=>'Target: '+d.x+'<br>Date: '+d.sd+'<br>Prediction: '+(d.y>0?'+':'')+d.y+' points<br>Zone: '+d.sl+'<br>USD/CNY: '+d.cx;
  const mkHoverAdj=(d)=>'Target: '+d.x+'<br>Date: '+d.sd+'<br>Adjusted: '+(d.y>0?'+':'')+d.y+' points<br>FX effect: '+(d.ay>0?'+':'')+d.ay+' points';

  const blkTrace={x:blk.map(d=>d.x),y:blk.map(d=>d.y),
    name:'Actual USD/CNY change YoY',mode:'lines',
    line:{color:'#222',width:1.5},yaxis:'y2',
    hovertemplate:'%{x}<br>Actual change: %{y:.2f}%<br>CNY now: %{customdata[0]}<br>CNY 1y ago: %{customdata[1]}<extra></extra>',
    customdata:blk.map(d=>[d.cx,d.cp])};

  if(curGroup!=='all' && g.groups && g.groups[curGroup]){
    const grpLabel=GRP_LABELS[curGroup]||curGroup;
    const grpAll=g.groups[curGroup].filter(d=>d.x>=startISO);
    const mkGrpHover=(d)=>d.y===null?'':'Target: '+d.x+'<br>Date: '+d.sd+'<br>Prediction: '+(d.y>0?'+':'')+d.y+' points<br>Firms: '+d.n;
    return [
      blkTrace,
      {x:red_h.map(d=>d.x),y:red_h.map(d=>d.y),
        name:'All firms',mode:'lines',line:{color:'#bbb',width:1},hoverinfo:'none'},
      {x:grpAll.map(d=>d.x),y:grpAll.map(d=>d.y),
        name:grpLabel,mode:'lines',line:{color:'#C23B37',width:2},
        connectgaps:false,hoverinfo:'text',text:grpAll.map(mkGrpHover)},
    ];
  }

  const traces=[blkTrace,
    {x:red_h.map(d=>d.x),y:red_h.map(d=>d.y),
      name:'Prediction (historical)',mode:'lines',
      line:{color:'#C23B37',width:1.5},
      hoverinfo:'text',text:red_h.map(mkHover)},
  ];
  if(red_l.length){
    traces.push({x:red_l.map(d=>d.x),y:red_l.map(d=>d.y),
      name:'Prediction (live)',mode:'lines',
      line:{color:'#C23B37',width:3},
      hoverinfo:'text',text:red_l.map(mkHover)});
  }
  if(showAdj&&g.teal){
    const tl_h=g.teal.filter(d=>d.x>=startISO&&!d.live);
    const tl_l=g.teal.filter(d=>d.x>=startISO&&d.live);
    if(tl_h.length){
      traces.push({x:tl_h.map(d=>d.x),y:tl_h.map(d=>d.y),
        name:'Adjusted (historical)',mode:'lines',
        line:{color:'#4DB397',width:1.5},
        hoverinfo:'text',text:tl_h.map(mkHoverAdj)});
    }
    if(tl_l.length){
      traces.push({x:tl_l.map(d=>d.x),y:tl_l.map(d=>d.y),
        name:'Adjusted (live)',mode:'lines',
        line:{color:'#4DB397',width:3},
        hoverinfo:'text',text:tl_l.map(mkHoverAdj)});
    }
  }
  return traces;
}

function makeLayout(startYear){
  const iso=startYear+'-01-01';
  let ys=[...g.red,...(showAdj&&g.teal?g.teal:[])].filter(d=>d.x>=iso).map(d=>Math.abs(d.y));
  if(curGroup!=='all' && g.groups && g.groups[curGroup]){
    const gy=g.groups[curGroup].filter(d=>d.x>=iso&&d.y!==null).map(d=>Math.abs(d.y));
    if(gy.length) ys=[...ys,...gy];
  }
  const ya=g.black.filter(d=>d.x>=iso).map(d=>Math.abs(d.y));
  const Ms=Math.max(5,...ys)*1.1;
  const Ma=Math.max(5,...ya)*1.1;
  return {
    margin:{l:48,r:48,t:20,b:36},
    paper_bgcolor:'#fff',plot_bgcolor:'#fff',
    showlegend:true,
    legend:{orientation:'h',y:-0.12,x:0.5,xanchor:'center',font:{size:11}},
    xaxis:{type:'date',range:[iso,
      new Date(new Date().setFullYear(new Date().getFullYear()+1)).toISOString().slice(0,10)],
      tickfont:{size:11},gridcolor:'#eee'},
    yaxis:{range:[-Ms,Ms],title:'Prediction (points)',tickfont:{size:11},gridcolor:'#eee',
      zeroline:true,zerolinecolor:'#bbb',zerolinewidth:1},
    yaxis2:{range:[-Ma,Ma],title:'Actual change (%) ↑ stronger CNY',
      overlaying:'y',side:'right',
      tickfont:{size:11},zeroline:true,zerolinecolor:'#bbb',zerolinewidth:1},
    shapes:[{
      type:'line',x0:today,x1:today,y0:0,y1:1,yref:'paper',
      line:{color:'#aaa',width:1,dash:'dot'}
    }],
  };
}

function setStart(y){
  curYear=y;
  document.getElementById('btn2025').className='btn'+(y===2025?' active':'');
  document.getElementById('btn2020').className='btn'+(y===2020?' active':'');
  Plotly.react('graph',makeTraces(y),makeLayout(y),{responsive:true});
}
function setGroup(key){
  curGroup=key;
  const b=document.getElementById('btnAdj');
  if(key==='all'){
    b.disabled=false;b.style.opacity='1';b.style.cursor='pointer';
  } else {
    if(showAdj){showAdj=false;b.style.background='';b.style.color='#4DB397';}
    b.disabled=true;b.style.opacity='0.4';b.style.cursor='not-allowed';
  }
  Plotly.react('graph',makeTraces(curYear),makeLayout(curYear),{responsive:true});
}
function toggleAdj(){
  if(curGroup!=='all')return;
  showAdj=!showAdj;
  const b=document.getElementById('btnAdj');
  b.style.background=showAdj?'#4DB397':'';
  b.style.color=showAdj?'#fff':'#4DB397';
  b.style.borderColor='#4DB397';
  Plotly.react('graph',makeTraces(curYear),makeLayout(curYear),{responsive:true});
}

Plotly.newPlot('graph',makeTraces(2025),makeLayout(2025),{responsive:true});
(function(){var c=document.getElementById('comment');if(c&&!c.textContent.trim())c.closest('.card').style.display='none';})();
</script>
</body></html>
"""


METHOD_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Method – CNY Prediction Project</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f8f8f8;color:#222;font-family:"Helvetica Neue",Arial,sans-serif}
nav{padding:14px 20px;border-bottom:1px solid #ddd;font-size:13px}
nav a{color:#42645F;text-decoration:none}
nav a:hover{text-decoration:underline}
.content{max-width:720px;margin:0 auto;padding:32px 20px 48px}
h1{font-size:clamp(22px,5vw,32px);margin:0 0 24px;color:#222}
h2{font-size:clamp(15px,3.5vw,19px);margin:32px 0 10px;color:#222;border-bottom:1px solid #e0e0e0;padding-bottom:5px}
p{line-height:1.65;margin:0 0 14px;font-size:15px}
a{color:#42645F}
strong{font-weight:600}
table{border-collapse:collapse;width:100%;margin:16px 0;font-size:14px}
th,td{text-align:left;padding:7px 12px;border:1px solid #ddd}
th{background:#f0f0f0;font-weight:600}
pre{background:#f0f0f0;padding:12px 16px;border-radius:4px;overflow-x:auto;font-family:monospace;font-size:14px;margin:14px 0}
code{font-family:monospace;font-size:.9em;background:#f0f0f0;padding:1px 4px;border-radius:3px}
pre code{background:none;padding:0}
footer{font-size:12px;color:#777;text-align:center;padding:20px 12px;line-height:1.7;border-top:1px solid #e0e0e0;margin-top:24px}
footer a{color:#42645F}
</style></head>
<body>
<nav><a href="index.html">← CNY Prediction Project</a></nav>
<div class="content">
__METHOD_BODY__
</div>
<footer>&copy; <a href="mailto:doisnews@gmail.com">D&oacute;i Ennoson</a> &nbsp;|&nbsp; <a href="index.html">Prediction</a> &nbsp;|&nbsp; Data: <a href="https://github.com/DoiEnnoson/CNY-Prediction">DoiEnnoson/CNY-Prediction</a> &nbsp;|&nbsp; Updated __TODAY_ISO__</footer>
</body></html>
"""


def load_signal():
    rows = []
    with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r["signal_erw"]:
                continue
            rows.append(r)
    return rows


def compute_hit_rate(rows, start_year=2022):
    """Percent of resolved signals since start_year where direction matched actual CNY change.

    Resolved = zieldatum <= last date in signal.csv.
    Fallback: rate at zieldatum, else last available up to 10 days before. Never after.
    """
    by_date = {r["date"]: float(r["usdcny"]) for r in rows}
    max_date = max(by_date) if by_date else ""
    hits = total = 0
    for r in rows:
        if int(r["date"][:4]) < start_year:
            continue
        if not r.get("signal_erw"):
            continue
        sig = float(r["signal_erw"])
        zd = r["zieldatum"]
        if zd > max_date:
            continue
        cny_target = by_date.get(zd)
        if cny_target is None:
            base = datetime.date.fromisoformat(zd)
            for off in range(1, 11):
                v = by_date.get((base - datetime.timedelta(days=off)).isoformat())
                if v is not None:
                    cny_target = v
                    break
        if cny_target is None:
            continue
        cny_now = float(r["usdcny"])
        actual = -(cny_target / cny_now - 1) * 100
        if (sig > 0 and actual > 0) or (sig < 0 and actual < 0):
            hits += 1
        total += 1
    return round(hits / total * 100) if total else None


def load_signal_bereinigt():
    rows = []
    if not SIG_BER_CSV.exists():
        return rows
    with open(SIG_BER_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("signal_bereinigt"):
                rows.append(r)
    return rows


def compute_group_signals(signal_rows):
    """Compute sector/orientation signals for each signal date (Erweitert firms only).

    Returns dict: group_key → [{x, y, n, sd}, ...] with y=None where < MIN_GROUP_FIRMS.
    Safe: any exception returns {} so the daily run is never blocked.
    """
    import sys
    try:
        if not ABSCHLAEGE_CSV.exists() or not PAIRS_CSV.exists():
            return {}

        SEKTOR_MAP = {
            "Finanzen":                      "financials",
            "Energie und Rohstoffe":         "energy",
            "Industrie, Bau und Immobilien": "industrials",
            "Verkehr und Versorger":         "transport",
            "Konsum und Autos":              "consumer",
            "Gesundheit":                    "health",
            "Technologie und Telekom":       "technology",
        }
        AUSRICHTUNG_MAP = {
            "Exportorientiert": "export",
            "Gemischt":         "mixed",
            "Binnenmarkt":      "domestic",
        }
        SEKTOR_KEYS = set(SEKTOR_MAP.values())

        firm_sektor      = {}
        firm_ausrichtung = {}
        sektor_firms     = defaultdict(set)
        ausrichtung_firms = defaultdict(set)
        with open(PAIRS_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["Gruppe"] != "Erweitert":
                    continue
                h = r["H-Nummer"]
                s = SEKTOR_MAP.get(r["Branche"])
                a = AUSRICHTUNG_MAP.get(r["Ausrichtung"])
                if s:
                    firm_sektor[h] = s
                    sektor_firms[s].add(h)
                if a:
                    firm_ausrichtung[h] = a
                    ausrichtung_firms[a].add(h)

        all_h = set(firm_sektor) | set(firm_ausrichtung)

        hist_dates_map = defaultdict(list)
        hist_vals_map  = defaultdict(list)
        date_h_map     = defaultdict(dict)

        with open(ABSCHLAEGE_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                h = row["h_code"]
                if h not in all_h:
                    continue
                dt = datetime.date.fromisoformat(row["date"])
                D  = float(row["D"])
                hist_dates_map[h].append(dt)
                hist_vals_map[h].append(D)
                date_h_map[row["date"]][h] = D

        for h in list(hist_dates_map):
            paired = sorted(zip(hist_dates_map[h], hist_vals_map[h]))
            hist_dates_map[h] = [p[0] for p in paired]
            hist_vals_map[h]  = [p[1] for p in paired]

        def get_prior_h(h_code, today):
            dates = hist_dates_map.get(h_code)
            if not dates:
                return None
            target = today - datetime.timedelta(days=LOOKBACK_DAYS)
            i = bisect.bisect_right(dates, target) - 1
            if i < 0:
                return None
            gap = (target - dates[i]).days
            return hist_vals_map[h_code][i] if gap <= FALLBACK_DAYS else None

        all_keys = list(SEKTOR_MAP.values()) + list(AUSRICHTUNG_MAP.values())
        results = {k: [] for k in all_keys}

        for r in signal_rows:
            if not r.get("signal_erw"):
                continue
            sig_date  = r["date"]
            zieldatum = r["zieldatum"]
            today     = datetime.date.fromisoformat(sig_date)
            today_map = date_h_map.get(sig_date, {})

            for key in all_keys:
                if key in SEKTOR_KEYS:
                    group_h = sektor_firms[key] & today_map.keys()
                else:
                    group_h = ausrichtung_firms[key] & today_map.keys()

                changes = []
                for h in group_h:
                    prior = get_prior_h(h, today)
                    if prior is not None:
                        changes.append((today_map[h] - prior) * 100)

                if len(changes) >= MIN_GROUP_FIRMS:
                    results[key].append({"x": zieldatum,
                                         "y": round(sum(changes) / len(changes), 3),
                                         "n": len(changes), "sd": sig_date})
                else:
                    results[key].append({"x": zieldatum, "y": None,
                                         "n": 0, "sd": sig_date})

        return results

    except Exception as exc:
        print(f"WARNING: group signals failed — {exc}", file=sys.stderr)
        return {}


def build_data(rows, ber_rows=None):
    by_date = {r["date"]: float(r["usdcny"]) for r in rows}

    red   = []
    black = []
    first_live = None

    stufe_labels = {2: "Much stronger", 1: "Stronger", 0: "Neutral",
                    -1: "Weaker", -2: "Much weaker"}

    for r in rows:
        sig_date  = r["date"]
        zieldatum = r["zieldatum"]
        sig_val   = float(r["signal_erw"])
        stufe     = int(r["stufe"])
        usdcny    = float(r["usdcny"])
        art       = r["art"]

        if art == "live" and first_live is None:
            first_live = zieldatum

        red.append({
            "x":    zieldatum,
            "y":    round(sig_val, 3),
            "sd":   sig_date,
            "sl":   stufe_labels.get(stufe, ""),
            "st":   stufe,
            "cx":   str(usdcny),
            "live": art == "live",
        })

        prior_dt = (datetime.date.fromisoformat(sig_date)
                    - datetime.timedelta(days=LOOKBACK_DAYS)).isoformat()
        prior_cny = by_date.get(prior_dt)
        if prior_cny is None:
            for off in range(1, 29):  # backwards only — never a later rate
                d2 = (datetime.date.fromisoformat(sig_date)
                      - datetime.timedelta(days=LOOKBACK_DAYS + off))
                v2 = by_date.get(d2.isoformat())
                if v2 is not None:
                    prior_cny = v2
                    break

        if prior_cny is not None and prior_cny > 0:
            actual = -(usdcny / prior_cny - 1) * 100
            black.append({
                "x":  sig_date,
                "y":  round(actual, 3),
                "cx": str(usdcny),
                "cp": str(round(prior_cny, 4)),
            })

    teal = []
    for r in (ber_rows or []):
        teal.append({
            "x":    r["zieldatum"],
            "y":    round(float(r["signal_bereinigt"]), 3),
            "sd":   r["date"],
            "ay":   round(float(r["anteil_yuan"]), 3),
            "live": r["art"] == "live",
        })

    return {"red": red, "black": black, "teal": teal, "first_live": first_live}


def latest_signal(rows):
    for r in reversed(rows):
        if r["signal_erw"]:
            dt = datetime.date.fromisoformat(r["date"])
            zt = datetime.date.fromisoformat(r["zieldatum"])
            return {
                "signal":  float(r["signal_erw"]),
                "stufe":   int(r["stufe"]),
                "sd":      dt.strftime("%-d %b %Y").upper(),
                "zd":      zt.strftime("%-d %b %Y").upper(),
                "usdcny":  r["usdcny"],
            }
    return None


def build_method_html():
    """Read METHOD.md, convert to HTML, write docs/method.html."""
    import markdown as md
    md_text = METHOD_MD.read_text(encoding="utf-8")
    body_html = md.markdown(md_text, extensions=["tables"])
    today_iso = datetime.date.today().isoformat()
    html = (METHOD_HTML_TEMPLATE
            .replace("__METHOD_BODY__", body_html)
            .replace("__TODAY_ISO__", today_iso))
    METHOD_HTML.write_text(html, encoding="utf-8")
    print(f"Written: {METHOD_HTML}  ({len(html):,} chars)")


def build_html(latest, graph_data):
    data_json = json.dumps({"latest": latest, "graph": graph_data},
                           separators=(",", ":"))
    today_iso = datetime.date.today().isoformat()
    return (HTML_TEMPLATE
            .replace(_PLACEHOLDER_DATA,  data_json)
            .replace(_PLACEHOLDER_TODAY, today_iso))


def main():
    rows = load_signal()
    if not rows:
        print("No signal data found.")
        return

    ber_rows = load_signal_bereinigt()
    lat      = latest_signal(rows)
    hit      = compute_hit_rate(rows)
    if lat and hit is not None:
        lat["hit2022"] = hit
    gdata    = build_data(rows, ber_rows)
    groups   = compute_group_signals(rows)
    if groups:
        gdata["groups"] = groups
    html     = build_html(lat, gdata)

    DOCS.mkdir(exist_ok=True)
    INDEX_HTML.write_text(html, encoding="utf-8")
    print(f"Written: {INDEX_HTML}  ({len(html):,} chars)")
    print(f"Latest: {lat['sd']}  signal={lat['signal']:+.3f} PP  stufe={lat['stufe']}")
    print(f"Red points: {len(gdata['red'])}  Black points: {len(gdata['black'])}  "
          f"Teal points: {len(gdata['teal'])}")
    if METHOD_MD.exists():
        build_method_html()


if __name__ == "__main__":
    main()
