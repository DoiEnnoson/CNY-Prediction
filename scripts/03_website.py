#!/usr/bin/env python3
"""
03_website.py — Generate docs/index.html from data/signal.csv.

Run after 01_daily.py:
  python scripts/03_website.py
"""

import csv
import datetime
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

SIGNAL_CSV = DATA / "signal.csv"
INDEX_HTML = DOCS / "index.html"

LOOKBACK_DAYS = 364


def load_signal():
    rows = []
    with open(SIGNAL_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r["signal_erw"]:
                continue
            rows.append(r)
    return rows


def build_data(rows):
    # Index by date for year-ago lookup
    by_date = {r["date"]: float(r["usdcny"]) for r in rows}

    red  = []  # {x: zieldatum, y: signal_erw, sig_date, sig_val, stufe_label, usdcny}
    black = []  # {x: date, y: actual_change}
    first_live = None

    stufe_labels = {
         2: "Much stronger",
         1: "Stronger",
         0: "Neutral",
        -1: "Weaker",
        -2: "Much weaker",
    }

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
            "x":     zieldatum,
            "y":     round(sig_val, 3),
            "sd":    sig_date,
            "sl":    stufe_labels.get(stufe, ""),
            "st":    stufe,
            "cx":    str(usdcny),
            "live":  art == "live",
        })

        # Black line: actual year-over-year CNY change at sig_date
        prior_dt = (datetime.date.fromisoformat(sig_date)
                    - datetime.timedelta(days=LOOKBACK_DAYS)).isoformat()
        prior_cny = by_date.get(prior_dt)
        # Try nearby dates if exact not found
        if prior_cny is None:
            for off in range(1, 29):
                for sign in (-1, 1):
                    d2 = (datetime.date.fromisoformat(sig_date)
                          - datetime.timedelta(days=LOOKBACK_DAYS + off * sign))
                    v2 = by_date.get(d2.isoformat())
                    if v2 is not None:
                        prior_cny = v2
                        break
                if prior_cny is not None:
                    break

        if prior_cny is not None and prior_cny > 0:
            actual = -(usdcny / prior_cny - 1) * 100   # positive = yuan stronger
            black.append({
                "x":  sig_date,
                "y":  round(actual, 3),
                "cx": str(usdcny),
                "cp": str(round(prior_cny, 4)),
            })

    return {
        "red":        red,
        "black":      black,
        "first_live": first_live,
    }


def latest_signal(rows):
    for r in reversed(rows):
        if r["signal_erw"]:
            dt = datetime.date.fromisoformat(r["date"])
            zt = datetime.date.fromisoformat(r["zieldatum"])
            return {
                "signal":  float(r["signal_erw"]),
                "stufe":   int(r["stufe"]),
                "sd":      dt.strftime("%-d %b %Y"),
                "zd":      zt.strftime("%-d %b %Y"),
                "usdcny":  r["usdcny"],
            }
    return None


def build_html(latest, graph_data):
    data_json = json.dumps({"latest": latest, "graph": graph_data},
                           separators=(",", ":"))

    today_iso = datetime.date.today().isoformat()

    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CNY Prediction Signal</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f8f8f8;color:#222;font-family:"Helvetica Neue",Arial,sans-serif}}
.header{{background:#fff;border-bottom:1px solid #ddd;padding:20px 24px}}
.header h1{{font-size:1.05rem;margin:0 0 4px 0;color:#222}}
.header .sub{{font-size:0.82rem;color:#666;margin:0}}
.card{{background:#fff;border-radius:6px;border:1px solid #e0e0e0;margin:16px;padding:16px}}
.gauge-wrap{{max-width:520px;margin:0 auto;text-align:center}}
.gauge-wrap svg{{width:100%;height:auto;display:block}}
#pred{{font-size:clamp(17px,4vw,22px);margin:10px 0 4px;font-weight:600}}
#sub{{margin:0;color:#555;font-size:14px}}
.facts{{display:flex;justify-content:center;gap:8px 28px;flex-wrap:wrap;margin-top:10px}}
.facts div{{font-size:12px;color:#666}}.facts b{{display:block;font-size:15px;color:#222;font-weight:600;margin-top:2px}}
.note{{font-size:11px;color:#999;margin-top:14px}}
.toggle-row{{display:flex;gap:8px;margin-bottom:12px}}
.btn{{padding:5px 12px;border:1px solid #ccc;background:#fff;border-radius:4px;cursor:pointer;font-size:13px;color:#444}}
.btn.active{{background:#42645F;color:#fff;border-color:#42645F}}
#graph{{width:100%;height:360px}}
.comment{{font-size:0.85rem;line-height:1.6;color:#444;margin-top:8px;
  border-top:1px solid #eee;padding-top:12px;min-height:60px}}
.footer{{font-size:11px;color:#aaa;text-align:center;padding:16px;margin-top:8px}}
@media(max-width:440px){{.card{{margin:8px;padding:12px}}#graph{{height:300px}}}}
</style></head>
<body>
<div class="header">
  <h1>CNY Prediction Signal</h1>
  <p class="sub">Where is the Chinese yuan heading in one year?</p>
</div>

<div class="card">
  <div class="gauge-wrap">
    <svg id="g" viewBox="75 45 490 262" role="img"></svg>
    <h2 id="pred"></h2><p id="sub"></p>
    <div class="facts">
      <div>Signal date<b id="d1"></b></div>
      <div>Forecast for<b id="d2"></b></div>
      <div>USD/CNY<b id="fx"></b></div>
    </div>
    <p class="note">The scale shows signal strength, not how far the CNY will move.</p>
  </div>
</div>

<div class="card">
  <div class="toggle-row">
    <button class="btn active" id="btn2025" onclick="setStart(2025)">From Jan 2025</button>
    <button class="btn" id="btn2020" onclick="setStart(2020)">From Jan 2020</button>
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

<div class="footer">
  Data: <a href="https://github.com/DoiEnnoson/CNY-Prediction"
    style="color:#42645F">DoiEnnoson/CNY-Prediction</a>
  &nbsp;|&nbsp; Updated {today_iso}
</div>

<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<script>
const APP = {data_json};
const lim=[-15,-5,-1,1,5,15];
const zones=[['#911314','Much','weaker'],['#C98889','Weaker',''],['#C9C9C9','Neutral',''],['#8DBFAE','Stronger',''],['#42645F','Much','stronger']];
const verdict=['much weaker','weaker','little changed','stronger','much stronger'];
const textCol=['#911314','#A85052','#666','#3F8A72','#42645F'];
function zone(s){{return s<-5?0:s<-1?1:s<=1?2:s<=5?3:4}}
function angle(s){{
  const v=Math.max(-14.5,Math.min(14.5,s)),i=zone(v);
  return 180-36*(i+(v-lim[i])/(lim[i+1]-lim[i]));
}}
function drawGauge(sig){{
  const cx=320,cy=290,R=230,r=150;
  const P=(a,l)=>{{const t=a*Math.PI/180;return[cx+l*Math.cos(t),cy-l*Math.sin(t)]}};
  const z=zone(sig);let h='';
  zones.forEach((k,i)=>{{
    const a=180-36*i-(i?.7:0),b=180-36*(i+1)+(i<4?.7:0),o=i===z?R+10:R;
    const A=P(a,o),B=P(b,o),C=P(b,r),D=P(a,r);
    h+=`<path d="M${{A}}A${{o}} ${{o}} 0 0 1 ${{B}}L${{C}}A${{r}} ${{r}} 0 0 0 ${{D}}Z" fill="${{k[0]}}" opacity="${{i===z?1:.5}}"/>`;
    const m=P((a+b)/2,(R+r)/2+(i===0||i===4?6:0)),c=(i===0||i===4)?'#fff':'#222',dy=k[2]?-3:5;
    h+=`<text x="${{m[0]}}" y="${{m[1]+dy}}" text-anchor="middle" font-size="15" font-weight="${{i===z?700:400}}" fill="${{c}}">${{k[1]}}${{k[2]?`<tspan x="${{m[0]}}" dy="17">${{k[2]}}</tspan>`:''}}`;
    h+='</text>';
  }});
  const a=angle(sig),T=P(a,r-10),L=P(a+90,7),M=P(a-90,7);
  h+=`<path d="M${{L}}L${{T}}L${{M}}Z" fill="#222"/><circle cx="${{cx}}" cy="${{cy}}" r="12" fill="#222"/><circle cx="${{cx}}" cy="${{cy}}" r="4" fill="#fff"/>`;
  document.getElementById('g').innerHTML=h;
  document.getElementById('g').setAttribute('aria-label','Signal: '+verdict[z]+' in one year');
}}

const lat=APP.latest;
drawGauge(lat.signal);
const num=(lat.signal>0?'+':lat.signal<0?'−':'')+Math.abs(lat.signal).toFixed(1);
const z0=zone(lat.signal);
document.getElementById('pred').innerHTML=`The CNY will be <span style="color:${{textCol[z0]}}">${{verdict[z0]}}</span>`;
document.getElementById('sub').textContent=`in one year · signal ${{num}} points`;
document.getElementById('d1').textContent=lat.sd;
document.getElementById('d2').textContent=lat.zd;
document.getElementById('fx').textContent=lat.usdcny;

// Graph
const g=APP.graph;
const today='{today_iso}';
const fl=g.first_live;

function makeTraces(startYear){{
  const startISO=startYear+'-01-01';
  const red_h=g.red.filter(d=>d.x>=startISO&&!d.live);
  const red_l=g.red.filter(d=>d.x>=startISO&&d.live);
  const blk=g.black.filter(d=>d.x>=startISO);

  const mkHover=(d)=>
    `${{d.x}}<br>Signal: ${{d.y>0?'+':''}}${{d.y}} pp<br>Zone: ${{d.sl}}<br>USD/CNY (signal date): ${{d.cx}}`;

  const traces=[
    {{x:blk.map(d=>d.x),y:blk.map(d=>d.y),
      name:'Actual USD/CNY change YoY',mode:'lines',
      line:{{color:'#222',width:1.5}},yaxis:'y2',
      hovertemplate:'%{{x}}<br>Actual change: %{{y:.2f}}%<br>CNY now: %{{customdata[0]}}<br>CNY 1y ago: %{{customdata[1]}}<extra></extra>',
      customdata:blk.map(d=>[d.cx,d.cp])}},
    {{x:red_h.map(d=>d.x),y:red_h.map(d=>d.y),
      name:'Prediction (historical)',mode:'lines',
      line:{{color:'#C23B37',width:1.5}},
      hovertemplate:blk.length?undefined:mkHover,
      customdata:red_h.map(mkHover),
      hoverinfo:'text',text:red_h.map(mkHover)}},
  ];
  if(red_l.length){{
    traces.push({{x:red_l.map(d=>d.x),y:red_l.map(d=>d.y),
      name:'Prediction (live)',mode:'lines',
      line:{{color:'#C23B37',width:3}},
      hoverinfo:'text',text:red_l.map(mkHover)}});
  }}
  return traces;
}}

let curYear=2025;
function setStart(y){{
  curYear=y;
  document.getElementById('btn2025').className='btn'+(y===2025?' active':'');
  document.getElementById('btn2020').className='btn'+(y===2020?' active':'');
  Plotly.react('graph',makeTraces(y),makeLayout(y),{{responsive:true}});
}}

function makeLayout(startYear){{
  return {{
    margin:{{l:48,r:48,t:20,b:36}},
    paper_bgcolor:'#fff',plot_bgcolor:'#fff',
    showlegend:true,
    legend:{{orientation:'h',y:-0.12,x:0.5,xanchor:'center',font:{{size:11}}}},
    xaxis:{{type:'date',range:[startYear+'-01-01',
      new Date(new Date().setFullYear(new Date().getFullYear()+1)).toISOString().slice(0,10)],
      tickfont:{{size:11}},gridcolor:'#eee'}},
    yaxis:{{title:'Signal (PP)',tickfont:{{size:11}},gridcolor:'#eee',
      zeroline:true,zerolinecolor:'#bbb',zerolinewidth:1}},
    yaxis2:{{title:'Actual change (%)',overlaying:'y',side:'right',
      tickfont:{{size:11}},zeroline:true,zerolinecolor:'#bbb',zerolinewidth:1}},
    shapes:[{{
      type:'line',x0:today,x1:today,y0:0,y1:1,yref:'paper',
      line:{{color:'#aaa',width:1,dash:'dot'}}
    }}],
  }};
}}

Plotly.newPlot('graph',makeTraces(2025),makeLayout(2025),{{responsive:true}});
</script>
</body></html>
"""


def main():
    rows = load_signal()
    if not rows:
        print("No signal data found.")
        return

    lat   = latest_signal(rows)
    gdata = build_data(rows)
    html  = build_html(lat, gdata)

    DOCS.mkdir(exist_ok=True)
    INDEX_HTML.write_text(html, encoding="utf-8")
    print(f"Written: {INDEX_HTML}  ({len(html):,} chars)")
    print(f"Latest: {lat['sd']}  signal={lat['signal']:+.3f} PP  stufe={lat['stufe']}")
    print(f"Red points: {len(gdata['red'])}  Black points: {len(gdata['black'])}")


if __name__ == "__main__":
    main()
