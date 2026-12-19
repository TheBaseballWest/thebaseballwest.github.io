import importlib.util,unittest,subprocess,json
spec=importlib.util.spec_from_file_location('cleanup','clean-public-urls.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class TestURLs(unittest.TestCase):
    def test_canonical_and_idempotency(self):
        html='<html><head><title>Test</title></head><body>data</body></html>'
        a=m.branded(html,'/');self.assertEqual(m.branded(a,'/'),a);self.assertIn('href="https://thebaseballwest.com/"',a);self.assertIn('<body>data</body>',a)
        b=m.branded(html,'/all-games.html');self.assertIn('href="https://thebaseballwest.com/all-games.html"',b)
    def test_browser_logic(self):
        js=m.SCRIPT.split('<script>')[1].split('</script>')[0]
        for url,expected in [
            ('https://thebaseballwest.com/?utm_source=chatgpt.com&utm_medium=referral#rankings','/#rankings'),
            ('https://thebaseballwest.com/all-games.html?team=lmu&utm_source=ChatGPT.COM#games','/all-games.html?team=lmu#games'),
            ('https://thebaseballwest.com/?utm_source=other',None),
            ('https://example.com/?utm_source=chatgpt.com',None),
            ('https://thebaseballwest.com/?foo=bar',None)]:
            code='let actual=null;global.window={location:{href:'+json.dumps(url)+'},history:{state:null,replaceState:(s,t,u)=>actual=u}};'+js+';console.log(JSON.stringify(actual))'
            self.assertEqual(json.loads(subprocess.check_output(['node','-e',code])),expected)
if __name__=='__main__':unittest.main()
