"""Read school schedules without cookies. Missing pages are never cancellations."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import gzip
import json
import re
import urllib.request
import urllib.robotparser
from zoneinfo import ZoneInfo
from lxml import html
from schedule_registry import WCC, SCHOOLS, identify, key, slot, urls
from public_schedule import grid_schedule, sidearm_schedule, wmt_schedule, txt

UA = 'TheBaseballWest/1.0 (+https://thebaseballwest.com/)'
PT = ZoneInfo('America/Los_Angeles')
FLIP = {'home':'away','away':'home','neutral':'neutral'}
STATES = re.compile(r'\b(cancelled|canceled|postponed|ppd|suspended)\b',re.I)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def fetch(url,limit):
    try:
        with urllib.request.build_opener(NoRedirect()).open(
                urllib.request.Request(url,headers={'User-Agent':UA}),timeout=5) as res:
            data=res.read(limit+1)
            if len(data)>limit:raise ValueError('oversized')
            if data.startswith(b'\x1f\x8b'):
                import io
                data=gzip.GzipFile(fileobj=io.BytesIO(data)).read(limit+1)
                if len(data)>limit:raise ValueError('oversized')
            return data.decode('utf-8','replace')
    except urllib.error.HTTPError as exc:
        if exc.code==404 and url.endswith('/robots.txt'):return ''
        raise


def clock(day,text,stamp=None):
    if re.search(r'TBA|TBD|to be announced',text,re.I):return None
    m=re.search(r'\b(\d{1,2})(?::(\d{2}))?\s*([AP])\.?M\.?\s*([PMCE][SD]?T)\b',text.upper())
    if m and 1<=int(m[1])<=12 and int(m[2] or 0)<60:
        zone=m[4]
        tz=(ZoneInfo('America/'+dict(P='Los_Angeles',M='Denver',C='Chicago',E='New_York')[zone[0]])
            if len(zone)==2 else timezone(timedelta(hours=-('ECMP'.index(zone[0])+5)+(zone[1]=='D'))))
        stamp=datetime.fromisoformat(day).replace(hour=int(m[1])%12+12*(m[3]=='P'),minute=int(m[2] or 0),tzinfo=tz)
        # Some sites use "PST" year-round. Do not move a start by an hour.
        if zone[0]=='P' and stamp.astimezone(PT).hour!=stamp.hour:return None
    if stamp and stamp.tzinfo and stamp.hour and stamp.astimezone(PT).date().isoformat()==day:
        return stamp.astimezone(PT).strftime('%H:%M PT')


def parse(doc,code):
    title=doc.xpath('string(//title)')
    if not re.search(r'\b(?:2027|2026-27)\b',title) or 'baseball' not in title.lower():
        return []
    result=[]
    def add(d,n,v,text,stamp=None):
        other=identify(n)
        if not other or v not in FLIP or not ('2027-02-01'<=d<='2027-05-22'):return
        state=STATES.search(text)
        status=('cancelled' if state[0].lower().startswith('cancel') else 'postponed') if state else ''
        result.append((d,other,v,clock(d,text,stamp),status))
    for table in doc.xpath('//table'):
        rows=table.xpath('.//tr')
        if not rows:continue
        cols=[txt(c).lower() for c in rows[0].xpath('./th|./td')]
        for row in rows[1:]:
            cells=row.xpath('./td|./th')
            if len(cells)<2:continue
            fields=dict(zip(cols,map(txt,cells)))
            if {'date','opponent','at'}<=fields.keys():
                label=fields['date'].split('(')[0].strip()
                for fmt in ('%B %d, %Y','%b %d, %Y','%m/%d/%Y'):
                    try:d=datetime.strptime(label,fmt).date().isoformat()
                    except ValueError:continue
                    add(d,fields['opponent'].strip('* '),fields['at'].lower(),' '.join(fields.values()))
                    break
            else:
                dates=cells[0].xpath('.//time/@datetime')
                try:
                    if dates:stamp=datetime.fromisoformat(max(dates,key=len))
                    else:
                        part=cells[0].xpath(".//*[contains(@class,'__day')]")
                        if not part:continue
                        stamp=datetime.strptime(re.sub(r'[., ]','',txt(part[0]))+'2027','%b%d%Y')
                except ValueError:continue
                heading=cells[1].xpath(".//*[contains(@class,'team__heading')]")
                short=cells[1].xpath(".//*[contains(@class,'__opponent-name')]")
                name=txt(heading[0]) if heading else txt(cells[1])
                if short and re.match(r'^(at|vs\.?)',name,re.I):
                    name=('at' if name.startswith('at') else 'vs.')+txt(short[0])
                if not re.match(r'^(at|vs\.?)',name,re.I):
                    names=cells[1].xpath(".//*[@class='schedule-event-default__name']")
                    venue=cells[0].xpath(".//*[contains(@class,'--venue-')]/@class")
                    if names and venue:name=('at' if '--venue-away' in venue[0] else 'vs.')+txt(names[0])
                if not re.match(r'^(at|vs\.?)',name,re.I):continue
                v='away' if name.lower().startswith('at') else 'home'
                if 'neutral' in txt(cells[0]).lower() or row.xpath(".//*[contains(@class,'--venue-neutral')]"):v='neutral'
                n=re.sub(r'^(?:(?:at|vs\.?)\s*)+','',name,flags=re.I)
                add(stamp.date().isoformat(),n,v,' '.join(map(txt,cells)),stamp)
        if result:return result
    for parser in (grid_schedule,sidearm_schedule,wmt_schedule):
        try:rows=parser(doc,2027,code)
        except (ValueError,IndexError,KeyError):continue
        cards=doc.xpath("//*[contains(concat(' ',normalize-space(@class),' '),' sidearm-schedule-game ')]") or doc.xpath("//*[@data-test-id='s-game-card-standard__root']")
        for r in rows:
            i=r.get('source_index',-1)
            text=' '.join(cards[i].itertext()) if 0<=i<len(cards) and parser==sidearm_schedule else ''
            add(r['date'],r['opponent'],r['site'],text)
        if result:return result
    return []


def collect(code):
    rp=urllib.robotparser.RobotFileParser()
    try:rp.parse(fetch('https://'+SCHOOLS[code][1]+'/robots.txt',200000).splitlines())
    except Exception:return code,None,[]
    for url in urls(code):
        if not rp.can_fetch(UA,url):continue
        try:
            doc=html.fromstring(fetch(url,12000000))
            games=parse(doc,code)
            if games:return code,url,games
        except urllib.error.HTTPError as exc:
            if exc.code in (403,429):break
        except Exception:continue
    return code,None,[]


def scan():
    with ThreadPoolExecutor(max_workers=9) as pool:
        return list(pool.map(collect,SCHOOLS))

def reconcile_daily(data,day,observations,cycle=None):
    """Use exact day, school, venue and multiplicity. Never infer a cancellation."""
    rows=data['schedule']
    by_slot=defaultdict(list)
    for r in rows:by_slot[slot(r)].append(r)
    old=data.get('opponent_check',{})
    cycle=cycle or day
    recent=old.get('cycle')==(date.fromisoformat(cycle)-timedelta(days=1)).isoformat()
    prior=set(old.get('pending',[])) if recent else set()
    pages={k:url for k,url,_ in observations if url}
    seen=defaultdict(lambda:defaultdict(list))
    for k,url,games in observations:
        if not url:continue
        if url not in urls(k):raise ValueError('unapproved source')
        for d,other,venue,time,state in games:
            if d<day or k==other:continue
            if k in WCC:seen[k,d,other][k].append((venue,time,state))
            if other in WCC:seen[other,d,k][k].append((FLIP[venue],time,state))
    held=[];changes=[];pending=[];matched=0
    for item in sorted(set(by_slot)|set(seen),key=str):
        team,d,opp=item
        if d<day:continue
        group=by_slot[item]
        if any(r['status']=='final' for r in group):continue
        def flag(reason):
            held.append([team,d,opp,reason])
        if not opp:
            flag('unmapped opponent');continue
        sources=seen[item]
        a,b=sources.get(team,[]),sources.get(opp,[])
        if not b:
            if any(s for _,_,s in a):flag('program status needs second source')
            elif opp in pages:flag('opponent listing absent')
            continue
        if not a and team in pages:flag('program listing absent')
        if a and len(a)!=len(b):
            flag('game count differs');continue
        sites={x[0] for x in a+b}|{x['site'] for x in group}
        if len(sites)!=1 or 'unknown' in sites:
            flag('venue conflict');continue
        site=next(iter(sites))
        if len(b)<len(group) or len(b)>2:
            flag('review game count');continue
        if not group and (opp in WCC or site=='neutral' or any(x['team']==team and x['date']==d for x in rows)):
            flag('date conflict or conference review');continue
        if not group and not a and any(x['team']==team and identify(x['opponent'])==opp and
                abs((date.fromisoformat(x['date'])-date.fromisoformat(d)).days)<=1 for x in rows):
            flag('possible reschedule or series extension');continue
        if len(b)==2:
            if opp in WCC and len(group)!=2:
                flag('conference doubleheader requires date review');continue
            if any(state for v,t,state in a+b):
                flag('doubleheader status needs game ID');continue
            if not all(t for v,t,s in b) or len({x[1] for x in b})!=2:
                flag('doubleheader times unresolved')
                continue
            if a and sorted(x[1] or '' for x in a)!=sorted(x[1] for x in b):
                flag('doubleheader time conflict');continue
            b=sorted(b)
            if len(group)==1 and group[0].get('game_label') not in [x[1] for x in b]:
                flag('doubleheader identity unresolved');continue
            if len(group)==2:
                if not all(r.get('game_label') for r in group):
                    flag('doubleheader identity unresolved');continue
                group=sorted(group,key=lambda x:x['game_label'])
        if a:matched+=len(a)
        signature=sha256(json.dumps([item,b],sort_keys=True).encode()).hexdigest()[:24]
        consistent=signature in prior
        if not a and len(b)>len(group):pending.append(signature)
        if len(b)>len(group) and not a and not consistent:
            flag('new opponent date awaiting repeat');continue
        if len(b)==2 and len(group)==1:
            group=[group[0] if group[0]['game_label']==x[1] else None for x in b]
        for i,(_,label,state) in enumerate(b):
            r=group[i] if i<len(group) else None
            if len(b)==1 and a:
                if a[0][2]!=state:
                    flag('status conflict');continue
                if label and a[0][1] and label!=a[0][1]:
                    flag('time conflict');continue
            if state:
                if not r or not a:
                    flag('status needs second source');continue
                if r.get('verified_status')!=state:
                    r.update(verified_status=state,status=state,status_source=pages[opp])
                    changes.append([team,d,opp,state])
                continue
            if r and r.get('verified_status'):
                flag('possible reinstatement');continue
            if r is None:
                name=SCHOOLS[opp][0]
                op='other:'+key(name)
                rid=sha256(json.dumps([team,d,op,i,'official'],separators=(',',':')).encode()).hexdigest()[:24]
                r=dict(id=rid,team=team,date=d,opponent=name,opponent_key=op,site=site,
                       source=pages[opp],game_label=None,status='scheduled',scope='nonconference',opponent_added=True)
                rows.append(r)
                changes.append([team,d,opp,'added'])
            clock_source=pages[opp]
            if len(b)==1 and a and not label and a[0][1]:
                label=a[0][1]
                clock_source=pages[team]
            if label and r.get('game_label')!=label:
                if r.get('game_label','') and r['game_label'].startswith(label[:5]+' '):continue
                if r.get('game_label') and (not a or not a[0][1] or not b[0][1] or len(b)>1 and not r.get('time_source')):
                    flag('time change needs confirmation');continue
                r.update(game_label=label,time_source=clock_source)
                changes.append([team,d,opp,'time'])
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate schedule ID')
    data['opponent_check']=dict(day=day,cycle=cycle,schools=len(SCHOOLS),parsed=len(pages),
        unavailable=sorted(set(SCHOOLS)-set(pages)),matched=matched,changes=changes,
        pending=sorted(pending),held=held)
    return data['opponent_check']
