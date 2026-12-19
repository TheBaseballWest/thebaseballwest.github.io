"""Official university schedule parsing only; no rating logic or private dependencies."""
import datetime as dt, re
from collections import Counter
SCHOOLS = {"smc":("Saint Mary's","smcgaels.com"),"usd":("San Diego","usdtoreros.com"),
"scu":("Santa Clara","santaclarabroncos.com"),"por":("Portland","portlandpilots.com"),
"lmu":("LMU","lmulions.com"),"pep":("Pepperdine","pepperdinewaves.com"),
"usf":("San Francisco","usfdons.com"),"pac":("Pacific","pacifictigers.com"),
"sea":("Seattle U","goseattleu.com")}
def clean(s): return " ".join(s.split())

def txt(e): return clean(e.text_content())

def key(s): return re.sub(r"[^a-z0-9]","",s.lower())

def team(s):
    aliases={key(n):k for k,(n,_) in SCHOOLS.items()}
    aliases.update({"loyolamarymount":"lmu","seattleuniversity":"sea","seattle":"sea","saintmaryscollege":"smc"})
    return aliases.get(key(s))

def iso(s,year):
    for fmt in ("%m/%d/%Y","%b %d %Y","%B %d %Y"):
        try:
            d=dt.datetime.strptime(s,fmt).date()
            return d.isoformat() if d.year==year else None
        except ValueError:pass
    return None

def xpath_text(e,x):
    a=e.xpath(x);return txt(a[0]) if a else ""

def schedule(doc,year,k):
    if not re.search(fr"\b{year}\b",doc.xpath("string(//title)")):raise ValueError("wrong schedule year")
    out=[]
    legacy=doc.xpath("//*[contains(concat(' ',normalize-space(@class),' '),' sidearm-schedule-game ')]")
    modern=doc.xpath("//*[@data-test-id='s-game-card-standard__root']")
    for i,e in enumerate(legacy or modern):
        if legacy:
            d=xpath_text(e,".//*[contains(@class,'sidearm-schedule-game-opponent-date')]/span[1]")
            opp=xpath_text(e,".//*[contains(@class,'sidearm-schedule-game-opponent-name')]")
            site="away" if "away-game" in e.get("class","") else "home" if "home-game" in e.get("class","") else "neutral"
        else:
            d=xpath_text(e,".//*[@data-test-id='s-game-card-standard__header-game-date']")
            opp=xpath_text(e,".//*[@data-test-id='s-game-card-standard__header-team-opponent-link']")
            stamp=xpath_text(e,".//*[contains(@class,'s-stamp__text')]").lower()
            site={"at":"away","vs":"home"}.get(stamp,"unknown")
        date=iso(re.sub(r"\s*\(.*","",d)+" "+str(year),year)
        if date and opp:out.append({"team":k,"date":date,"opponent":opp,"site":site,"source_index":i,"source_game_id":e.get("data-game-id")})
    return out

def urls(k):
    root=f'https://{SCHOOLS[k][1]}/sports/baseball/schedule'
    return [root+'/2027',root+'/2027?grid=true']+([root+'/season/2027'] if k in ('sea','lmu') else [])

def explicit_time(s):
    m=re.fullmatch(r'(\d{1,2}):(\d{2})\s*(AM|PM)(?:\s+(?:P[DS]T|M[DS]T|C[DS]T|E[DS]T|PT|MT|CT|ET))?',clean(s),re.I)
    if not m or not 1<=int(m[1])<=12 or not 0<=int(m[2])<=59:return None
    return f'time-{int(m[1])%12+(12 if m[3].upper()=="PM" else 0):02d}{m[2]}'

def grid_schedule(doc,year,k):
    title=doc.xpath('string(//title)')+' '+' '.join(doc.xpath('//h1//text()'))
    if not re.search(fr'\b{year}\b',title) or 'baseball' not in title.lower():raise ValueError('wrong season or sport')
    candidates=[]
    for table in doc.xpath('//table'):
        rows=table.xpath('./thead/tr|./tbody/tr|./tr')
        if not rows:continue
        heads=[txt(x).lower() for x in rows[0].xpath('./th|./td')]
        if not {'date','opponent','at'}<=set(heads):continue
        out=[]
        for r in rows[1:]:
            cells=r.xpath('./th|./td')
            if len(cells)!=len(heads):continue
            v=dict(zip(heads,map(txt,cells)))
            d=re.sub(r'\s*\([^)]*\)\s*$','',v['date'])
            date=None
            for fmt in ('%B %d, %Y','%b %d, %Y','%m/%d/%Y'):
                try:date=dt.datetime.strptime(d,fmt).date()
                except ValueError:continue
                break
            if not date or date.year!=year or not v['opponent']:continue
            name=v['opponent'].strip('* ')
            site={'home':'home','away':'away','neutral':'neutral'}.get(v['at'].lower(),'unknown')
            if name:
                out.append({'team':k,'date':date.isoformat(),'opponent':name,'site':site,'source_game_id':explicit_time(v.get('time',''))})
        if out:candidates.append(out)
    if not candidates:return []
    if any(c!=candidates[0] for c in candidates[1:]):raise ValueError('conflicting grid tables')
    return candidates[0]

def wmt_schedule(doc,year,k):
    if not re.search(fr'\b{year}\b',doc.xpath('string(//title)')) or 'baseball' not in doc.xpath('string(//title)').lower():raise ValueError('wrong WMT season')
    def cls(c):return f"contains(concat(' ',normalize-space(@class),' '),' {c} ')"
    rows=[]
    for e in doc.xpath(f"//main//*[{cls('schedule-event-item')}]"):
        dates=e.xpath(".//time[@data-testid='schedule-event-date']/@datetime")
        names=e.xpath(f".//*[{cls('schedule-default-event__opponent-heading')}]")
        venue=e.xpath(f".//*[{cls('schedule-event-date')}]")
        if len(dates)!=1 or len(names)!=1 or len(venue)!=1:continue
        try:stamp=dt.datetime.fromisoformat(dates[0])
        except ValueError:continue
        if stamp.year!=year or stamp.tzinfo is None:continue
        tokens=venue[0].get('class','').split()
        site=next((v for v in ('home','away','neutral') if 'schedule-event-date--venue-'+v in tokens),'unknown')
        sid=None if 'schedule-event-date--time-tba' in tokens else stamp.strftime('time-%H%M')
        name=txt(names[0])
        if name:rows.append({'team':k,'date':stamp.date().isoformat(),'opponent':name,'site':site,'source_game_id':sid,'official_wcc':bool(e.xpath(".//img[@alt='West Coast Conference' and contains(@class,'schedule-event-item__conference-image')]"))})
    return rows

def sidearm_schedule(doc,year,k):
    rows=schedule(doc,year,k)
    modern=doc.xpath("//*[@data-test-id='s-game-card-standard__root']")
    if not modern:return rows
    for r in rows:
        card=modern[r['source_index']]
        values=card.xpath(".//*[@data-test-id='s-game-card-standard__header-game-time']//*[@aria-label='Event Time']")
        if len(values)==1:
            time=explicit_time(txt(values[0]))
            if time and not r.get('source_game_id'):r['source_game_id']=time
    return rows
