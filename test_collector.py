import unittest
from datetime import date
import collector as c

DAY = date(2026,12,21)
LINK = 'https://www.kofia.or.kr/brd/m_96/view.do?seq=32'
ROW = '<tr><td><a href="view.do?seq=32&page=2">[A] IB 인턴</a></td><td>2026-12-19</td></tr>'

class Checks(unittest.TestCase):
    def test_links(self):
        self.assertEqual(c.clean(LINK+'&utm_campaign=x'), LINK)
        self.assertIsNone(c.clean('javascript:foo()'))
        self.assertIsNone(c.clean('https://x:secret@example.com'))
        self.assertNotEqual(c.clean(LINK),c.clean(LINK+'1'))

    def test_board(self):
        self.assertEqual(c.board('kofia',ROW)[0]['url'],LINK)
        self.assertEqual(c.board('kvca',ROW.replace('view.do?seq','listbody.html?po_no'))[0]['posted'],'2026-12-19')

    def test_university(self):
        html='<a href="recruitment_view.html?no=15">[A] RA 모집부문: IB 채용마감일:2026.12.23 23:59 채용마감 여부:진행중 2026.12.17 Views 13</a>'
        a=c.board('kubs',html)[0]
        self.assertEqual((a['posted'],a['deadline']),('2026-12-17','2026-12-23'))

    def test_telegram(self):
        html=f'<div data-post="KrFinJobPostings/111"><div class="tgme_widget_message_text"><a href="{LINK}">IB</a><a href="{LINK}1">VC</a></div><time datetime="2026-12-18T16:01:00+00:00"></time></div>'
        hits=c.telegram(html)
        self.assertEqual(len(hits),2)
        self.assertEqual(hits[0]['signal'],'2026-12-19')
        self.assertIsNone(hits[0]['posted'])

    def test_history(self):
        item=c.board('kofia',ROW)[0]
        log={}
        self.assertEqual(len(c.merge(log,[item,item],DAY)),1)
        self.assertEqual(len(log),1)
        self.assertFalse(c.merge(log,[item],date(2026,12,22)))
        self.assertEqual(log[LINK]['first'],'2026-12-21')
        for attr,value in [('deadline','2026-12-20'),('posted','2026-12-22'),('posted','2026-12-18')]:
            self.assertFalse(c.merge({},[dict(item,**{attr:value})],DAY))

    def test_no_date_substitution(self):
        candidate=dict(c.board('kofia',ROW)[0],posted=None,signal='2026-12-21')
        self.assertEqual(c.merge({},[candidate],DAY)[0]['status'],'verify')

    def test_failure(self):
        def fail(url):
            raise TimeoutError()
        self.assertEqual(c.collect(fail,DAY)[0],[])

    def test_company(self):
        raw='{"jobs":[{"title":"Test", "location":{"name":"Seoul"}, "updated_at":"2026-12-21", "absolute_url":"https://example.org/jobs/1"}]}'
        item=c.company('test',raw)[0]
        self.assertIsNone(item['posted'])
        self.assertEqual(item['signal'],'2026-12-21')

    def test_persist(self):
        from tempfile import TemporaryDirectory
        def get(url):
            if url==c.SITES['kofia']:
                return ROW
            raise TimeoutError()
        with TemporaryDirectory() as tmp:
            path=c.Path(tmp)
            for i in range(2):
                self.assertTrue(c.run(path,get,c.datetime(2026,12,21,tzinfo=c.KST)))
            self.assertEqual(len(c.json.loads((path/'history.json').read_text())),1)
            report=c.json.loads((path/'latest.json').read_text())
            self.assertEqual(report['count'],1)
            self.assertEqual(report['sources']['telegram']['state'],'TimeoutError')

    def test_detail_links_and_cross_source_merge(self):
        url='https://www.kvca.or.kr/Program/user_board/listbody.html?a_cd=7&a_gb=board&po_no=77&page=5'
        self.assertIn('a_cd=7',c.clean(url))
        self.assertNotIn('page=',c.clean(url))
        log={}
        a=c.lead('telegram',url,'VC',signal='2026-12-21')
        b=c.lead('kvca',url.replace('page=5','page=1'),'VC 인턴','2026-12-18')
        self.assertEqual(c.merge(log,[a,b],DAY),[])
        self.assertEqual(len(log),1)

    def test_university_undated(self):
        html='<a href="recruitment_view.html?no=14">Intern 채용마감일:2026.12.23</a>'
        self.assertIsNone(c.board('kubs',html)[0]['posted'])

    def test_empty_collection(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path=c.Path(tmp)
            self.assertFalse(c.run(path,lambda url:'',c.datetime(2026,12,21,tzinfo=c.KST)))
            self.assertEqual(c.json.loads((path/'latest.json').read_text())['jobs'],[])

    def test_old_kvca_key(self):
        base='https://www.kvca.or.kr/Program/user_board/listbody.html?po_no=3458'
        log={}
        c.merge(log,[c.lead('kvca',base,'A')],DAY)
        c.merge(log,[c.lead('kvca',base+'&a_cd=7','A')],DAY)
        self.assertEqual(len(log),1)
        self.assertIn('a_cd=7',next(iter(log.values()))['url'])

    def test_collapse_duplicate_keys_on_disk(self):
        base='https://www.kvca.or.kr/Program/user_board/listbody.html?po_no=3458'
        log={}
        for link in (base,base+'&a_cd=7'):
            log[link]=dict(c.lead('kvca',link,'Title'),first='2026-12-20',last='2026-12-21',sources=['kvca'])
        self.assertEqual(len(c.merge(log,[],DAY)),1)
        self.assertEqual(log[base]['first'],'2026-12-20')

    def test_kofia_mobile_failover(self):
        from urllib.error import URLError
        calls=[]
        def get(url):
            calls.append(url)
            if url.startswith("https://m.kofia.or.kr/brd/m_33/list.do"):
                return '<li><a href="/brd/m_33/view.do?seq=43212">[A] 인턴</a><span>2026-12-18</span></li>'
            raise URLError(TimeoutError())
        rows, report=c.collect(get,DAY)
        self.assertEqual(rows[0]['posted'],'2026-12-18')
        self.assertEqual(rows[0]['url'],'https://www.kofia.or.kr/brd/m_96/view.do?seq=43212')
        self.assertEqual(report['kofia']['route'],'mobile')
        self.assertEqual(report['kofia']['primary_error'],'TimeoutError')

    def test_kofia_click(self):
        html="""<tr><td><a href="#" onclick="fnView('43311');return false;">IB RA</a></td><td>2026.12.21</td></tr>"""
        self.assertEqual(c.board('kofia',html)[0]['url'],LINK[:-2]+'43311')

    def test_report_handoff(self):
        """The notification consumer needs matching snapshots and unique links."""
        from tempfile import TemporaryDirectory
        def fixture(url):
            if url == c.SITES['kvca']:
                return ROW.replace('view.do?seq','listbody.html?po_no') * 2
            return ''
        with TemporaryDirectory() as tmp:
            root=c.Path(tmp)
            self.assertTrue(c.run(root,fixture,c.datetime(2026,12,21,8,17,tzinfo=c.KST)))
            status=c.json.loads((root/'status.json').read_text('utf8'))
            latest=c.json.loads((root/'latest.json').read_text('utf8'))
            self.assertEqual(status, {k:v for k,v in latest.items() if k!='jobs'})
            self.assertEqual(status['count'],len(latest['jobs']))
            self.assertEqual(len(latest['jobs']),1)
            self.assertEqual(latest['jobs'][0]['status'],'listed')
