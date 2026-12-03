"""Optional reader stage. The base edition has already been deployed.

Process a bounded number of articles, saving validated results as they finish.
Only the approved reading fields are saved; original third-party bodies stay transient.
"""
import json
from pathlib import Path
import update as u
from reader import enrich, official_license

def main():
 data=json.loads(u.DATA.read_text(encoding='utf-8'))
 articles=data.get('articles',[])
 pending=[a for a in articles if not a.get('aggregated') and not a.get('reader_text')]
 pending.sort(key=lambda a:(bool(official_license(a)),a.get('score',0)),reverse=True)
 selected=pending[:8]
 print(f'Reader: {len(selected)} selected from {len(articles)} stories',flush=True)
 def checkpoint():
  # Atomic replace means a process timeout cannot leave a half-written JSON.
  temporary=u.DATA.with_suffix('.tmp')
  temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
  temporary.replace(u.DATA)
 if selected:enrich(selected,[],checkpoint=checkpoint)
 checkpoint()
 print(f"Reader: {sum(bool(a.get('reader_text')) for a in articles)} expanded stories",flush=True)
if __name__=='__main__':main()
