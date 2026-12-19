"""Verified public boxscore facts; no model scores or personal data."""
import datetime as dt, hashlib, json, re, urllib.request, urllib.robotparser
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from lxml import html
from public_schedule import SCHOOLS, team
from zoneinfo import ZoneInfo
def clean(s): return " ".join(s.split())

def txt(e): return clean(e.text_content())

def key(s): return re.sub(r"[^a-z0-9]","",s.lower())

def outs(s):
    m=re.fullmatch(r"(\d+)(?:\.([012]))?",str(s))
    return int(m[1])*3+int(m[2] or 0) if m else None

def table_rows(t):
    rows=t.xpath("./thead/tr|./tbody/tr|./tr")
    if not rows:return [],[]
    headers=[txt(n).upper() for n in rows[0].xpath("./th|./td")]
    return headers,[(dict(zip(headers,[txt(n) for n in r.xpath("./th|./td")])),r) for r in rows[1:] if len(r.xpath("./th|./td"))==len(headers)]

def game_id(url):
    u=urlparse(url)
    if u.scheme!="https" or u.hostname!="wccsports.com" or u.path.lower()!="/boxscore.aspx":raise ValueError("unsupported boxscore URL")
    q=parse_qs(u.query); ids=q.get("id",[])
    if len(ids)!=1 or not ids[0] or q.get("path",["baseball"])!=["baseball"]:raise ValueError("missing or ambiguous game identifier")
    return hashlib.sha256(ids[0].encode()).hexdigest()[:32]

def box_team(name):
    n=re.sub(r"\s*\(CA\)\s*$","",name,flags=re.I)
    return team(n)

def number(s):
    if s is None or not re.fullmatch(r"\d+",s):return None
    return int(s)

def caption_score(raw):
    m=re.fullmatch(r"(.+?)\s+(\d+)",raw)
    return (m[1],int(m[2])) if m else (None,None)

def parse_box(doc,observations):
    year=int(observations[0]["date"][:4]); date=observations[0]["date"]
    if any(g["date"]!=date for g in observations):raise ValueError("source identifier has conflicting dates")
    title=doc.xpath("string(//title)")
    m=re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b",title)
    if not m or dt.date(int(m[3]),int(m[1]),int(m[2])).isoformat()!=date:raise ValueError("boxscore date mismatch")
    bat={}; pitch={}; score={}
    for t in doc.xpath("//table"):
        h,rows=table_rows(t); cap=clean(t.xpath("string(caption)"))
        if {"PLAYER","AB","R","H","RBI","BB","SO"}<=set(h) and "IP" not in h:
            name,runs=caption_score(cap)
            if not name:continue
            k=box_team(name) or "opponent:"+key(name)
            if k in bat:raise ValueError("duplicate batting table")
            pp=[]
            for r,_ in rows:
                name=clean(r.get("PLAYER","")); position=r.get("POSITION","")
                if position and name.lower().startswith(position.lower()+" "):name=name[len(position)+1:]
                if not name or name.lower() in {"totals","total","team"}:continue
                stats={x:number(r.get(x)) for x in ("AB","R","H","RBI","BB","SO","LOB")}
                if any(stats[x] is None for x in ("AB","R","H","RBI","BB","SO")) or stats["H"]>stats["AB"]:raise ValueError("invalid batting row")
                pp.append({"name":name,"position":position,"stats":stats})
            if not pp or sum(p["stats"]["R"] for p in pp)!=runs:raise ValueError("batting runs do not reconcile")
            bat[k]=pp;score[k]=runs
        elif {"PLAYER","IP","H","ER","BB","SO"}<=set(h):
            name=re.sub(r"\s*-\s*Pitching Stats$","",cap,flags=re.I)
            k=box_team(name) or "opponent:"+key(name)
            if k in pitch:raise ValueError("duplicate pitching table")
            pp=[]
            for r,_ in rows:
                name=re.sub(r"\s*\([WLS],?\s*[^)]*\)$","",clean(r.get("PLAYER","")))
                if not name or name.lower() in {"totals","total","team"}:continue
                stats={x:number(r.get(x)) for x in ("H","R","ER","BB","SO","WP","BK","HBP","IBB","AB","BF","FO","GO","NP")}
                stats["outs"]=outs(r.get("IP"))
                if stats["outs"] is None or any(stats[x] is None for x in ("H","R","ER","BB","SO")) or stats["ER"]>stats["R"]:raise ValueError("invalid pitching row")
                pp.append({"name":name,"stats":stats})
            if pp:pitch[k]=pp
    if len(bat)!=2 or set(bat)!=set(pitch):raise ValueError("unsupported or incomplete batting/pitching tables")
    for k,runs in score.items():
        other=next(s for s in score if s!=k)
        if sum(p["stats"]["R"] for p in pitch[k])!=score[other]:raise ValueError("pitching runs do not reconcile")
        if sum(p["stats"]["H"] for p in pitch[k])!=sum(p["stats"]["H"] for p in bat[other]):raise ValueError("hits do not reconcile")
        for role in (bat,pitch):
            names=[key(p["name"]) for p in role[k]]
            if len(set(names))!=len(names):raise ValueError("ambiguous duplicate player name")
    for g in observations:
        k=g["team"]
        if k not in score or score[k]!=g["runs"] or next(v for t,v in score.items() if t!=k)!=g["allowed"]:raise ValueError("boxscore disagrees with conference results")
    return {"season":year,"date":date,"score":score,"batting":bat,"pitching":pitch,
            "source":observations[0]["boxscore"],"game_id":game_id(observations[0]["boxscore"])}
SCHEMA='baseball-west-player-facts-v1'
def person_key(s):
    if s.count(',')==1:
        last,first=map(str.strip,s.split(','));s=first+' '+last
    return key(s)
UA='TheBaseballWest/1.0 (+https://thebaseballwest.com/; independent baseball statistics)'
FIELDS={'batting':('AB','H','R','RBI','BB','SO'),'pitching':('outs','H','R','ER','BB','SO')}
def fingerprint(rows):
    return hashlib.sha256(json.dumps(sorted(rows,key=lambda r:r['team']),sort_keys=True).encode()).hexdigest()
def fetch(url,robots):
    game_id(url)
    if not robots.can_fetch(UA,url):raise ValueError('robots denies boxscore')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=8) as r:
        if game_id(r.geturl())!=game_id(url):raise ValueError('unexpected redirect')
        body=r.read(8_000_001)
        if len(body)>8_000_000:raise ValueError('response too large')
        return html.fromstring(body)
def collect(data,rosters,previous,today,loader,limit=12):
    groups={}
    for row in data['results']:
        if row['date']>today:continue
        groups.setdefault(row['id'],[]).append(row)
    # Store only exact official facts. Rebuild roster linking on every run.
    boxes={}
    for ident,entry in previous.get('boxes',{}).items():
        if ident in groups and entry['fingerprint']==fingerprint(groups[ident]):boxes[ident]=entry
    last=previous.get('attempted_on',{});attempted_on={g:v for g,v in last.items() if g in groups}
    recent=(dt.date.fromisoformat(today)-dt.timedelta(days=3)).isoformat()
    pending=sorted(groups,key=lambda g:(g in boxes,last.get(g,''),groups[g][0]['date'],g))
    attempts=0;errors=0
    for ident in pending:
        rows=groups[ident]
        if ident in boxes and (rows[0]['date']<recent or last.get(ident)==today):continue
        if attempts>=limit:break
        attempts+=1;attempted_on[ident]=today
        try:
            if len({r['source'] for r in rows})!=1:raise ValueError('conflicting source')
            url=rows[0]['source'];game_id(url)
            g=parse_box(loader(url),[{**r,'boxscore':url} for r in rows])
            # Never expose unmatched player names or opponents' player data.
            facts={}
            for r in rows:
                k=r['team'];facts[k]={role:[{'name':p['name'],'stats':{f:p['stats'][f] for f in FIELDS[role]}} for p in g[role][k]] for role in FIELDS}
            boxes[ident]={'fingerprint':fingerprint(rows),'date':g['date'],'source':url,'facts':facts}
        except Exception as e:
            errors+=1;print('Box held:',ident,str(e)[:120])
    by={}
    for t in rosters['teams']:
        for p in t['players']:
            by.setdefault((t['team'],person_key(p['name'])),[]).append(p['id'])
    players={}; coverage={k:{'finals':0,'boxes':0,'unlinked_rows':0} for k in SCHOOLS}
    for ident,rows in groups.items():
        for r in rows:
            k=r['team'];coverage[k]['finals']+=1
            box=boxes.get(ident)
            if not box:continue
            coverage[k]['boxes']+=1
            for role,pp in box['facts'][k].items():
                for p in pp:
                    ids=by.get((k,person_key(p['name'])),[])
                    if len(ids)!=1:coverage[k]['unlinked_rows']+=1;continue
                    player=players.setdefault(k+':'+ids[0],{})
                    series=player.setdefault(role,[])
                    series.append({'id':ident,'date':box['date'],'scope':r['scope'],'source':box['source'],'stats':p['stats']})
    for player in players.values():
        for role,series in player.items():series.sort(key=lambda row:(row['date'],row['id']))
    return {'schema':SCHEMA,'season':2027,'as_of':today,'coverage':coverage,'players':players,'boxes':boxes,'attempted_on':attempted_on,'attempted':attempts,'errors':errors}
def main():
    data=json.loads(Path('public-all-games.json').read_text());rosters=json.loads(Path('public-rosters.json').read_text())
    p=Path('player-box-cache.json');prev=json.loads(p.read_text()) if p.exists() else {}
    today=dt.datetime.now(ZoneInfo('America/Los_Angeles')).date().isoformat()
    robots=urllib.robotparser.RobotFileParser()
    if data['results']:
        try:
            url='https://wccsports.com/robots.txt'
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=8) as r:
                if r.geturl()!=url:raise ValueError('unexpected robots redirect')
                robots.parse(r.read(200000).decode().splitlines())
        except Exception:robots.disallow_all=True
    report=collect(data,rosters,prev,today,lambda u:fetch(u,robots))
    # Keep raw cache out of the Pages artifact.
    p.write_text(json.dumps({'boxes':report.pop('boxes'),'attempted_on':report.pop('attempted_on')},sort_keys=True,separators=(',',':'))+'\n')
    Path('public-player-facts.json').write_text(json.dumps(report,sort_keys=True,separators=(',',':'))+'\n')
    print('Verified player facts:',len(report['players']),'coverage:',report['coverage'])
if __name__=='__main__':main()
