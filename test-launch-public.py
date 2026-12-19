import importlib.util,unittest
from lxml import html
spec=importlib.util.spec_from_file_location('facts','refresh-player-facts.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def table(c,h,v):
    return '<table><caption>'+c+'</caption><tr>'+''.join('<th>'+x+'</th>' for x in h.split())+'</tr><tr>'+''.join('<td>'+x+'</td>' for x in v.split('|'))+'</tr></table>'
def document():
    a='<html><head><title>Baseball 2/19/2027</title></head><body>'
    for team,name,runs,allowed in [('LMU','Example Player',2,1),('Other University','Opponent Player',1,2)]:
        a+=table(team+' '+str(runs),'PLAYER AB R H RBI BB SO',f'{name}|4|{runs}|2|1|0|1')
        a+=table(team+' - Pitching Stats','PLAYER IP H R ER BB SO',f'{name}|9.0|2|{allowed}|{allowed}|0|3')
    return html.fromstring(a+'</body></html>')
class Tests(unittest.TestCase):
    def setUp(self):
        self.d={'results':[{'id':'g','date':'2027-02-19','team':'lmu','scope':'nonconference','runs':2,'allowed':1,'source':'https://wccsports.com/boxscore.aspx?id=g'}]}
        self.r={'teams':[{'team':'lmu','players':[{'id':'p','name':'Example Player'}]}]}
    def call(self,previous=None,loader=lambda u:document()):
        return m.collect(self.d,self.r,previous or {},'2027-02-20',loader)
    def test_observed(self):
        x=self.call();self.assertEqual(x['players']['lmu:p']['batting'][0]['stats']['H'],2);self.assertEqual(x['players']['lmu:p']['pitching'][0]['stats']['outs'],27)
        self.assertEqual(x['coverage']['lmu']['boxes'],1)
        self.assertEqual(self.call(x,lambda u:self.fail('cached'))['players'],x['players'])
    def test_correction_hold(self):
        x=self.call();self.d['results'][0]['runs']=9;y=self.call(x)
        self.assertEqual(y['players'],{});self.assertEqual(y['coverage']['lmu']['boxes'],0)
    def test_ambiguous_roster(self):
        self.r['teams'][0]['players'].append({'id':'q','name':'Example Player'})
        x=self.call();self.assertEqual(x['players'],{});self.assertEqual(x['coverage']['lmu']['unlinked_rows'],2)
    def test_preseason(self):
        self.d['results']=[];self.assertEqual(self.call()['players'],{})
if __name__=='__main__':unittest.main()
