"""Title-only machine translation with an explicit protected-name glossary.
No full article summarization, no hosted API key, no invented fallback translations.
"""
import json, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'site/title_translations.json'
DATA=ROOT/'site/data.json'
# Keep protected terms as original text, including capitalization.
KNOWN=['Best Buy','Costco','Apple Pencil','iPad','MacBook','Mac mini','Amazon.ca','Canada Computers','Memory Express','Newegg','Intel','Ryzen','GeForce','Radeon','Lenovo','ThinkPad','ASUS','Acer','Dell','Alienware','Microsoft Surface','OpenAI','ChatGPT','Cursor','Codex','SpaceX','Anthropic','Claude','Gemini','Waymo','Perplexity','Manifest','Instagram','Nvidia','NVIDIA','Vera Rubin','Amazon EC2','Amazon','Microsoft','Google','Apple','Tesla','Meta','DeepSeek','Qwen','Hugging Face','GitHub','Copilot','Dots','Sonar','Genesis Mission','GeoNeMo','Own The Podium','TechCrunch','Rosebank','John Wayne','Tariq Shaukat','Rev Lebaredian','Kari Briski','Justin Boitano','Ian Buck','Darío Gil','Brantford','Poilievre']
PROTECT=re.compile(r'(?<![A-Za-z0-9])(?:'+'|'.join(re.escape(x) for x in sorted(KNOWN,key=len,reverse=True))+r'|[A-Z][A-Z0-9]{1,}(?:[-/][A-Z0-9]+)*|[A-Za-z]+[0-9]+(?:[.-][0-9]+)*|[A-Z][a-z]+[A-Z][A-Za-z0-9]+)(?![A-Za-z0-9])')
def cache():
 try:
  d=json.loads(CACHE.read_text(encoding='utf-8'))
  return d if isinstance(d,dict) else {}
 except (OSError,ValueError):return {}
def apply_cached(articles):
 values=cache()
 for a in articles:
  t=a['title']
  if t in values:a['title_zh']=values[t]
  elif re.search(r'[\u3400-\u9fff]',t):a['title_zh']=t
  else:a.pop('title_zh',None)
def protected_parts(text):
 result=[];pos=0
 for m in PROTECT.finditer(text):
  if m.start()>pos:result.append((False,text[pos:m.start()]))
  result.append((True,m.group(0)));pos=m.end()
 if pos<len(text):result.append((False,text[pos:]))
 return result
def save_cache(values):
 tmp=CACHE.with_suffix('.tmp')
 tmp.write_text(json.dumps(values,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(CACHE)
def main():
 data=json.loads(DATA.read_text(encoding='utf-8'));values=cache()
 pending=list(dict.fromkeys(a['title'] for a in data['articles'] if a['title'] not in values and not re.search(r'[\u3400-\u9fff]',a['title'])))
 print(f'Title translation: {len(pending)} new titles',flush=True)
 if not pending:return
 import torch
 from transformers import AutoTokenizer,AutoModelForSeq2SeqLM
 torch.set_num_threads(4)
 name='Helsinki-NLP/opus-mt-en-zh'
 tokenizer=AutoTokenizer.from_pretrained(name,trust_remote_code=False)
 model=AutoModelForSeq2SeqLM.from_pretrained(name,trust_remote_code=False).eval()
 # Translate whole headlines first for fluency; where a protected term is
 # missing, translate only the intervening fragments and reinsert exact terms.
 def batch(texts):
  if not texts:return []
  inputs=tokenizer(texts,return_tensors='pt',padding=True,truncation=True,max_length=160)
  with torch.inference_mode():out=model.generate(**inputs,max_new_tokens=100,num_beams=1,do_sample=False)
  return tokenizer.batch_decode(out,skip_special_tokens=True)
 def clean(t):
  t=t.strip()
  try:
   from opencc import OpenCC
   t=OpenCC('t2s').convert(t)
  except ImportError:pass
  return t
 for i in range(0,len(pending),6):
  titles=pending[i:i+6]
  for title,answer in zip(titles,batch(titles)):
   parts=protected_parts(title);terms=[p for keep,p in parts if keep]
   answer=clean(answer)
   if any(term not in answer for term in terms):
    fragments=[p.strip() for keep,p in parts if not keep and re.search(r'[A-Za-z]',p)]
    translated=iter(batch(fragments))
    output=[]
    for keep,p in parts:
     if keep:output.append(p)
     elif re.search(r'[A-Za-z]',p):output.append(clean(next(translated)))
     else:output.append(p)
    answer=' '.join(output).strip()
   if re.search(r'[\u3400-\u9fff]',answer) and all(x in answer for x in terms):
    values[title]=answer
  save_cache(values)
 print(f'Title translation cache: {len(values)} entries',flush=True)
if __name__=='__main__':main()
