"""Official schedule registry for 2027. Only these HTTPS URLs supply opponent evidence."""
import re
import unicodedata

WCC = ('smc', 'usd', 'scu', 'por', 'lmu', 'pep', 'usf', 'pac', 'sea')
SCHOOLS = {'af': ('Air Force', 'goairforcefalcons.com'),
 'ark': ('Arkansas', 'arkansasrazorbacks.com'),
 'asu': ('Arizona State', 'thesundevils.com'),
 'az': ('Arizona', 'arizonawildcats.com'),
 'bak': ('CSU Bakersfield', 'gorunners.com'),
 'bay': ('Baylor', 'baylorbears.com'),
 'byu': ('BYU', 'byucougars.com'),
 'cal': ('California', 'calbears.com'),
 'cbu': ('California Baptist', 'cbulancers.com'),
 'ch': ('Charlotte', 'charlotte49ers.com'),
 'cp': ('Cal Poly', 'gopoly.com'),
 'cre': ('Creighton', 'gocreighton.com'),
 'csf': ('Cal State Fullerton', 'fullertontitans.com'),
 'csun': ('CSUN', 'gomatadors.com'),
 'dbu': ('Dallas Baptist', 'dbupatriots.com'),
 'fres': ('Fresno State', 'gobulldogs.com'),
 'gcu': ('Grand Canyon', 'gculopes.com'),
 'gon': ('Gonzaga', 'gozags.com'),
 'hc': ('Holy Cross', 'goholycross.com'),
 'hi': ('Hawaii', 'hawaiiathletics.com'),
 'hou': ('Houston', 'uhcougars.com'),
 'kan': ('Kansas', 'kuathletics.com'),
 'ksu': ('Kansas State', 'www.kstatesports.com'),
 'lb': ('Long Beach State', 'longbeachstate.com'),
 'leh': ('Lehigh', 'lehighsports.com'),
 'lmu': ('LMU', 'lmulions.com'),
 'mn': ('Minnesota', 'gophersports.com'),
 'mon': ('Monmouth', 'monmouthhawks.com'),
 'nd': ('North Dakota State', 'gobison.com'),
 'neb': ('Nebraska', 'huskers.com'),
 'nev': ('Nevada', 'nevadawolfpack.com'),
 'nm': ('New Mexico State', 'nmstatesports.com'),
 'nw': ('Northwestern', 'nusports.com'),
 'ok': ('Oklahoma', 'soonersports.com'),
 'ore': ('Oregon', 'goducks.com'),
 'oru': ('Oral Roberts', 'oruathletics.com'),
 'osu': ('Oregon State', 'osubeavers.com'),
 'pac': ('Pacific', 'pacifictigers.com'),
 'pep': ('Pepperdine', 'pepperdinewaves.com'),
 'por': ('Portland', 'portlandpilots.com'),
 'psu': ('Penn State', 'gopsusports.com'),
 'rice': ('Rice', 'riceowls.com'),
 'sac': ('Sacramento State', 'hornetsports.com'),
 'scu': ('Santa Clara', 'santaclarabroncos.com'),
 'sd': ('South Dakota State', 'gojacks.com'),
 'sdsu': ('San Diego State', 'goaztecs.com'),
 'sea': ('Seattle U', 'goseattleu.com'),
 'sj': ('San Jose State', 'sjsuspartans.com'),
 'smc': ("Saint Mary's", 'smcgaels.com'),
 'stan': ('Stanford', 'gostanford.com'),
 'tam': ('Texas A&M', '12thman.com'),
 'tcu': ('TCU', 'gofrogs.com'),
 'tex': ('Texas', 'texaslonghorns.com'),
 'tt': ('Texas Tech', 'texastech.com'),
 'tul': ('Tulane', 'tulanegreenwave.com'),
 'ucd': ('UC Davis', 'ucdavisaggies.com'),
 'uci': ('UC Irvine', 'ucirvinesports.com'),
 'ucla': ('UCLA', 'uclabruins.com'),
 'ucr': ('UC Riverside', 'gohighlanders.com'),
 'ucsb': ('UC Santa Barbara', 'ucsbgauchos.com'),
 'ucsd': ('UC San Diego', 'ucsdtritons.com'),
 'un': ('New Mexico', 'golobos.com'),
 'unc': ('Northern Colorado', 'uncbears.com'),
 'unlv': ('UNLV', 'unlvrebels.com'),
 'usc': ('USC', 'usctrojans.com'),
 'usd': ('San Diego', 'usdtoreros.com'),
 'usf': ('San Francisco', 'usfdons.com'),
 'ut': ('Utah Tech', 'utahtechtrailblazers.com'),
 'uta': ('Utah', 'utahutes.com'),
 'uv': ('Utah Valley', 'gouvu.com'),
 'uw': ('Washington', 'gohuskies.com'),
 'wf': ('Wake Forest', 'godeacs.com'),
 'wi': ('Western Illinois', 'goleathernecks.com'),
 'wsu': ('Washington State', 'wsucougars.com')}


def urls(code):
    host = SCHOOLS[code][1]
    base = 'https://' + host + '/sports/' + ('m-basebl' if code == 'ark' else 'baseball') + '/schedule'
    paths = ('/2027?grid=true', '/2027', '')
    if code in 'asu un neb sj sdsu wsu psu ucla nw stan ark tam byu'.split():
        paths = ('', '/season/2027', '/2027?grid=true')
    if code in ('sea', 'lmu'):
        paths = ('/season/2027', '/2027?grid=true', '')
    return [base+p for p in paths]


def key(s):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', s).lower())


ALIASES = {key(name):k for k,(name,_) in SCHOOLS.items()}
ALIASES.update(dict(ucsb='ucsb',cal='cal',californiabaptistuniversity='cbu',
                    seattle='sea',seattleuniversity='sea',loyolamarymount='lmu',
                    saintmaryscollege='smc', stmarys='smc', saintmarysca='smc',
                    universityofsandiego='usd',universityofportland='por',
                    universityofthepacific='pac',pacificca='pac',
                    calstatenorthridge='csun',csufullerton='csf',sandiegotoreros='usd'))


def identify(name):
    return ALIASES.get(key(re.sub(r'\s*\((?:DH|Game [12])\)\s*$', '', name, flags=re.I)))


def slot(r):
    return r['team'],r['date'],identify(r['opponent'])


def evidence_ok(team,other,url):
    return other in SCHOOLS and team in WCC and url in urls(other)+urls(team)
