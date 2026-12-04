"""Failures must preserve valid observations and never report an old run as fresh."""
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

import korea_market as k
import korea_status as status
from test_korea_market import export, TODAY

NOW=dt.datetime(2026,10,8,tzinfo=k.UTC)


class NetworkTests(unittest.TestCase):
    def test_transient_failure_retries_once(self):
        calls=[]
        def opener(*args, **kwargs):
            calls.append(kwargs)
            if len(calls)==1: raise urllib.error.HTTPError('https://example.invalid',503,'temporary',{},None)
            return io.BytesIO(b'good')
        sleeps=[];fetch=k.PublicFetcher(opener=opener,sleep=sleeps.append)
        self.assertEqual(fetch('url',{'q':'x'}),b'good');self.assertEqual(len(calls),2)
        self.assertEqual(calls[0]['data'],calls[1]['data']);self.assertEqual(sleeps,[1])

    def test_log_describes_network_errors_without_body(self):
        self.assertEqual(k.describe(urllib.error.URLError('timed out')),'URLError timed out')
        self.assertEqual(k.describe(urllib.error.HTTPError('u',503,'Service\nUnavailable',{},None)),'HTTPError 503 Service Unavailable')
        self.assertEqual(k.describe(OSError('private upstream details')),'OSError')

    def test_nontransient_does_not_retry(self):
        calls=[]
        def opener(*args, **kwargs):
            calls.append(1);raise urllib.error.HTTPError('url',404,'missing',{},None)
        with self.assertRaises(urllib.error.HTTPError): k.PublicFetcher(opener=opener)('url')
        self.assertEqual(len(calls),1)

    def test_timeout_retries_are_bounded(self):
        with patch.object(k.urllib.request,'urlopen',side_effect=TimeoutError) as opener:
            fetch=k.PublicFetcher(opener=opener,sleep=lambda n:None)
            with self.assertRaises(TimeoutError): fetch('url')
        self.assertEqual(opener.call_count,2)

    def test_feed_budget_can_reset_but_total_cannot(self):
        clock=[0];fetch=k.PublicFetcher(budget=10,per_feed=3,clock=lambda:clock[0])
        fetch.start_feed();clock[0]=4
        with self.assertRaises(k.FeedError): fetch.remaining()
        fetch.start_feed();self.assertEqual(fetch.remaining(),3)
        clock[0]=11;fetch.start_feed()
        with self.assertRaises(k.FeedError): fetch.remaining()

    def test_ktb_feeds_get_a_wider_window_inside_the_total(self):
        clock=[0];fetch=k.PublicFetcher(clock=lambda:clock[0])
        self.assertEqual((fetch.deadline,fetch.per_feed,k.KTB_FEED),(180,45,60))
        fetch.start_feed();self.assertEqual(fetch.remaining(),45)
        fetch.start_feed(k.KTB_FEED);self.assertEqual(fetch.remaining(),60)
        clock[0]=150;fetch.start_feed(k.KTB_FEED);self.assertEqual(fetch.remaining(),30)   # 전체 180초가 묶음 창을 자른다
        clock[0]=170;fetch.start_feed();self.assertEqual(fetch.remaining(),10)
        clock[0]=180;fetch.start_feed(k.KTB_FEED)
        with self.assertRaises(k.FeedError): fetch.remaining()

    def test_build_gives_the_window_only_to_ktb_feeds(self):
        windows=[];fetch=k.PublicFetcher(opener=lambda *a,**kw:io.BytesIO(b''))
        start=fetch.start_feed
        def spy(seconds=None):
            windows.append(seconds);start(seconds)
        fetch.start_feed=spy
        with patch('builtins.print'): k.build({},NOW,fetch)
        self.assertEqual(windows,[None]*8+[k.KTB_FEED]*2+[k.MSB_FEED,k.MSB_PLAN_FEED])   # 앞 여덟 묶음은 45초, 발행계획·매입/교환은 60초, 통화안정증권 결과 50초·계획 40초는 맨 뒤

    def test_slow_body_is_not_accepted_after_budget(self):
        clock=[0]
        class Slow(io.BytesIO):
            def read1(self,n): clock[0]+=3;return super().read1(n)
        fetch=k.PublicFetcher(budget=2,clock=lambda:clock[0],opener=lambda *a,**kw:Slow(b'x'))
        with self.assertRaises(k.FeedError): fetch('url')

    def test_oversized_body_does_not_retry(self):
        with patch.object(k,'LIMIT',5):
            fetch=k.PublicFetcher(opener=lambda *a,**kw:io.BytesIO(b'123456'))
            with self.assertRaises(ValueError): fetch('url')


class SnapshotTests(unittest.TestCase):
    def old(self):
        return {'schema':1,'feeds':{'credit':{'data':{'aa_spread':[['2026-10-07',68.3]]},'last_success':'2026-10-07T00:00:00+00:00'}}}

    def build(self,points,now=NOW):
        def fetch(url,*args):
            if 'chart_id=857' in url: return export(points=points)
            raise OSError('private upstream details')
        with patch('builtins.print'): return k.build(self.old(),now,fetch)

    def test_regression_keeps_newer_success(self):
        result=self.build([['2026-10-06',0.7]])
        self.assertEqual(result['feeds']['credit']['reason'],'regressed')
        self.assertEqual(result['cards'][0]['metrics']['date'],'2026-10-07')

    def test_same_date_revision_allowed(self):
        result=self.build([['2026-10-07',0.69]])
        self.assertTrue(result['feeds']['credit']['ok']);self.assertEqual(result['cards'][0]['metrics']['value'],69)

    def test_stale_success_is_rejected(self):
        result=self.build([['2026-10-07',0.7]],NOW+dt.timedelta(days=8))
        self.assertFalse(result['feeds']['credit']['ok']);self.assertEqual(result['feeds']['credit']['reason'],'stale')
        self.assertTrue(result['cards'][0]['stale'])

    def test_successful_feed_survives_other_failures(self):
        result=self.build([['2026-10-08',0.7]])
        self.assertTrue(result['feeds']['credit']['ok']);self.assertFalse(result['feeds']['money']['ok'])
        self.assertEqual(result['cards'][0]['metrics']['date'],'2026-10-08')
        self.assertNotIn('private upstream',json.dumps(result))

    def test_empty_calendar_rejected(self):
        with self.assertRaises(k.FeedError):
            k.parse_calendar(b'<input id="searchYear" value="2026"><input id="searchMonth" value="10">',TODAY)

    def test_previous_month_calendar_rejected(self):
        with self.assertRaises(k.FeedError):
            k.parse_calendar(b'<input id="searchYear" value="2026"><input id="searchMonth" value="09">',TODAY)

    def test_duplicate_calendar_rejected(self):
        raw='<input id="searchYear" value="2026"><input id="searchMonth" value="10">'+2*'<tr><td>2026.10.12.</td><td>3년물</td></tr>'
        with self.assertRaises(k.FeedError): k.parse_calendar(raw.encode(),TODAY)

    def test_unreadable_previous_snapshot_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'korea.json';path.write_text('{broken',encoding='utf-8')
            with patch('builtins.print'),patch.object(k,'build') as build:
                self.assertEqual(k.main(['--out',folder]),1)
            build.assert_not_called();self.assertEqual(path.read_text(),'{broken')

    def test_invalid_previous_type_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'korea.json';path.write_text('[]',encoding='utf-8')
            with patch('builtins.print'): self.assertEqual(k.main(['--out',folder]),1)
            self.assertEqual(path.read_text(),'[]')

    def test_atomic_replace_failure_keeps_file_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'korea.json';path.write_text('old',encoding='utf-8')
            with patch.object(Path,'replace',side_effect=PermissionError):
                with self.assertRaises(PermissionError): k.atomic_json(path,{'new':True})
            self.assertEqual(path.read_text(),'old');self.assertEqual(list(Path(folder).iterdir()),[path])

    def test_nonfinite_not_written(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'korea.json';path.write_text('old',encoding='utf-8')
            with self.assertRaises(ValueError): k.atomic_json(path,{'value':float('nan')})
            self.assertEqual(path.read_text(),'old')


class RunStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.out=Path(self.temp.name)
        self.snapshot={'schema':1,'checked_at':NOW.isoformat(),'feeds':{key:{'ok':True} for key in status.FEEDS}}
        self.write()
    def write(self): k.atomic_json(self.out/'korea.json',self.snapshot)
    def update(self,state,now=NOW): return status.update(self.out,state,now,env={})
    def test_started_is_not_success(self):
        r=self.update('started');self.assertEqual(r['state'],'running');self.assertFalse(r['ok'])
    def test_status_checks_exactly_the_feeds_build_writes(self):
        # 성공 기록의 관문은 FEEDS뿐 — 수집기가 묶음을 더하거나 빼면 여기서 함께(README '열두 자료 묶음')
        with patch('builtins.print'): r=k.build({},NOW,lambda *a:b'')
        self.assertEqual(set(r['feeds']),status.FEEDS);self.assertEqual(len(status.FEEDS),12)
    def test_current_completed_snapshot_is_success(self):
        self.update('started');r=self.update('success',NOW+dt.timedelta(seconds=5));self.assertTrue(r['ok'])
    def test_old_snapshot_cannot_pass_success(self):
        self.update('started',NOW+dt.timedelta(seconds=5));self.assertFalse(self.update('success',NOW+dt.timedelta(seconds=6))['ok'])
    def test_missing_feed_cannot_pass_success(self):
        self.update('started');del self.snapshot['feeds']['rates'];self.write()
        r=self.update('success');self.assertFalse(r['ok']);self.assertEqual(r['state'],'failure')
    def test_failed_feed_cannot_pass_success(self):
        self.update('started');self.snapshot['feeds']['rates']['ok']=False;self.write()
        r=self.update('success');self.assertFalse(r['ok']);self.assertEqual((r['state'],r['failed']),('partial',['rates']))
    def test_fresh_snapshot_with_one_failed_feed_is_partial_not_failure(self):
        # 수집기는 묶음 하나만 실패해도 종료코드 1(--state failure) — 새 스냅샷이면 partial, 성공 시각은 그대로
        self.update('started');self.update('success');first=self.update('started',NOW+dt.timedelta(days=1))
        self.snapshot['checked_at']=(NOW+dt.timedelta(days=1,seconds=3)).isoformat()
        self.snapshot['feeds']['offerings']['ok']=False;self.write()
        r=self.update('failure',NOW+dt.timedelta(days=1,seconds=5))
        self.assertEqual((r['state'],r['ok'],r['failed']),('partial',False,['offerings']))
        self.assertEqual(r['last_success'],NOW.isoformat());self.assertEqual(r['started_at'],first['started_at'])
    def test_every_feed_failed_is_failure_not_partial(self):
        self.update('started')
        for key in status.FEEDS: self.snapshot['feeds'][key]['ok']=False
        self.write();r=self.update('failure');self.assertEqual((r['state'],r['ok']),('failure',False))
    def test_all_feeds_ok_with_failure_outcome_is_still_judged_by_data(self):
        self.update('started');r=self.update('failure');self.assertEqual((r['state'],r['ok']),('success',True))
    def test_failure_preserves_data_and_previous_success(self):
        self.update('started');self.update('success');before=(self.out/'korea.json').read_bytes()
        self.update('started',NOW+dt.timedelta(days=1));r=self.update('failure',NOW+dt.timedelta(days=1))
        self.assertEqual(r['last_success'],NOW.isoformat());self.assertFalse(r['ok']);self.assertEqual(r['state'],'failure')
        self.assertEqual((self.out/'korea.json').read_bytes(),before)
    def test_missing_start_cannot_report_success(self): self.assertFalse(self.update('success')['ok'])
    def test_skipped_or_cancelled_is_failure(self):
        for state in ['skipped','cancelled']:
            self.update('started');self.assertEqual(self.update(state)['state'],'failure')
    def test_main_hands_the_state_to_the_workflow(self):
        # daily.yml update의 출력 korea = 이 state(2026-12-04) — failure만 그날 메일, partial은 종료 기록 단계의 경고 줄
        gh=self.out/'gh'
        def main(state):
            with patch('sys.argv',['korea_status.py','--out',str(self.out),'--state',state]),\
                 patch.dict('os.environ',{'GITHUB_OUTPUT':str(gh)}),patch('builtins.print'):
                self.assertEqual(status.main(),0)
            return gh.read_text(encoding='utf-8').splitlines()[-2:]
        self.assertEqual(main('started'),['ok=false','state=running'])
        self.assertEqual(main('failure'),['ok=false','state=failure'])                 # 옛 스냅샷 — 수집이 끝나지 않은 것과 같다
        main('started');self.snapshot['checked_at']=dt.datetime.now(k.UTC).replace(microsecond=0).isoformat()
        self.snapshot['feeds']['foreign3']['ok']=False;self.write()
        self.assertEqual(main('failure'),['ok=false','state=partial'])
        main('started');self.snapshot['checked_at']=dt.datetime.now(k.UTC).replace(microsecond=0).isoformat()
        self.snapshot['feeds']['foreign3']['ok']=True;self.write()
        self.assertEqual(main('success'),['ok=true','state=success'])


class ForeignFileTests(unittest.TestCase):
    """외국인 순매수 두 묶음 — KRX를 부르지 않고 PC 게시기(foreign_push.py)가 올린 data/foreign_flows.json만 읽는다(2026-12-04)."""
    ROWS3=[['2026-10-06',-1200],['2026-10-07',5000]]
    ROWS10=[['2026-10-06',300],['2026-10-07',-40]]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/k.FLOWS_FILE
    def put(self,doc):
        self.path.write_text(doc if isinstance(doc,str) else json.dumps(doc),encoding='utf-8')
    def good(self,**over):
        return {'schema':1,'asof':'2026-10-07','foreign3':self.ROWS3,'foreign10':self.ROWS10,**over}
    def build(self,old=None,flows='file'):
        urls=[]
        def fetch(url,*a): urls.append(url);return b''
        with patch('builtins.print') as out:
            r=k.build(old or {},NOW,fetch,flows=self.path if flows=='file' else flows)
        return r,urls,[str(c.args[0]) for c in out.call_args_list]
    def old(self):
        return {'schema':1,'feeds':{key:{'ok':True,'last_success':'2026-10-05T00:00:00+00:00','data':[['2026-10-05',7]]}
                                    for key in ('foreign3','foreign10')}}

    def test_good_file_makes_both_cards_without_a_request(self):
        self.put(self.good())
        r,urls,_=self.build()
        for key,rows in (('foreign3',self.ROWS3),('foreign10',self.ROWS10)):
            self.assertEqual((r['feeds'][key]['ok'],r['feeds'][key]['data']),(True,rows))
            card=[c for c in r['cards'] if c['key']==key][0]
            self.assertEqual((card['feed'],card['metrics']['value']),(key,rows[-1][1]))
        self.assertFalse([u for u in urls if 'krx' in u])                          # 요청 없음 — 파일만 읽는다
        self.assertNotIn('krx.co.kr',Path(k.__file__).read_text(encoding='utf-8'))

    def test_missing_file_is_unavailable_and_keeps_the_previous_values(self):
        for flows in ('file',None):
            r,_,lines=self.build(self.old(),flows)
            for key in ('foreign3','foreign10'):
                f=r['feeds'][key]
                self.assertEqual((f['ok'],f['reason'],f['data'],f['last_success']),
                                 (False,'unavailable',[['2026-10-05',7]],'2026-10-05T00:00:00+00:00'))
                self.assertIn(key,[c['key'] for c in r['cards']])                  # 직전 값으로 카드는 남는다
                self.assertIn(f'[korea_market] {key}: FeedError',lines)

    def test_broken_files_are_unavailable(self):
        bad=['{broken','[]',json.dumps(self.good(schema=2)),json.dumps(self.good(schema=True)),
             json.dumps({**self.good(),'extra':1}),json.dumps(self.good(foreign3=[])),
             json.dumps(self.good(foreign3=[['2026-10-07',1],['2026-10-06',2]])),          # 날짜가 거꾸로
             json.dumps(self.good(foreign3=[['2026-10-07',1],['2026-10-07',2]])),          # 중복
             json.dumps(self.good(foreign3=[['2026-10-07',1.5]])),json.dumps(self.good(foreign3=[['2026-10-07',True]])),
             json.dumps(self.good(foreign3=[['2026/10/07',1]])),json.dumps(self.good(foreign3=[['2026-10-07',10_000_001]])),
             json.dumps(self.good(foreign3=[['2026-10-08',1]])),                           # asof보다 뒤
             json.dumps(self.good(asof='2026-10-10',foreign3=[['2026-10-09',1]])),         # 내일모레 — 미래
             ' '*(k.FLOWS_MAX_BYTES+1)]
        for text in bad:
            with self.subTest(text=text[:60]):
                self.put(text)
                r,_,_=self.build(self.old())
                self.assertEqual((r['feeds']['foreign3']['ok'],r['feeds']['foreign3']['reason']),(False,'unavailable'))
                self.assertEqual(r['feeds']['foreign3']['data'],[['2026-10-05',7]])

    def test_freshness_still_judges_the_rows(self):
        self.put(self.good(asof='2026-10-08',foreign3=[['2026-09-30',1]]))           # 8일 묵음 — korea 묶음 stale(7일)
        r,_,_=self.build()
        self.assertEqual((r['feeds']['foreign3']['ok'],r['feeds']['foreign3']['reason']),(False,'stale'))
        self.assertTrue(r['feeds']['foreign10']['ok'])
        old=self.old();old['feeds']['foreign10']['data']=[['2026-10-08',1]]
        self.put(self.good())
        r,_,_=self.build(old)
        self.assertEqual(r['feeds']['foreign10']['reason'],'regressed')

    def test_main_reads_the_file_next_to_korea_json(self):
        self.put(self.good(asof=dt.datetime.now(k.KST).date().isoformat(),
                           foreign3=[[dt.datetime.now(k.KST).date().isoformat(),3]],foreign10=[[dt.datetime.now(k.KST).date().isoformat(),4]]))
        seen=[]
        real=k.build
        def spy(old,now,fetch=None,flows=None):
            seen.append(flows);return real(old,now,lambda *a:b'',flows=flows)
        with patch.object(k,'build',spy),patch('builtins.print'):
            k.main(['--out',self.tmp.name])
        saved=json.loads((Path(self.tmp.name)/'korea.json').read_text(encoding='utf-8'))
        self.assertEqual(seen,[Path(self.tmp.name)/k.FLOWS_FILE])
        self.assertEqual((saved['feeds']['foreign3']['ok'],saved['feeds']['foreign10']['data'][-1][1]),(True,4))

if __name__=='__main__': unittest.main()
