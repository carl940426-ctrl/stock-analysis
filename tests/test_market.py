from api import market as m
from unittest.mock import patch
import json

end = m.datetime(2026,12,13,tzinfo=m.TW)

def test_news():
    for symbol, aliases in m.NAMES.items():
        def row(title, hour, link):
            return f'<item><source>測試來源</source><title>{title}</title><pubDate>Sat, 12 Dec 2026 {hour}:00:00 GMT</pubDate><link>{link}</link></item>'
        url = "https://news.google.com/articles/demo"
        name = aliases[0]
        xml = '<rss><channel>'+row(name,15,url)*2+row(name+' late',16,url+'2')+row('其他',12,url+'3')+row(name,13,'javascript:test')+'</channel></rss>'
        with patch.object(m,'read',return_value=xml.encode()):
            assert [n['title'] for n in m.news(symbol,end)] == [name]

def test_quote():
    with patch.object(m,'read',return_value=json.dumps([dict(Code='2330',Date='1151211',ClosingPrice='10.50')])):
        assert m.quote('2330',end) == dict(date='2026-12-11',price='10.50')
        assert m.quote('2330',end-m.timedelta(days=2)) is None

def test_down():
    with patch.object(m,'read',side_effect=TimeoutError):
        assert m.safe(m.news,'2330',end) is None

def test_no_fake_fallback():
    with patch.object(m,'read',return_value=b'<rss><channel/></rss>'):
        assert m.news('2330',end) == []
        assert m.safe(m.quote,'2330',end) is None
