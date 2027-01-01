import datetime as dt, importlib.util, json, re, unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('refresh_all','refresh-all-games.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def test_reciprocal_view(self):
        from opponent_check import reconcile_daily,urls
        a=dict(id='a',team='usf',date='2027-05-07',opponent='Seattle U',site='away',status='scheduled',scope='wcc')
        b=dict(a,id='b',team='sea',opponent='San Francisco',site='home',game_label='15:00 PT',time_source=urls('pac')[0])
        data={'schedule':[a,b]}
        def run():reconcile_daily(data,'2026-12-29',[('usf',urls('usf')[0],[(a['date'],'sea','away',None,'')])])
        run()
        self.assertNotIn('game_label',a)
        b['time_source']=urls('usf')[0]
        run()
        self.assertEqual(a['game_label'],'15:00 PT')
        self.assertEqual(len(data['schedule']),2)

    def test_single_host_fill(self):
        from opponent_check import reconcile_daily,urls
        row=dict(team='usf',date='2027-03-06',opponent='Holy Cross',site='home',id='abc',status='scheduled')
        def check(start,venue='home',state=''):
            return reconcile_daily({'schedule':[row]},'2026-12-29',[
                ('usf',urls('usf')[0],[(row['date'],'hc',venue,start,state)])])
        check('11:00 PT','away')
        self.assertNotIn('game_label',row)
        check('13:00 PT')
        self.assertEqual(row['game_label'],'13:00 PT')
        self.assertEqual(row['time_source'],urls('usf')[0])
        self.assertTrue(check('14:00 PT')['held'])
        self.assertTrue(check(None)['held'])
        self.assertTrue(check(None,state='cancelled')['held'])
        self.assertEqual((row['game_label'],row['status']),('13:00 PT','scheduled'))

    def test_review_not_attached_to_different_opponent(self):
        from opponent_check import review_cards
        flag=['lmu','2027-04-06','csf','date disagreement']
        game=dict(team='lmu',date='2027-04-06',opponent='CSU Bakersfield',id='bak')
        self.assertEqual(review_cards([game],[flag]),{})
        self.assertEqual(review_cards([dict(game,opponent='Cal State Fullerton',id='csf')],[flag]),{'csf':flag[-1]})

    def test_schedule_adapters(self):
        from opponent_check import parse,html
        for code,name,side,date,expected in [
                ('sj','vs.Nevada','','<span>Thu, Mar</span><span class="schedule-event-date__day">25</span>','nev'),
                ('neb','atPepperdine','','<span class="schedule-event-date__label">Mar 4</span>','pep'),
                ('ark','Arkansasvs. <span class="schedule-default-event__name">Santa Clara</span>',
                 '<span class="schedule-event-date__venue-type">home</span>','<span class="schedule-event-date__day">Mar 5</span>','scu')]:
            body=f'<table><tr><th>Date</th><th>Teams</th></tr><tr><th>{side}{date}</th><td>{name}</td><td>TBA</td></tr></table>'
            self.assertEqual(parse(html.fromstring('<title>Baseball 2027</title>'+body),code)[0][1],expected)
            self.assertFalse(parse(html.fromstring('<title>Baseball 2026</title>'+body),code))

    def test_identity_and_venue(self):
        from opponent_check import parse,html
        for code,name,location,href,venue,opp in [('ore','Santa Clara','Eugene, Ore.','https://santaclarabroncos.com/','home','scu'),
                ('az','San Diego','Tucson','https://ucsdtritons.com/','home','ucsd')]:
            stamp='<span class="s-stamp__text">vs</span>' if code=='az' else ''
            page=f"""<title>2027 Baseball Schedule</title><div data-test-id="s-game-card-standard__root">{stamp}
            <a data-test-id="s-game-card-standard__header-team-opponent-link" href="{href}">{name}</a>
            <div data-test-id="s-game-card-facility-and-location__standard-location-details">{location}</div>
            <span data-test-id="s-game-card-standard__header-game-date">Mar 5 (Fri)</span></div>"""
            self.assertEqual(parse(html.fromstring(page),code)[0][:3],('2027-03-05',opp,venue))

    def test_time_disagreement_reopens(self):
        from opponent_check import reconcile_daily,urls
        r=dict(team='pep',date='2027-02-26',opponent='Fresno State',status='scheduled',site='home',id='a')
        data=dict(schedule=[r])
        def check(time):
            return reconcile_daily(data,'2027-01-01',[
                ('pep',urls('pep')[0],[(r['date'],'fres','home','13:30 PT','')]),
                ('fres',urls('fres')[0],[(r['date'],'pep','away',time,'')])])
        self.assertTrue(check('13:35 PT')['reviewed'])
        self.assertEqual(r['game_label'],'13:30 PT')
        self.assertTrue(check('14:00 PT')['held'])

    def test_daily_opponents(self):
        from opponent_check import reconcile_daily,urls
        from copy import deepcopy
        day='2027-03-12'
        def run(data,home,away,stamp='2027-01-01'):
            return reconcile_daily(data,stamp,[
                ('sea',urls('sea')[0],[(day,'asu','away',time,state) for time,state in home]),
                ('asu',urls('asu')[0],[(day,'sea','home',time,state) for time,state in away])])
        data={'schedule':[]}
        single=[('13:00 PT','')]
        run(data,[],single)
        self.assertFalse(data['schedule'])
        run(data,[],single,'2027-01-02')
        r=data['schedule'][0]
        original=r['id']
        moved=[('14:00 PT','')]
        run(data,single,moved)
        self.assertEqual(r['game_label'],'13:00 PT')
        run(data,moved,moved)
        self.assertEqual((r['game_label'],r['id']),('14:00 PT',original))
        dh=moved+[('18:00 PT','')]
        run(data,dh,dh)
        run(data,dh,dh)
        self.assertEqual(len(set(x['id'] for x in data['schedule'])),2)
        before=deepcopy(data['schedule'])
        run(data,[],[])
        self.assertEqual(data['schedule'],before)
        data['schedule']=[r]
        cancelled=[(None,'cancelled')]
        run(data,moved,cancelled)
        self.assertEqual(r['status'],'scheduled')
        run(data,cancelled,cancelled)
        self.assertEqual(r['status'],'cancelled')
        r['status']='final'
        run(data,cancelled,cancelled)
        self.assertEqual(r['status'],'final')

    def test_opponent_identity_and_time(self):
        from opponent_check import clock,identify,parse,html
        self.assertNotEqual(identify('San Diego State'),'usd')
        self.assertIsNone(identify('Seattle Pacific'))
        self.assertEqual(clock('2027-03-12','6:30 PM MST'),'17:30 PT')
        self.assertIsNone(clock('2027-03-25','3:00 pm PST'))
        doc=html.fromstring('<title>2027 Baseball Schedule</title><table><tr><th>Date</th><th>At</th><th>Opponent</th><th>Time</th></tr><tr><td>March 12, 2027</td><td>Home</td><td>Seattle U</td><td>Canceled</td></tr></table>')
        self.assertEqual(parse(doc,'asu'),[('2027-03-12','sea','home',None,'cancelled')])

    def test_reviewed_dates(self):
        from copy import deepcopy
        rows=[]
        m.reviewed_opponents(rows,'2026-12-29')
        self.assertEqual(len(rows),9)
        self.assertEqual([x['game_label'] for x in rows[:4]],['17:30 PT','12:00 PT','13:00 PT','13:00 PT'])
        self.assertEqual(sum(x['team']=='sea' for x in rows),7)
        self.assertEqual([x['game_label'] for x in rows if x['date']=='2027-03-20'],['Game 1','Game 2'])
        self.assertEqual(len({x['id'] for x in rows}),9)
        self.assertEqual(next(x['game_label'] for x in rows if x['opponent']=='CSUN'),'17:00 PT')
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
