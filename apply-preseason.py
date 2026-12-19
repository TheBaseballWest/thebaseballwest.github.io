"""Publish only allowlisted historical/editorial scores; never research notes."""
import html,json,math,re
from pathlib import Path
from urllib.parse import urlparse
TEAMS={'smc':"Saint Mary's",'usd':'San Diego','scu':'Santa Clara','lmu':'LMU','pep':'Pepperdine','usf':'San Francisco','pac':'Pacific','sea':'Seattle U','por':'Portland'}
HOSTS={'wccsports.com','smcgaels.com','usdtoreros.com','santaclarabroncos.com','lmulions.com','pepperdinewaves.com','usfdons.com','pacifictigers.com','goseattleu.com','portlandpilots.com','seattleu.edu'}
def safe_source(v):
    if not isinstance(v,str) or len(v)>700:raise ValueError('Invalid archived source')
    u=urlparse(v)
    if u.scheme!='https' or u.username or u.password or not u.hostname or u.hostname.lower().removeprefix('www.') not in HOSTS:raise ValueError('Unapproved archived source hostname: '+str(u.hostname))
    return v
def number(v):
    if v is None:return None
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:raise ValueError('Invalid rating score')
    return round(v,2)
def clean_history(rows,team):
    if not isinstance(rows,list) or len(rows)>2:raise ValueError('Invalid historical records')
    out=[];years=set()
    for x in rows:
        y=x['year']
        if y not in (2025,2026) or y in years:raise ValueError('Invalid historical season')
        years.add(y);r={'year':y,'score':number(x['score']),'source':safe_source(x['source'])}
        keys=['games','wins','losses','ties'] if team else ['sample']
        for k in keys:
            n=x[k]
            if type(n) is not int or not 0<=n<=100000:raise ValueError('Invalid historical count')
            r[k]=n
        if team and r['games']!=r['wins']+r['losses']+r['ties']:raise ValueError('Inconsistent historical record')
        if not team:
            if x['unit'] not in ('AB','outs'):raise ValueError('Invalid sample unit')
            r['unit']=x['unit']
        out.append(r)
    return out
def ratings(x,team):
    base,score=number(x['baseline']),number(x['score']);method=x['method']
    if method not in ('historical','editorial','unranked') or (method=='unranked' and (score is not None or base is not None)) or (method=='historical' and (score is None or score!=base)) or (method=='editorial' and score is None):raise ValueError('Invalid rating method')
    return dict(baseline=base,score=score,method=method,history=clean_history(x['history'],team))
def plain(s,limit):
    if not isinstance(s,str) or not 0<len(s)<=limit or any(ord(c)<32 for c in s):raise ValueError('Invalid athlete name or position')
    return s
def sanitize(d):
    if d['season']!=2027 or d['model']!='historical-editorial-preseason-v1' or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',d['as_of']):raise ValueError('Invalid season/model')
    out=[];seen=set()
    for t in d['teams']:
        k=t['id']
        if k not in TEAMS or k in seen or len(t['players'])>140 or type(t['roster_available']) is not bool:raise ValueError('Invalid team')
        seen.add(k);players=[];pseen=set()
        for p in t['players']:
            pid,role=p['id'],p['role']
            if not re.fullmatch(r'[a-f0-9]{24}',pid) or role not in ('batting','pitching') or (pid,role) in pseen:raise ValueError('Invalid player identity')
            pseen.add((pid,role));players.append(dict(id=pid,name=plain(p['name'],100),position=plain(p['position'] or 'Unknown',70),role=role,**ratings(p,False)))
        players.sort(key=lambda r:(r['role'],r['score'] is None,-(r['score'] or 0),r['name']))
        out.append(dict(id=k,name=TEAMS[k],roster_available=t['roster_available'],players=players,**ratings(t,True)))
    if seen!=set(TEAMS):raise ValueError('Missing required team')
    out.sort(key=lambda r:(r['score'] is None,-(r['score'] or 0),r['name']))
    return dict(season=2027,as_of=d['as_of'],model=d['model'],teams=out)
def archive(d):
    e=html.escape
    def row(r):
        s=r['score']
        if s is None:return '<span>Not ranked · insufficient evidence</span>'
        label='Editorial' if r['method']=='editorial' else 'Historical'
        if r['method']=='editorial' and r['baseline'] is not None:label+=f" · baseline {r['baseline']:g}"
        return f'<span><strong>{s:g}</strong>/100 · {e(label)}</span><div class="pre-bar" role="img" aria-label="Preseason score {s:g} out of 100"><i style="left:{s}%"></i></div>'
    def history(r):
        if not r['history']:return '<small>Qualifying official historical statistics unavailable.</small>'
        return '<small>'+' · '.join(f'<a href="{e(h["source"],quote=True)}">{h["year"]}</a>: '+(f'{h["wins"]}–{h["losses"]} ({h["games"]} archived games)' if 'games' in h else f'{h["sample"]} {h["unit"]}') for h in r['history'])+'</small>'
    def ranks(rows):
        for i,r in enumerate(rows):
            rank='—' if r['score'] is None else str(next(j+1 for j,x in enumerate(rows) if x['score']==r['score']))
            yield rank,r
    out=['<section id="preseasonRankings" class="preseason"><div class="over">2027 SEASON · NCAA DIVISION I</div><h2>2027 preseason rankings</h2><span class="pill">Preseason rankings</span><p>Based on past performance and future predictions.</p><p><small>Updated '+e(d['as_of'])+'.</small></p>']
    for rank,t in ranks(d['teams']):
        out.append(f'<details><summary><strong>{rank}. {e(t["name"])}</strong>{row(t)}{history(t)}</summary>')
        if not t['roster_available']:out.append('<p>2027 roster not yet verified.</p>')
        for role,title in [('batting','Fielders · batting evidence'),('pitching','Pitchers')]:
            ps=[p for p in t['players'] if p['role']==role]
            if ps:out.append(f'<h3>{title}</h3>')
            for rank,p in ranks(ps):out.append(f'<details><summary>{rank}. {e(p["name"])} · {e(p["position"])} {row(p)}</summary>{history(p)}</details>')
        out.append('</details>')
    out.append('<p><a href="#rankings">2027 live power rankings</a></p></section>')
    return ''.join(out)
def install_social(index):
    """Responsive public account sidebar; no API credentials or paid reads."""
    if '<!-- baseball-west-social:v1 -->' in index:
        return index
    css = """<style id="baseball-west-social-style">
main,header>div{max-width:1260px}
.rankings-layout{display:grid;grid-template-columns:minmax(0,1fr);gap:20px;align-items:start}
.rankings-layout>#rankings{min-width:0}
.x-panel{background:#fff;border:1px solid var(--line);border-radius:14px;padding:17px;min-width:0;overflow:hidden}
.x-panel h2{font-size:20px;margin:0 0 5px}.x-account{margin:0 0 14px;font-size:13px}
.x-follow{display:flex;align-items:center;justify-content:center;min-height:44px;background:var(--nav);color:#fff;border-radius:9px;text-decoration:none;font-size:14px;font-weight:750;padding:10px 12px;gap:8px}
.x-timeline-frame{margin-top:16px;min-width:0;overflow:hidden}.x-timeline-frame iframe{max-width:100%!important}
.x-timeline-frame>a{display:block;padding:12px 0;font-size:13px;color:var(--green)}
.x-note{font-size:12px;margin:12px 0 0}.x-nav{color:#a4e5bc;font-weight:750}
@media(min-width:940px){.rankings-layout{grid-template-columns:minmax(0,1fr) minmax(280px,340px);gap:26px}.x-panel{position:sticky;top:18px;margin-top:2px}}
@media(max-width:600px){header>div{flex-wrap:wrap;gap:10px}nav{flex-wrap:wrap;align-items:center;row-gap:8px}.x-panel{padding:15px}}
</style>"""
    sidebar = """<!-- baseball-west-social:v1 --><aside id="latest-x" class="x-panel" aria-labelledby="latest-x-heading">
<h2 id="latest-x-heading">Latest from X</h2>
<p class="x-account">The Baseball West · @TheBaseballWest</p>
<a class="x-follow" href="https://x.com/TheBaseballWest" target="_blank" rel="noopener noreferrer">Follow on X <span aria-hidden="true">↗</span></a>
<div class="x-timeline-frame"><a class="twitter-timeline" data-height="720" data-dnt="true" data-theme="light" href="https://twitter.com/TheBaseballWest">View the latest posts from @TheBaseballWest on X</a></div>
<p class="x-note">If posts do not appear here, open our profile on X.</p>
</aside><!-- /baseball-west-social:v1 -->"""
    if index.count('<section id="rankings">') != 1 or index.count('<section id="preseasonRankings"') != 1:
        raise ValueError('Public rankings layout anchors unavailable')
    index = index.replace('</head>', css + '</head>', 1)
    index = index.replace('</nav>', '<a class="x-nav" href="https://x.com/TheBaseballWest" target="_blank" rel="noopener noreferrer">Follow on X</a></nav>',1)
    index = index.replace('<section id="rankings">','<div class="rankings-layout"><section id="rankings">',1)
    index = index.replace('<section id="preseasonRankings"',sidebar+'</div><section id="preseasonRankings"',1)
    index = index.replace('</body>','<script async src="https://platform.twitter.com/widgets.js" charset="utf-8"></script></body>',1)
    return index

def install(index,d):
    d=sanitize(d)
    team={t['id']:t['score'] for t in d['teams']}
    players={t['id']+':'+p['id']+':'+p['role']:p['score'] for t in d['teams'] for p in t['players'] if p['score'] is not None}
    line='const preseasonTeam='+json.dumps(team,separators=(',',':'))+',preseasonPlayer='+json.dumps(players,separators=(',',':'))+';'
    index,n=re.subn(r'(?m)^const preseasonTeam=\{[^\n]*\},preseasonPlayer=\{[^\n]*\};$',lambda m:line,index)
    if n!=1:raise ValueError('Projection marker missing or ambiguous')
    index,n=re.subn(r'<section id="preseasonRankings" class="preseason">.*?</section>',lambda m:archive(d),index,flags=re.S)
    if n!=1:raise ValueError('Archive marker missing or ambiguous')
    # Keep public-facing labels and score explanations concise. Numerical
    # calculations and current/projected indicators are unchanged.
    index=re.sub(r'<p class="forecast-copy">.*?</p>', '', index, count=1, flags=re.S)
    index=re.sub(r'<p id="seasonCopy">.*?</p>', '<p id="seasonCopy">Rankings are based on past performance and future predictions. Predictions are not actual results.</p>', index, count=1, flags=re.S)
    index=re.sub(r'<span class="muted">Outline = .*?</span>', '', index, count=1, flags=re.S)
    index=re.sub(r'(<section class="box" id="method">).*?(<p class="muted">Team identification artwork:)', r'\1<h2>Sources and acknowledgments</h2>\2', index, count=1, flags=re.S)
    index=index.replace('href="#method">Methodology</a>','href="#method">Sources</a>')
    index=index.replace('View preseason baseline','View preseason rankings')
    index=index.replace('+" · experimental","forecast-label"', ',"forecast-label"')
    index=index.replace(' · projected ratings from prior evidence and qualified 2027 stats.', ' · team and player rankings.')
    return install_social(index)
if __name__=='__main__':
    p=Path('index.html');data=json.loads(Path('preseason-public.json').read_text());p.write_text(install(p.read_text(),data))
