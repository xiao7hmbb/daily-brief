import sys, unittest, datetime as dt, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update as u
class TestNews(unittest.TestCase):
 def test_feed(self):
  now=dt.datetime(2026,12,3,tzinfo=dt.timezone.utc)
  xml=b'<rss><channel><item><title>New AI chip - Test</title><source>Test</source><pubDate>Wed, 02 Dec 2026 19:00:00 GMT</pubDate><link>https://example.com/a</link></item><item><title>Old news</title><pubDate>Sun, 01 Nov 2026 19:00:00 GMT</pubDate><link>https://example.com/b</link></item></channel></rss>'
  x=u.parse_feed(xml,'AI 与科技','Google News',True,now)
  self.assertEqual(len(x),1);self.assertEqual(x[0]['title'],'New AI chip');self.assertEqual(x[0]['source'],'Test')
 def test_dedup(self):self.assertTrue(u.similar('New chip announcement','New chip announcement!'))
 def test_gold_conversion(self):
  from unittest.mock import patch
  data={'xau':{'price':4000*7/31.1034768,'currency':'CNY','unit':'gram'},'spot_usd_oz':4000,'fx_rate':7,'updated_at':'2026-12-03T00:00:00Z'}
  with patch.object(u,'get',return_value=json.dumps(data).encode()):self.assertAlmostEqual(u.gold(None)['cny_g'],900.22,places=2)
 def test_source_filter(self):
  self.assertFalse(u.relevant('AI 与科技','Billing & Payment | OpenAI Help Center','OpenAI Help Center'))
  self.assertFalse(u.relevant('加拿大移民','Canadian funding for Ukraine','Canada.ca'))
  self.assertTrue(u.relevant('加拿大移民','IRCC updates spousal sponsorship','Canada.ca'))
 def test_public_description(self):
  now=dt.datetime(2026,12,3,tzinfo=dt.timezone.utc)
  xml=b'<rss><channel><item><title>AI chip announced</title><description>A chip announcement from the publisher.</description><pubDate>Wed, 02 Dec 2026 19:00:00 GMT</pubDate><link>https://example.com/a</link></item></channel></rss>'
  x=u.parse_feed(xml,'AI 与科技','Test',False,now)
  self.assertEqual(len(x),1)
  self.assertEqual(x[0]['summary'],'A chip announcement from the publisher.')
 def test_archive(self):
  import tempfile
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as directory:
   with patch.object(u,'ARCHIVE',Path(directory)):
    d={'mode':'live','updated_at':'2026-12-02T18:00:00Z','articles':[{'title':'Test'}],'gold':{'cny_g':789.0}}
    u.archive_snapshot(d)
    self.assertTrue((Path(directory)/'2026-12-03.json').exists())
    d['updated_at']='2026-12-03T18:00:00Z'
    u.archive_snapshot(d)
    idx=u.archive_index()
    self.assertEqual([x['date'] for x in idx],['2026-12-04','2026-12-03'])
    self.assertEqual(idx[0]['gold'],789.0)
    self.assertEqual(idx[0]['count'],1)
 def test_cad_fx(self):
  from unittest.mock import patch
  today=dt.datetime.now(u.TZ).date().isoformat()
  data={'observations':[{'d':today,'FXCNYCAD':{'v':'0.2140'}}]}
  with patch.object(u,'get',return_value=json.dumps(data).encode()):
   r=u.cad_fx(None);self.assertAlmostEqual(r['cad_cny'],4.6729,places=4);self.assertEqual(r['as_of'],today)
 def test_reader_license(self):
  from reader import official_license
  self.assertTrue(official_license({'source':'IRCC','url':'https://www.canada.ca/en/immigration-refugees-citizenship/news/2026/12/test.html'}))
  self.assertFalse(official_license({'source':'BBC','url':'https://www.bbc.co.uk/news/articles/abc'}))
 def test_reader_verbatim_rejected(self):
  from reader import acceptable_brief
  paragraph='The company announced a new product for enterprise customers this week. It is available to businesses in selected countries and has a focus on security. The company said more information will be released later this year. It has not given a final release date.'
  self.assertFalse(acceptable_brief(paragraph,paragraph))
 def test_base_stage_never_persists_raw_body(self):
  a={'url':'https://example.com/story','published':'2026-12-03','_feed_text':'third-party body'}
  old=dict(a,reader_kind='brief',reader_text='Cached original brief',reader_note='Test')
  result=u.base_reader_fields([a],[old])[0]
  self.assertNotIn('_feed_text',result)
  self.assertEqual(result['reader_text'],'Cached original brief')
 def test_base_stage_fallback(self):
  a={'url':'https://example.com/new','published':'2026-12-03','_feed_text':'temporary raw'}
  result=u.base_reader_fields([a],[])[0]
  self.assertEqual(result['reader_kind'],'summary')
  self.assertEqual(result['reader_text'],'')
  self.assertNotIn('_feed_text',result)
if __name__=='__main__':unittest.main()
