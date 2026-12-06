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
 def test_deep_deals_minimum_price(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn("Math.round(a.deal.price*100)>=2000",s)
  self.assertIn("||isOver50(a)",s)
  start=s.index('function isOver50(a)')
  end=s.index('function renderDeepDeals()',start)
  js=s[start:end]+"""
const assert=require('node:assert/strict');
const offer=(price,regular)=>({category:'消费折扣',deal:{price,regular_price:regular,saving_cad:Math.round((regular-price)*100)/100}});
assert.equal(isDeep(offer(19.99,50)),false);
assert.equal(isDeep(offer(20,50)),true);
assert.equal(isDeep(offer(20,40)),false);
assert.equal(isDeep(offer(20.01,50)),true);
assert.equal(isOver50(offer(19.99,50)),true);
"""
  subprocess.run([shutil.which('node'),' -e'.strip(),js],check=True,capture_output=True,text=True)
 def test_deal_view_controls(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn('id="dealGroup"',s)
  self.assertIn('id="dealRetailer"',s)
  self.assertIn('id="groceryCategories"',s)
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
 def test_personal_tools(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  for id in ['myBriefToggle','myBrief','morningBrief','marketTools','marketPeriod','marketChart','convertResult']:
   self.assertIn('id="'+id+'"',s)
  self.assertIn("localStorage.setItem(PERSONAL_KEY",s)
  self.assertIn("fetch('price-index.json'",s)
  self.assertIn("fetch('search-index.json'",s)
  self.assertTrue((u.TEMPLATE.parent/'sw.js').is_file())
  self.assertTrue((u.TEMPLATE.parent/'manifest.webmanifest').is_file())
  manifest=json.loads((u.TEMPLATE.parent/'manifest.webmanifest').read_text())
  self.assertEqual(manifest['start_url'],'./')
  subprocess.run([shutil.which('node'),'--check',str(u.TEMPLATE.parent/'sw.js')],check=True,capture_output=True)
 def test_unit_price_and_grade(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  start=s.index('function unitPrice(d)')
  end=s.index('function decorateDeal(n,a)',start)
  js=s[start:end]+"""
const assert=require('node:assert/strict');
assert.equal(unitPrice({price:4,price_unit:'pack',package_size:'2 L'}).price,2);
assert.equal(unitPrice({price:5,price_unit:'pack',package_size:'2 x 500 g'}).price,5);
assert.equal(unitPrice({price:5,price_unit:'pack',package_size:'450-650 g'}),null);
assert.equal(priceGrade({samples_90d:1,vs_90d_avg_pct:-30}),'Insufficient history');
assert.equal(priceGrade({samples_90d:5,vs_90d_avg_pct:-25}),'Excellent observed price');
"""
  subprocess.run([shutil.which('node'),'-e',js],check=True,capture_output=True,text=True)
 def test_manual_refresh(self):
  s=u.TEMPLATE.read_text(encoding='utf-8')
  self.assertIn('id="refreshBriefButton"',s)
  self.assertIn('function refreshPublished()',s)
  self.assertIn("url.searchParams.set('_refresh'",s)
  self.assertIn("location.replace(home.href)",s)
  self.assertIn("Refresh unavailable. Keeping this edition",s)
  self.assertIn("if(u.searchParams.has('_refresh'))return;",(u.TEMPLATE.parent/'sw.js').read_text(encoding='utf-8'))
 def test_duplicate_script_rejected(self):
  s=u.TEMPLATE.read_text(encoding='utf-8').replace('__DATA__','{"articles":[]}')
  with self.assertRaises(AssertionError):validate(s+'</script>stray text',False)
if __name__=='__main__':
 if len(sys.argv)>1:
  validate(Path(sys.argv[1]).read_text(encoding='utf-8'))
  print('Generated HTML and JavaScript validation passed')
 else:unittest.main()
