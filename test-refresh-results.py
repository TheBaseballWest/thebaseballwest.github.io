import unittest,runpy,datetime as dt
from lxml import html
m=runpy.run_path("refresh-results.py");parse=m["parse"];SCHOOLS=m["SCHOOLS"]
def page(year="2027",conf=True,wrong=False):
    s=f"<html><title>{year} Baseball Stats</title>"
    for k,name in SCHOOLS.items():
        game=""
        if k=="smc":game='<tr><td>03/20/2027</td><td>San Diego</td><td><a href="/boxscore.aspx?id=one&amp;path=baseball">W 6-2</a></td></tr>'
        if k=="usd" and conf:game='<tr><td>03/20/2027</td><td>at Saint Mary\'s</td><td><a href="/boxscore.aspx?id=one&amp;path=baseball">L 2-'+("7" if wrong else "6")+'</a></td></tr>'
        s+=f"<table><caption>{name} (Team Results)</caption><tr><th>Date</th><th>Opponent</th><th>Result</th></tr>{game}</table>"
    return html.fromstring(s+"</html>")
class Tests(unittest.TestCase):
    def test_reciprocal(self):self.assertEqual(len(parse(page(),dt.date(2027,3,20))),1)
    def test_conflict(self):
        with self.assertRaises(ValueError):parse(page(wrong=True),dt.date(2027,3,20))
    def test_missing(self):
        with self.assertRaises(ValueError):parse(page(conf=False),dt.date(2027,3,20))
    def test_wrong_year(self):
        with self.assertRaises(ValueError):parse(page(year="2026"),dt.date(2027,3,20))
    def test_no_future(self):self.assertEqual(parse(page(),dt.date(2027,3,19)),[])
if __name__=="__main__":unittest.main()
