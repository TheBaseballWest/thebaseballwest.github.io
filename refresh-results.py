"""Public-only official results refresh. No private repo access, no credentials or forecasts."""
import datetime as dt, hashlib, json, re, urllib.parse, urllib.request, urllib.robotparser
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import defaultdict
from lxml import html
URL="https://wccsports.com/stats.aspx?path=baseball&year=2027"
UA="TheBaseballWest/1.0 (+https://thebaseballwest.com/; independent baseball statistics)"
SCHOOLS={"smc":"Saint Mary's","usd":"San Diego","scu":"Santa Clara","por":"Portland","lmu":"Loyola Marymount","pep":"Pepperdine","usf":"San Francisco","pac":"Pacific","sea":"Seattle U"}
def key(s):return re.sub(r"[^a-z0-9]","",s.lower())
ALIASES={key(v):k for k,v in SCHOOLS.items()}|{"lmu":"lmu","seattleuniversity":"sea","seattle":"sea","saintmaryscollege":"smc"}
def opponent(s):return re.sub(r"^[*\s]+|^(?:at|vs\.?)\s+","",s,flags=re.I).strip()
def txt(e):return " ".join(e.text_content().split())
def parse(doc,asof,max_age=7):
    if not re.search(r"\b2027\b",doc.xpath("string(//title)")):raise ValueError("season mismatch")
    groups=defaultdict(list);members=set();bad=0
    for t in doc.xpath("//table"):
        rows=t.xpath("./thead/tr|./tbody/tr|./tr")
        if not rows:continue
        h=[txt(n).upper() for n in rows[0].xpath("./th|./td")]
        if not {"DATE","OPPONENT","RESULT"}<=set(h):continue
        k=ALIASES.get(key(re.sub(r"\s*\(.*","",t.xpath("string(caption)"))))
        if not k:continue
        if k in members:raise ValueError("duplicate result table")
        members.add(k)
        for row in rows[1:]:
            cells=row.xpath("./th|./td")
            if len(cells)!=len(h):continue
            r=dict(zip(h,[txt(c) for c in cells]));m=re.fullmatch(r"([WLT])\s+(\d+)\s*-\s*(\d+)(?:\s.*)?",r["RESULT"])
            if not m:continue
            try:
                d=dt.datetime.strptime(r["DATE"],"%m/%d/%Y").date()
                if d.year!=2027 or not 0<=(asof-d).days<=max_age:continue
                links=row.xpath(".//a[contains(@href,'boxscore')]/@href")
                if len(set(links))!=1:raise ValueError("ambiguous link")
                url=urllib.parse.urljoin(URL,links[0]);u=urllib.parse.urlparse(url);q=urllib.parse.parse_qs(u.query)
                if u.scheme!="https" or u.hostname!="wccsports.com" or u.path.lower()!="/boxscore.aspx" or len(q.get("id",[]))!=1 or q.get("path",["baseball"])!=["baseball"]:raise ValueError("invalid source")
                ident=hashlib.sha256(q["id"][0].encode()).hexdigest()[:32]
                n,v=int(m[2]),int(m[3]);name=opponent(r["OPPONENT"]);opp=ALIASES.get(key(name))
                if not 0<=n<=99 or not 0<=v<=99 or not name or len(name)>100 or re.search(r"[<>\x00-\x1f]",name) or m[1]!=("W" if n>v else "L" if n<v else "T"):raise ValueError("invalid score")
                groups[ident].append((k,opp,name,d.isoformat(),n,v,url))
            except (ValueError,KeyError,IndexError):bad+=1
    if len(members)<7:raise ValueError("incomplete official team tables")
    out=[]
    for ident,rows in groups.items():
        a=rows[0];k,opp,name,d,n,v,url=a
        if k==opp or len(rows)!=(2 if opp else 1):bad+=1;continue
        if opp and (rows[1][0],rows[1][1],rows[1][3],rows[1][4],rows[1][5])!=(opp,k,d,v,n):bad+=1;continue
        out.append({"id":ident,"date":d,"source":url,"score":sorted([{"team":SCHOOLS[k],"runs":n},{"team":SCHOOLS[opp] if opp else name,"runs":v}],key=lambda x:x["team"])})
    if bad:raise ValueError(f"{bad} unreconciled recent results; preserve prior verified data")
    return sorted(out,key=lambda x:(x["date"],x["id"]),reverse=True)
def fetch():
    rp=urllib.robotparser.RobotFileParser("https://wccsports.com/robots.txt");rp.read()
    if not rp.can_fetch(UA,URL):raise ValueError("robots denies retrieval")
    with urllib.request.urlopen(urllib.request.Request(URL,headers={"User-Agent":UA}),timeout=25) as response:
        if urllib.parse.urlparse(response.geturl()).hostname!="wccsports.com":raise ValueError("unexpected redirect")
        b=response.read(12_000_001)
        if len(b)>12_000_000:raise ValueError("response too large")
    return html.fromstring(b)
def main():
    p=Path("public-games.json");g=json.loads(p.read_text());now=dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
    if g["schema"]!="baseball-west-public-games-v1" or g["season"]!=2027:raise SystemExit("wrong release schema")
    # During preseason, use verified static release. Do not probe unavailable future season.
    if now<dt.date(2027,2,1) or now>dt.date(2027,7,1):
        print("Outside 2027 collection window; verified release preserved.");return
    try:
        season_rows=parse(fetch(),now,max_age=365)
        rows=[x for x in season_rows if 0<=(now-dt.date.fromisoformat(x["date"])).days<=7]
    except Exception as e:
        print("Official source unavailable or incomplete; previous verified release retained:",str(e)[:180]);return
    # If an official previously recorded final disappears within the rolling window, preserve and flag rather than quietly deleting it.
    old={x["id"] for x in g["recent_results"] if 0<=(now-dt.date.fromisoformat(x["date"])).days<=7}
    if not old<={x["id"] for x in rows}:print("Previously verified result disappeared; review required.");return
    Path(".verified-season-results.json").write_text(json.dumps(season_rows))
    g["schedule_as_of"]=g.get("schedule_as_of",g["as_of"]);g["as_of"]=now.isoformat();g["recent_results"]=rows
    p.write_text(json.dumps(g,indent=2,ensure_ascii=False)+"\n");print("Verified recent official scores:",len(rows))
if __name__=="__main__":main()
