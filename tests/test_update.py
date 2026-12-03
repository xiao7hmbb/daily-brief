import sys, unittest, datetime as dt, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update as u
class TestNews(unittest.TestCase):
 def test_feed(self):
  now=dt.datetime(2026,12,3,tzinfo=dt.timezone.utc)
  xml=b'<rss><channel><item><title>New chip - Test</title><source>Test</source><pubDate>Wed, 02 Dec 2026 19:00:00 GMT</pubDate><link>https://example.com/a</link></item><item><title>Old news</title><pubDate>Sun, 01 Nov 2026 19:00:00 GMT</pubDate><link>https://example.com/b</link></item></channel></rss>'
  x=u.parse_feed(xml,'AI 与科技','Google News',True,now)
  self.assertEqual(len(x),1);self.assertEqual(x[0]['title'],'New chip');self.assertEqual(x[0]['source'],'Test')
 def test_dedup(self):self.assertTrue(u.similar('New chip announcement','New chip announcement!'))
 def test_gold_conversion(self):
  from unittest.mock import patch
  data={'xau':{'price':4000*7/31.1034768,'currency':'CNY','unit':'gram'},'spot_usd_oz':4000,'fx_rate':7,'updated_at':'2026-12-03T00:00:00Z'}
  with patch.object(u,'get',return_value=json.dumps(data).encode()):self.assertAlmostEqual(u.gold(None)['cny_g'],900.22,places=2)
if __name__=='__main__':unittest.main()
