"""Canonical brand URLs and same-page cleanup for ChatGPT referral tags.

Does not change game data or redirect to another host. Keeps fragments and unrelated parameters.
"""
from pathlib import Path
import re

HOST='https://thebaseballwest.com'
START='<!-- branded-url-cleanup:v1 -->'
END='<!-- /branded-url-cleanup:v1 -->'
SCRIPT="""<script>
(function(){
  const u=new URL(window.location.href);
  if (!/^(?:www\\.)?thebaseballwest\\.com$/i.test(u.hostname)) return;
  if (u.searchParams.getAll('utm_source').some(v=>/^(?:chatgpt(?:\\.com)?|openai(?:\\.com)?)$/i.test(v.trim()))) {
    for (const k of ['utm_source','utm_medium','utm_campaign','utm_term','utm_content','utm_id']) u.searchParams.delete(k);
    window.history.replaceState(window.history.state,'',u.pathname+u.search+u.hash);
  }
})();
</script>"""
def branded(text,path):
    if text.count(START)!=text.count(END) or text.count(START)>1:raise ValueError('invalid branding marker')
    text=re.sub(re.escape(START)+r'.*?'+re.escape(END),'',text,flags=re.S)
    text=re.sub(r'<link\s+[^>]*rel=["\']canonical["\'][^>]*>','',text,flags=re.I)
    tag=START+'<link rel="canonical" href="'+HOST+path+'">'+SCRIPT+END
    text,n=re.subn(r'(<head(?:\s[^>]*)?>)',lambda m:m.group(0)+tag,text,count=1,flags=re.I)
    if n!=1:raise ValueError('missing head')
    return text
def main():
    for name,path in [('index.html','/'),('all-games.html','/all-games.html')]:
        p=Path(name);s=p.read_text();new=branded(s,path)
        if s!=new:p.write_text(new)
        print('Canonical:',HOST+path)
if __name__=='__main__':main()
