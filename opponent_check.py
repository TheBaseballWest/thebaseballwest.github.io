"""Read school schedules without cookies. Missing pages are never cancellations."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import gzip
import json
import re
import urllib.parse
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


# Pacific home venues confirmed from the school schedule rows. Do not
# infer local time for away/neutral dates or an entire missing schedule.
HOST_ONLY={('pep','leh'),('smc','mon'),('smc','uv'),('scu','uv'),
           ('usf','hc'),('pac','hc'),('usd','ucsd')}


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
        label=clock(d,text,stamp)
        # Preserve the existing date-only LMU adapter outside the reviewed
        # Fullerton matchup. Some other LMU rows disagree by five minutes.
        if code=='lmu' and not (other=='csf' and v=='home'):label=None
        # Host wall-clock labels are Pacific for these California/Oregon doubleheaders.
        if (not state and not label and
                ((v=='home' and code in ('pac','usf','smc','por','ucd') and
                  (d in ('2027-02-20','2027-02-27','2027-03-06','2027-03-20') or
                   (code,d) in {('pac','2027-05-15'),('por','2027-04-14'),('usf','2027-05-05')}))
                 or (v=='home' and (code,other) in HOST_ONLY)
                 or (code,other,d)==('scu','ucd','2027-02-20'))):
            local=re.search(r'\b(1[0-2]|[1-9])(?::([0-5]\d))?\s*([ap])\.?m\.?(?!\s*[ECMP][SD]?T\b)',text,re.I)
            if local and not re.search(r'TBA|TBD',text,re.I):
                h=int(local[1])%12+12*(local[3].lower()=='p')
                label=f"{h:02}:{local[2] or '00'} PT"
        result.append((d,other,v,label,status))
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
                        part=cells[0].xpath(".//*[contains(@class,'__day') or contains(@class,'schedule-event-date__label')]")
                        if not part:continue
                        value=txt(part[0])
                        if value.isdigit():
                            month=re.search(r'Jan|Feb|Mar|Apr|May|Jun',txt(cells[0]))
                            if not month:continue
                            value=month[0]+value
                        stamp=datetime.strptime(re.sub(r'[., ]','',value)+'2027','%b%d%Y')
                except ValueError:continue
                heading=cells[1].xpath(".//*[contains(@class,'team__heading')]")
                short=cells[1].xpath(".//*[contains(@class,'__opponent-name')]")
                name=txt(heading[0]) if heading else txt(cells[1])
                if code in ('ark','lmu'):
                    opp=cells[1].xpath(".//*[@class='schedule-default-event__name']")
                    side=cells[0].xpath(".//*[contains(@class,'__venue-type')]")
                    if code=='lmu' and opp:
                        markers=cells[0].xpath(".//*[contains(@class,'--venue-')]/@class")
                        if markers and '--venue-home' in markers[0]:name='vs.'+txt(opp[0])
                        if markers and '--venue-away' in markers[0]:name='at'+txt(opp[0])
                    if opp and side and txt(side[0]) in ('home','away'):
                        name=('vs.' if txt(side[0])=='home' else 'at')+txt(opp[0])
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
                # A date cell can concatenate the day with tip time, e.g. Mar 53:00.
                add(stamp.date().isoformat(),n,v,' '.join(map(txt,cells[1:])),stamp)
        if result:return result
    for parser in (grid_schedule,sidearm_schedule,wmt_schedule):
        try:rows=parser(doc,2027,code)
        except (ValueError,IndexError,KeyError):continue
        cards=doc.xpath("//*[contains(concat(' ',normalize-space(@class),' '),' sidearm-schedule-game ')]") or doc.xpath("//*[@data-test-id='s-game-card-standard__root']")
        for r in rows:
            i=r.get('source_index',-1)
            text=' '.join(cards[i].itertext()) if 0<=i<len(cards) and parser==sidearm_schedule else ''
            name=r['opponent']
            venue=r['site']
            if 0<=i<len(cards) and parser==sidearm_schedule:
                card=cards[i]
                links=card.xpath(".//*[@data-test-id='s-game-card-standard__header-team-opponent-link']/@href")
                if identify(name)=='usd' and any(urllib.parse.urlsplit(link).hostname in ('ucsdtritons.com','www.ucsdtritons.com') for link in links):
                    name='UC San Diego'
                if code=='ore' and venue=='unknown':
                    places=card.xpath(".//*[@data-test-id='s-game-card-facility-and-location__standard-location-details']")
                    place=txt(places[0]) if places else ''
                    if place in ('Eugene, Ore.','Eugene, OR'):venue='home'
                    elif identify(name)=='por' and place in ('Portland, OR','Portland, Ore.'):venue='away'
            add(r['date'],name,venue,text)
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

def review_cards(rows,reviewed):
    notes={tuple(entry[:3]):entry[3] for entry in reviewed}
    return {r['id']:notes[slot(r)] for r in rows if slot(r) in notes}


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
    reviewed=[]
    # These schools have released league-only slates. Reopen automatically
    # when a non-league opponent appears in the current official schedule.
    league={'gon':{'dbu','fres','osu','sdsu','wsu'},
            'nev':{'af','hi','sj','ucd','un','unlv','ut'},
            'sj':{'af','gcu','hi','nev','ucd','un','unlv','ut'}}
    partial={k for k,_,games in observations if k in league and games and
             {x[1] for x in games}<=league[k]}
    # The conference and series host agree on the three games. Portland
    # labels its conflicting Thursday row as league play, not a fourth game.
    league_dates={'2027-04-30','2027-05-01','2027-05-02'}
    series_ok=all(any(x['scope']=='wcc' and x['site']=='home' for x in by_slot['pac',d,'por'])
                  and len(seen['pac',d,'por'].get('pac',[]))==1
                  and seen['pac',d,'por']['pac'][0][0]=='home'
                  for d in league_dates)
    def single(t,day,opp,source,site):
        v=seen[t,day,opp].get(source,[])
        return len(v)==1 and v[0][0]==site and not v[0][2]
    decisions={}
    # Keep the host date only while the reviewed source pattern still holds.
    if (single('lmu','2027-04-05','csf','lmu','home') and
        single('lmu','2027-04-06','bak','lmu','home') and single('lmu','2027-04-06','bak','bak','home') and
        single('lmu','2027-04-06','csf','csf','home')):
        decisions['lmu','csf']=('2027-04-05','2027-04-06')
    if (single('usf','2027-05-05','cal','usf','home') and single('usf','2027-05-04','cal','cal','home')):
        decisions['usf','cal']=('2027-05-05','2027-05-04')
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
        def note(reason):reviewed.append([team,d,opp,reason])
        if not any(x[2] for x in a+b):
            # A single host listing can fill a blank start on a reviewed date.
            # Never use it to add another fixture, change a date or cancel one.
            dates=decisions.get((team,opp))
            host_date=dates and d==dates[0]
            if (not b and len(a)==len(group)==1 and a[0][0]==group[0]['site']=='home'
                    and (host_date or ((team,opp) in HOST_ONLY and opp not in pages))
                    and not group[0].get('verified_status')):
                current=group[0].get('game_label')
                start=a[0][1]
                if start and not current:
                    group[0].update(game_label=start,time_source=pages[team])
                    changes.append([team,d,opp,'time'])
                elif current and current!=start:
                    flag('host time changed or withdrawn')
                if not host_date:
                    note('home schedule only; visiting schedule unavailable')
                    continue
            if series_ok and {team,opp}=={'pac','por'} and (d=='2027-04-29' or d=='2027-05-02'):
                if d=='2027-04-29' and not group and not seen[item].get('pac'):
                    note('outside league series; not a fourth game')
                    continue
                if d=='2027-05-02' and len(group)==1 and not sources.get('por'):
                    note('league and host agree')
                    continue
            dates=decisions.get((team,opp))
            if dates and ((d==dates[0] and a and not b and len(group)==1) or
                          (d==dates[1] and not a and b and not group)):
                note('date disagreement; using host '+dates[0])
                continue
            if opp in partial and len(a)==len(group)==1 and not b and group[0]['site']==a[0][0]:
                note('program confirmed; league-only opponent release')
                continue
            if team=='usd' and (d,opp) in {('2027-02-27','csun'),('2027-02-28','ucr')} and not a and len(b)==len(group)==1 and b[0][0]==group[0]['site']=='home':
                note('USD announced home tournament; opponent confirms date')
                continue
            if (item==('por','2027-05-05','osu') and len(group)==len(a)==len(b)==1
                    and a[0][0]==group[0]['site']=='home' and b[0][0]=='away'):
                note('both list Hillsboro; Portland designated home on its schedule')
                continue
        if not b:
            # The league game has two team views. Only mirror a reviewed
            # start when the listing belongs to this opponent and venue.
            if (opp=='sea' and opp not in pages and len(a)==len(group)==1 and not a[0][2]
                    and group[0].get('scope')=='wcc' and a[0][0]==group[0]['site']
                    and not group[0].get('verified_status')):
                reciprocal=by_slot.get((opp,d,team),[])
                if len(reciprocal)==1:
                    source=reciprocal[0]
                    label=source.get('game_label')
                    if (label and source.get('time_source') in urls(team)
                            and source.get('scope')=='wcc' and source['site']==FLIP[a[0][0]]
                            and source['status']=='scheduled' and group[0]['status']=='scheduled'):
                        if (a[0][1] and a[0][1]!=label) or group[0].get('game_label') not in (None,label):
                            flag('reciprocal time differs')
                        elif not group[0].get('game_label'):
                            group[0].update(game_label=label,time_source=source['time_source'])
                            changes.append([team,d,opp,'reciprocal time'])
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
            if len(a)==len(group)==2:
                existing=sorted((r.get('game_label') or '')[:5] for r in group)
                supplied=[sorted(t[:5] for _,t,_ in games if t) for games in (a,b)]
                if len(set(existing))==2 and existing in supplied and all(not times or times==existing for times in supplied):
                    matched+=2
                    note('two dated games on both schedules; distinct source times preserved')
                    continue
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
                    # These reviewed host/visitor pairs disagree. Do not generalize
                    # the host preference to a cancellation or a new time discrepancy.
                    pairs={('pep','2027-02-26','fres'):('13:30 PT','13:35 PT'),
                           ('pep','2027-02-27','fres'):('13:00 PT','13:05 PT'),
                           ('pep','2027-02-28','fres'):('13:00 PT','13:05 PT'),
                           ('pep','2027-03-01','fres'):('13:30 PT','13:35 PT'),
                           ('pac','2027-05-15','cal'):('17:00 PT','15:00 PT'),
                           ('por','2027-04-14','wsu'):('18:00 PT','18:05 PT')}
                    if state or site!='home' or pairs.get(item)!=(a[0][1],label):
                        flag('time conflict');continue
                    note('time disagreement; using host '+a[0][1]+'; visitor '+label)
                    label=None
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
        pending=sorted(pending),held=held,reviewed=reviewed,review_cards=review_cards(rows,reviewed),partial=sorted(partial))
    return data['opponent_check']
