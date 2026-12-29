import datetime as dt, importlib.util, json, re, unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('refresh_all','refresh-all-games.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def test_reviewed_dates(self):
        from copy import deepcopy
        rows=[]
        m.reviewed_opponents(rows,'2026-12-29')
        self.assertEqual(len(rows),8)
        self.assertEqual([x['game_label'] for x in rows[:4]],['17:30 PT','12:00 PT','13:00 PT','13:00 PT'])
        self.assertEqual(sum(x['team']=='sea' for x in rows),6)
        rows.append(dict(rows[5],id='second',game_label='Game 2'))
        before=deepcopy(rows)
        m.reviewed_opponents(rows,'2026-12-29')
        self.assertEqual(rows,before)
        rows[0]['site']='home'
        with self.assertRaises(ValueError):m.reviewed_opponents(rows,'2026-12-29')

    @classmethod
    def setUpClass(cls):
        cls.data=m.extract(Path('all-games.html').read_text())[0]
        cls.series=[{'away':a,'home':h,'start':min(days),'end':max(days)} for (a,h),days in cls.grouped().items()]
        cls.conf=m.sync_conference(cls.data,{},cls.series)
    @classmethod
    def grouped(cls):
        g={}
        for r in cls.data['schedule']:
            if r['scope']=='wcc' and r['site']=='away':g.setdefault((r['team'],r['opponent_key']),[]).append(r['date'])
        return g
    def test_108_dates(self):self.assertEqual(len(self.conf),108)
    def test_nonconference_and_wcc(self):
        games=[{'id':'1','date':'2027-02-19','score':[{'team':'LMU','runs':6},{'team':'Sacramento State','runs':2}],'source':'https://wccsports.com/boxscore.aspx?id=1'}]
        a=m.merge_finals([],games,self.conf,self.series)
        self.assertEqual((a[0]['team'],a[0]['scope']),('lmu','nonconference'))
        self.assertEqual(m.merge_finals(a,[],self.conf,self.series),a)
        self.assertEqual(m.merge_finals(a,games,self.conf,self.series),a)
    def test_partial_preserve(self):
        old=[r for r in self.data['schedule'] if r['team']=='lmu' and r['scope']!='wcc']
        with self.assertRaises(ValueError):m.reconcile('lmu',old,[],old[0]['source'],self.conf,self.series,'2026-12-18')
    def test_exact_refresh(self):
        old=[r for r in self.data['schedule'] if r['team']=='lmu' and r['scope']!='wcc']
        new=[{**r,'source_game_id':None} for r in old]
        output=m.reconcile('lmu',old,new,old[0]['source'],self.conf,self.series,'2026-12-18')
        self.assertEqual({x['id'] for x in output},{x['id'] for x in old})
    def test_doubleheader(self):
        old=[r for r in self.data['schedule'] if r['team']=='lmu' and r['scope']!='wcc']
        new=[{**r,'source_game_id':None} for r in old]
        with self.assertRaises(ValueError):m.reconcile('lmu',old,new+[new[0]],old[0]['source'],self.conf,self.series,'2026-12-18')
    def test_wcc_final_and_reciprocity(self):
        d,pair=next(iter(self.conf));a,b=sorted(pair)
        game={'id':'abc','date':d,'score':[{'team':m.SCHOOLS[a][0],'runs':8},{'team':m.SCHOOLS[b][0],'runs':3}],'source':'https://wccsports.com/boxscore.aspx?id=abc'}
        result=m.merge_finals([], [game], self.conf,self.series)
        self.assertEqual(len(result),2);self.assertTrue(all(r['scope']=='wcc' for r in result))
if __name__=='__main__':unittest.main()
