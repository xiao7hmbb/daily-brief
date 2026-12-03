"""Validate generated page markup, embedded data and executable JS syntax."""
import json, re, shutil, subprocess, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update as u

def validate(page,check_js=True):
 if len(re.findall(r'<script\b',page,re.I))!=2 or len(re.findall(r'</script\s*>',page,re.I))!=2:
  raise AssertionError('Expected exactly two complete script elements')
 if len(re.findall(r'</html\s*>',page,re.I))!=1 or not re.search(r'</html\s*>\s*$',page,re.I):
  raise AssertionError('Duplicated or stray text after HTML document')
 payload=re.search(r'<script id="payload" type="application/json">([\s\S]*?)</script>',page)
 if not payload:raise AssertionError('Missing data script')
 data=json.loads(payload.group(1))
 if not isinstance(data.get('articles'),list):raise AssertionError('Missing articles')
 js=re.search(r'<script>([\s\S]*?)</script>\s*</body>\s*</html>\s*$',page)
 if not js:raise AssertionError('Missing executable script')
 if check_js:
  node=shutil.which('node')
  if not node:raise AssertionError('Node.js required for syntax validation')
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'page.js';p.write_text(js.group(1),encoding='utf-8')
   subprocess.run([node,'--check',str(p)],check=True,capture_output=True,text=True)
 return data
class TestPage(unittest.TestCase):
 def test_template(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  payload=json.dumps({'articles':[],'archive':[],'gold':None,'fx':None})
  validate(s.replace('__DATA__',payload))
 def test_deep_deals_placement(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertLess(s.index('id="market"'),s.index('id="deep-deals"'))
  self.assertLess(s.index('id="deep-deals"'),s.index('id="news-section"'))
  self.assertIn('Math.round(d.saving_cad*100)*2>Math.round(d.regular_price*100)',s)
 def test_deal_view_controls(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn('id="byProduct"',s)
  self.assertIn('id="bySource"',s)
  self.assertIn("dealView==='source'?source:product",s)
 def test_groceries_separate(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertLess(s.index('id="groceries-section"'),s.index('id="deals-section"'))
  self.assertIn('id="jumpGroceries"',s)
  self.assertIn('<h2>Other Deals</h2>',s)
  self.assertIn("a.category==='消费折扣'&&!isGrocery(a)",s)
 def test_exclusive_section_filters(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn('id="showAll"',s)
  self.assertIn('function applySectionView()',s)
  self.assertIn("sectionView===key",s)
  self.assertIn('aria-pressed="true">All</button>',s)
 def test_page_scroll_controls(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn('id="scrollTop"',s)
  self.assertIn('id="scrollBottom"',s)
  self.assertIn("window.scrollTo({top,behavior:",s)
 def test_deal_dropdowns(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn('<select id="grocerynav"',s)
  self.assertIn('<select id="dealnav"',s)
  self.assertIn("$('grocerynav').onchange",s)
  self.assertIn("$('dealnav').onchange",s)
 def test_local_product_library(self):
  root=u.TEMPLATE.parent/'assets'/'products'
  imgs=list(root.glob('*.svg'))
  self.assertEqual(len(imgs),159)
  from xml.etree import ElementTree
  for f in imgs:
   self.assertEqual(ElementTree.parse(f).getroot().tag,'{http://www.w3.org/2000/svg}svg')
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn("img.loading='lazy'",s)
  self.assertIn("img.src='assets/products/'",s)
 def test_duplicate_script_rejected(self):
  s=u.TEMPLATE.read_text(encoding='utf-8').replace('__DATA__','{"articles":[]}')
  with self.assertRaises(AssertionError):validate(s+'</script>stray text',False)
if __name__=='__main__':
 if len(sys.argv)>1:
  validate(Path(sys.argv[1]).read_text(encoding='utf-8'))
  print('Generated HTML and JavaScript validation passed')
 else:unittest.main()
