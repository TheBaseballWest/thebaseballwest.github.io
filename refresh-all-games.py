"""Public facts only: preserve verified schedules and accumulate official finals."""
import datetime as dt, hashlib, json, re, urllib.request, urllib.parse, urllib.robotparser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo
from lxml import html
from public_schedule import SCHOOLS, team, key, urls, wmt_schedule, grid_schedule, sidearm_schedule
UA='TheBaseballWest/1.0 (+https://thebaseballwest.com/; independent baseball statistics)'
SCHEMA='baseball-west-all-games-v1'
def opkey(name):
    n=re.sub(r'\s*\(DH\)\s*$','',name,flags=re.I).strip('* ')
    n=re.sub(r'^(?:at|vs\.?)\s+','',n,flags=re.I)
    return team(n) or 'other:'+key(n)
def digest(parts):return hashlib.sha256(json.dumps(parts,separators=(',',':')).encode()).hexdigest()[:24]
def named(n):
    return isinstance(n,str) and 0<len(n)<=100 and not re.search(r'[<>\x00-\x1f]',n) and not re.fullmatch(r'(?:west coast conference|wcc|ncaa)(?: baseball)? (?:tournament|championship|regional|super regional)s?|play-in day|first round|second round|quarterfinals?|semifinals?|championship day|tbd|tba',n,re.I)
def extract(page):
    i=page.index('const data=')+len('const data=')
    d,n=json.JSONDecoder().raw_decode(page[i:])
    if d['schema']!=SCHEMA or d['season']!=2027:raise ValueError('wrong baseline')
    return d,i,i+n
def fetch(url,k):
    host=SCHOOLS[k][1]
    def read(u,limit):
        with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=12) as r:
            end=urllib.parse.urlsplit(r.geturl())
            if end.scheme!='https' or end.hostname!=host:raise ValueError('unexpected redirect')
            b=r.read(limit+1)
            if len(b)>limit:raise ValueError('too large')
            return b
    rp=urllib.robotparser.RobotFileParser();rp.parse(read('https://'+host+'/robots.txt',200000).decode().splitlines())
    if not rp.can_fetch(UA,url):raise ValueError('robots denies')
    doc=html.fromstring(read(url,12_000_000))
    if 'baseball' not in doc.xpath('string(//title)').lower():raise ValueError('wrong sport')
    return wmt_schedule(doc,2027,k) or grid_schedule(doc,2027,k) or sidearm_schedule(doc,2027,k)
def classify(k,o,d,conf,series):
    if (d,frozenset((k,o))) in conf:return 'wcc'
    if any({k,o}=={s['away'],s['home']} and s['start']<=d<=s['end'] for s in series):return 'unclassified'
    return 'nonconference'
def reconcile(k,old,new,url,conf,series,today):
    groups=defaultdict(list)
    for r in new:
        n=r['opponent'].strip('* ')
        if not named(n):continue
        o=opkey(n);d=r['date']
        if o==k or o=='other:' or dt.date.fromisoformat(d).year!=2027:continue
        if (k,d,o)==('por','2027-04-29','pac') and all(
                ('2027-'+md,frozenset(('por','pac'))) in conf for md in ('04-30','05-01','05-02')):
            continue # reviewed alternative league date
        scope=classify(k,o,d,conf,series)
        if scope=='wcc':continue
        if scope=='unclassified' or r.get('official_wcc'):raise ValueError('conference date requires review')
        groups[d,o].append(r)
    rows=[]
    for (d,o),rr in groups.items():
        ids=[r.get('source_game_id') for r in rr]
        if len(rr)>1 and (not all(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',x) for x in ids) or len(set(ids))!=len(ids)):raise ValueError('ambiguous doubleheader')
        for r,sid in zip(rr,ids):
            label=sid[5:7]+':'+sid[7:]+' (source-listed time)' if len(rr)>1 and sid and re.fullmatch(r'time-[0-2][0-9][0-5][0-9]',sid) else None
            rows.append({'id':digest([k,d,o,sid if len(rr)>1 else '']),'team':k,'date':d,'opponent':re.sub(r'\s*\(DH\)\s*$','',r['opponent'],flags=re.I).strip('* '),'opponent_key':o,'site':r['site'],'scope':'nonconference','source':url,'game_label':label,'status':'scheduled' if d>=today else 'past schedule; check results'})
    def counts(x):return Counter((r['date'],r['opponent_key']) for r in x)
    # Check completeness against the school's own rows. Retain reviewed opponent-only games.
    if len(rows)>=20 and k in ('usd','sea'):
        combined=list(rows)
        reviewed_opponents(combined,today)
        rows=[x for x in combined if x['team']==k]
    if len(rows)<20 or counts(old)-counts(rows):raise ValueError('incomplete or changed schedule; previous verified dates retained')
    for a in old:
        matches=[r for r in rows if (r['date'],r['opponent_key'])==(a['date'],a['opponent_key'])]
        if a['site']!='unknown' and not any(b['site']==a['site'] for b in matches):raise ValueError('venue change needs review')
    # Keep stable IDs for unchanged entries including source-listed doubleheaders.
    # A time is mutable. Preserve the single game's ID and keep DH slots distinct.
    identity=lambda r:(r['date'],r['opponent_key'],r['game_label'])
    old_counts=Counter(map(identity,old));new_counts=Counter(map(identity,rows));old_ids=Counter(r['id'] for r in old)
    old_keys={identity(r):r['id'] for r in old if old_counts[identity(r)]==1 and old_ids[r['id']]==1}
    for r in rows:
        if new_counts[identity(r)]==1:r['id']=old_keys.get(identity(r),r['id'])
    for row in rows:
        matches=[a for a in old if (a['date'],a['opponent_key'])==(row['date'],row['opponent_key'])]
        if len(matches)==1 and counts(rows)[row['date'],row['opponent_key']]==1:
            row['id']=matches[0]['id']
        prior=next((a for a in matches if a['id']==row['id']),None)
        if prior:
            for field in ('verified_status','status_source','time_source','opponent_added'):
                if field in prior:row[field]=prior[field]
            if prior.get('time_source') or not row.get('game_label'):row['game_label']=prior['game_label']
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate schedule IDs')
    return rows
# Reviewed official data, retained when a refresh omits game times.
REVIEWED_DOUBLEHEADERS = {
    ("scu","2027-02-20","other:ucdavis"): [{"id":"7cde5b173c4da82de60f2c34","game_label":"13:00 (source-listed time)"},{"id":"c35ca1b86124f12ba9231413","game_label":"16:30 (source-listed time)"}],
    ("pac","2027-03-06","other:ucriverside"): [{"id":"d1a5b46cec240ffbf254d1eb","game_label":"13:00 (source-listed time)"},{"id":"cde601abb72de1e9620addbe","game_label":"17:00 (source-listed time)"}],
    ("por","2027-03-20","other:utahtech"): [{"id":"a00a976ef1d11610091a5ce2","game_label":"13:00 (source-listed time)"},{"id":"5aa884403ef2283efa10f302","game_label":"16:00 (source-listed time)"}],
}
WASHINGTON_SCHEDULE_SOURCE='https://gohuskies.com/sports/baseball/schedule/2027'
# Opponent schedule times reviewed December 29, 2026. Penn State lists Eastern time.
SEA_TIMES={
  "2027-02-19": [
    "other:fresnostate",
    "away",
    "18:05",
    "https://gobulldogs.com/sports/baseball/schedule"
  ],
  "2027-02-20": [
    "other:fresnostate",
    "away",
    "15:05",
    "https://gobulldogs.com/sports/baseball/schedule"
  ],
  "2027-02-21": [
    "other:fresnostate",
    "away",
    "13:05",
    "https://gobulldogs.com/sports/baseball/schedule"
  ],
  "2027-03-04": [
    "other:sacramentostate",
    "away",
    "18:00",
    "https://hornetsports.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-05": [
    "other:sacramentostate",
    "away",
    "18:00",
    "https://hornetsports.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-06": [
    "other:sacramentostate",
    "away",
    "14:00",
    "https://hornetsports.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-07": [
    "other:sacramentostate",
    "away",
    "13:00",
    "https://hornetsports.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-09": [
    "other:pennstate",
    "home",
    "14:00",
    "https://gopsusports.com/sports/baseball/schedule"
  ],
  "2027-03-10": [
    "other:pennstate",
    "home",
    "14:00",
    "https://gopsusports.com/sports/baseball/schedule"
  ],
  "2027-03-25": [
    "pep",
    "away",
    "15:00",
    "https://pepperdinewaves.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-26": [
    "pep",
    "away",
    "15:00",
    "https://pepperdinewaves.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-27": [
    "pep",
    "away",
    "12:00",
    "https://pepperdinewaves.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-03-30": [
    "other:washingtonstate",
    "away",
    "16:00",
    "https://wsucougars.com/sports/baseball/schedule"
  ],
  "2027-03-31": [
    "other:washingtonstate",
    "away",
    "14:00",
    "https://wsucougars.com/sports/baseball/schedule"
  ],
  "2027-04-02": [
    "smc",
    "home",
    "15:00",
    "https://smcgaels.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-04-03": [
    "smc",
    "home",
    "14:00",
    "https://smcgaels.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-04-04": [
    "smc",
    "home",
    "13:00",
    "https://smcgaels.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-04-13": [
    "other:washington",
    "home",
    "16:00",
    "https://gohuskies.com/sports/baseball/schedule/2027"
  ],
  "2027-04-16": [
    "por",
    "away",
    "18:00",
    "https://portlandpilots.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-04-17": [
    "por",
    "away",
    "15:00",
    "https://portlandpilots.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-04-18": [
    "por",
    "away",
    "12:00",
    "https://portlandpilots.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-04-27": [
    "other:washington",
    "home",
    "16:00",
    "https://gohuskies.com/sports/baseball/schedule/2027"
  ],
  "2027-04-30": [
    "lmu",
    "away",
    "18:00",
    "https://lmulions.com/sports/baseball/schedule/season/2027"
  ],
  "2027-05-01": [
    "lmu",
    "away",
    "15:00",
    "https://lmulions.com/sports/baseball/schedule/season/2027"
  ],
  "2027-05-02": [
    "lmu",
    "away",
    "12:00",
    "https://lmulions.com/sports/baseball/schedule/season/2027"
  ],
  "2027-05-03": [
    "other:ucriverside",
    "away",
    "11:00",
    "https://gohighlanders.com/sports/baseball/schedule/2027"
  ],
  "2027-05-07": [
    "usf",
    "home",
    "15:00",
    "https://usfdons.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-05-08": [
    "usf",
    "home",
    "14:00",
    "https://usfdons.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-05-09": [
    "usf",
    "home",
    "12:00",
    "https://usfdons.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-05-14": [
    "scu",
    "away",
    "18:05",
    "https://santaclarabroncos.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-05-15": [
    "scu",
    "away",
    "13:05",
    "https://santaclarabroncos.com/sports/baseball/schedule/2027?grid=true"
  ],
  "2027-05-16": [
    "scu",
    "away",
    "12:05",
    "https://santaclarabroncos.com/sports/baseball/schedule/2027?grid=true"
  ]
}
def apply_seattle_times(rows):
    for r in rows:
        entry=SEA_TIMES.get(r['date'])
        if not entry or r['team']!='sea' or [r['opponent_key'],r['site']]!=entry[:2]:continue
        if sum(x['date']==r['date'] and x['team']=='sea' for x in rows)!=1:continue
        if r.get('game_label'):continue
        r.update(game_label=entry[2]+' PT',time_source=entry[3])

# Dated opponent listings, checked December 29. Times converted from Phoenix to Pacific.
# The printable UNM schedule explicitly identifies Saturday as the doubleheader.
UNM_DH='https://golobos.com/documents/16facfd0-b8c9-4376-ae60-5ab23bba4692.pdf'
OPPONENT_DATES = (
    ('sea','Arizona State','away','https://thesundevils.com/sports/baseball/schedule',
     [('03-12','17:30 PT'),('03-13','12:00 PT'),('03-14','13:00 PT'),('03-15','13:00 PT')]),
    ('sea','New Mexico','home','https://golobos.com/sports/baseball/schedule',
     [('03-19',None),('03-20',None)]),
    ('usd','CSUN','home','https://gomatadors.com/sports/baseball/schedule/2027?grid=true',
     [('02-27','17:00 PT')]),
    ('usd','UC Riverside','home','https://gohighlanders.com/sports/baseball/schedule/2027?grid=true',
     [('02-28',None)]),
)

def reviewed_opponents(rows,day):
    _reviewed_dates(rows,day)
    games=[r for r in rows if r['team']=='sea' and r['date']=='2027-03-20']
    if len(games)>2 or any(r['opponent']!='New Mexico' and r['opponent_key']!='other:newmexico' or r['site']!='home' for r in games):
        raise ValueError('Seattle doubleheader conflict')
    if len(games)==1 and day<='2027-03-20' and games[0]['status']=='scheduled':
        first=games[0]
        if first.get('game_label')=='Game 2':raise ValueError('Seattle game one missing')
        if not first.get('game_label'):first.update(game_label='Game 1',source=UNM_DH)
        rows.append(dict(id=digest(['sea','2027-03-20',first['opponent_key'],'DH2'])[:24],
            team='sea',date='2027-03-20',opponent='New Mexico',opponent_key=first['opponent_key'],
            site='home',source=UNM_DH,game_label='Game 2',scope='nonconference',status='scheduled'))

def _reviewed_dates(rows,day):
    for team,name,site,url,slots in OPPONENT_DATES:
        op=opkey(name)
        for md,label in slots:
            date='2027-'+md
            same=[x for x in rows if x['team']==team and x['date']==date]
            if same:
                # Preserve school IDs, final states and every explicitly distinguished game.
                matches=[x for x in same if x['opponent_key']==op and x['site']==site]
                if not matches:raise ValueError('opponent schedule conflict: '+team+' '+date)
                if len(same)==1 and label and not matches[0].get('game_label'):
                    matches[0].update(game_label=label,time_source=url)
                continue
            rows.append(dict(id=digest([team,date,op,''])[:24],team=team,date=date,opponent=name,
                             opponent_key=op,site=site,source=url,game_label=label,scope='nonconference',
                             status='scheduled' if date>=day else 'past schedule; check results'))

def retain_reviewed_schedule(d):
    rows=d['schedule']
    sea=next(t for t in d['teams'] if t['team']=='sea')
    if not sea.get('schedule_source_verified'):
        for date in ('2027-04-13','2027-04-27'):
            if not any(r['team']=='sea' and r['date']==date and r['opponent_key']=='other:washington' for r in rows):
                rows.append({'id':digest(['sea',date,'other:washington','']),'team':'sea','date':date,'opponent':'Washington',
                    'opponent_key':'other:washington','site':'home','scope':'nonconference','source':WASHINGTON_SCHEDULE_SOURCE,
                    'game_label':'16:00 (source-listed time)','status':'scheduled'})
    if not sea.get("schedule_source_verified"):apply_seattle_times(rows)
    reviewed_opponents(rows,d['as_of'])
    for key,entries in REVIEWED_DOUBLEHEADERS.items():
        found=[r for r in rows if (r['team'],r['date'],r['opponent_key'])==key]
        if not found:continue
        if len(found)!=len(entries):raise ValueError('reviewed doubleheader count changed')
        expected={e['game_label'] for e in entries}
        labels=[r['game_label'] for r in found if r.get('game_label')]
        if any(l not in expected for l in labels) or len(labels)!=len(set(labels)):
            raise ValueError('reviewed doubleheader time changed')
        unused=[e for e in entries if e['game_label'] not in labels]
        for r in found:
            entry=next((e for e in entries if e['game_label']==r.get('game_label')),None)
            if entry is None:entry=unused.pop(0)
            r.update(entry)
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate schedule IDs; publication held')

def sync_conference(d,g,series):
    conf={}
    for r in d['schedule']:
        if r['scope']!='wcc' or r['site']!='away':continue
        a,h,date=r['team'],r['opponent_key'],r['date']
        if not any(s['away']==a and s['home']==h and s['start']<=date<=s['end'] for s in series):raise ValueError('conference date outside official series')
        if not any(x['team']==h and x['opponent_key']==a and x['date']==date and x['site']=='home' and x['scope']=='wcc' for x in d['schedule']):raise ValueError('missing reciprocal date')
        conf[date,a,h]={'away':a,'home':h,'date':date}
    if len(conf)!=108 or any(sum(x['team']==k and x['scope']=='wcc' for x in d['schedule'])!=24 for k in SCHOOLS):raise ValueError('incomplete verified conference schedule')
    g['confirmed_conference_dates']=list(v for _,v in sorted(conf.items()))
    g['schedule_as_of']=d['as_of']
    return {(d,frozenset((a,h))) for d,a,h in conf}
def merge_finals(old,raw,conf,series):
    result={(x['team'],x['id']):x for x in old}
    for g in raw:
        a,b=g['score']
        for x,y in ((a,b),(b,a)):
            k=team(x['team'])
            if not k:continue
            o=opkey(y['team']);d=g['date']
            f={'id':g['id'],'team':k,'date':d,'opponent':y['team'],'scope':classify(k,o,d,conf,series),'runs':x['runs'],'allowed':y['runs'],'source':g['source']}
            result[k,g['id']]=f
    return sorted(result.values(),key=lambda x:(x['date'],x['team'],x['id']))
def summarize(d,today):
    cnt=Counter((r['team'],r['date'],opkey(r['opponent'])) for r in d['results'])
    sc=Counter((r['team'],r['date'],r['opponent_key']) for r in d['schedule'])
    for r in d['schedule']:
        k=(r['team'],r['date'],r['opponent_key'])
        if cnt[k] and cnt[k]==sc[k]:
            r.pop('verified_status',None)
            r.pop('status_source',None)
            r['status']='final'
        else:r['status']=r.get('verified_status') or ('scheduled' if r['date']>=today else 'past schedule; check results')
    def rec(rows):return {'games':len(rows),'wins':sum(r['runs']>r['allowed'] for r in rows),'losses':sum(r['runs']<r['allowed'] for r in rows),'ties':sum(r['runs']==r['allowed'] for r in rows)}
    for t in d['teams']:
        rows=[r for r in d['schedule'] if r['team']==t['team']]
        finals=[r for r in d['results'] if r['team']==t['team']]
        t.update(scheduled_entries=len(rows),nonconference_entries=sum(r['scope']=='nonconference' for r in rows),wcc_entries=sum(r['scope']=='wcc' for r in rows),unclassified_entries=sum(r['scope']=='unclassified' for r in rows),overall=rec(finals),wcc=rec([r for r in finals if r['scope']=='wcc']),unclassified_finals=sum(r['scope']=='unclassified' for r in finals))
def main():
    p=Path('all-games.html');page=p.read_text();d,i,j=extract(page)
    gpath=Path('public-games.json');g=json.loads(gpath.read_text())
    series=json.loads(Path('public-feed.json').read_text())['conference_series']
    today=dt.datetime.now(ZoneInfo('America/Los_Angeles')).date().isoformat()
    retain_reviewed_schedule(d)
    conf=sync_conference(d,g,series)
    if '2026-12-01'<=today<='2027-07-01':
        def run(t):
            k=t['team'];old=[r for r in d['schedule'] if r['team']==k and r['scope']!='wcc']
            url=next((r['source'] for r in old if urllib.parse.urlsplit(r['source']).hostname==SCHOOLS[k][1]),urls(k)[0])
            try:return k,reconcile(k,old,fetch(url,k),url,conf,series,today),None
            except Exception as e:return k,old,str(e)[:160]
        with ThreadPoolExecutor(max_workers=9) as pool:
            for k,rows,error in pool.map(run,d['teams']):
                t=next(t for t in d['teams'] if t['team']==k)
                if error:print(k,'held:',error);t['refresh_status']='Retained previous verified schedule; latest check incomplete'
                else:
                    d['schedule']=[r for r in d['schedule'] if r['team']!=k or r['scope']=='wcc']+rows
                    t['schedule_source_verified']=True;t['schedule_checked_as_of']=today;t['refresh_status']='Official schedule verified'
        f=Path('.verified-season-results.json')
        if f.exists():d['results']=merge_finals(d['results'],json.loads(f.read_text()),conf,series)
        else:d['results']=merge_finals(d['results'],g['recent_results'],conf,series)
        d['as_of']=today
    retain_reviewed_schedule(d)
    summarize(d,today)
    # First UTC run precedes private research. Baseball dates remain Pacific.
    cycle=dt.datetime.now(dt.timezone.utc).date().isoformat()
    if '2026-12-29'<=today<='2027-05-22' and d.get('opponent_check',{}).get('cycle')!=cycle:
        from opponent_check import reconcile_daily, scan
        report=reconcile_daily(d,today,scan(),cycle)
        print('Opponent check:',json.dumps(report,sort_keys=True))
        if report['held'] or report['unavailable']:
            print('::warning::Opponent schedule exceptions retained for review. See Opponent check.')
        if report['parsed']==0:raise ValueError('No official schedules available')
        summarize(d,today)
    d['schedule'].sort(key=lambda r:(r['date'],r['team'],r['game_label'] or '',r['id']))
    new=page[:i]+json.dumps(d,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')+page[j:]
    p.write_text(new);Path('public-all-games.json').write_text(json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n');gpath.write_text(json.dumps(g,indent=2,ensure_ascii=False)+'\n')
    print('Verified conference dates:',len(conf),'schedule entries:',len(d['schedule']),'season result entries:',len(d['results']))
if __name__=='__main__':main()
