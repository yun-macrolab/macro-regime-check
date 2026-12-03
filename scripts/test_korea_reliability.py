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

    def test_flow_retries_503_then_succeeds_with_ua(self):
        calls=[]
        def opener(url, **kwargs):
            calls.append(kwargs)
            if len(calls)<3: raise urllib.error.HTTPError('https://example.invalid',503,'temporary',{},None)
            return io.BytesIO(b'good')
        sleeps=[];fetch=k.PublicFetcher(opener=opener,sleep=sleeps.append)
        self.assertEqual(fetch.flow('https://example.invalid/t',{'q':'x'}),b'good')
        self.assertEqual((len(calls),sleeps),(3,[2,4]))                       # 최대 3번, 2초→4초 — 추가 지연 6초
        self.assertEqual(calls[0]['data'],b'q=x')

    def test_flow_sends_no_custom_headers(self):
        # 식별 UA를 달면 KRX가 403을 낸다(2026-12-03) — 기본 urlopen에 주소 글자·본문만 넘기고 Request·머리글을 만들지 않는다
        seen=[]
        def opener(url, **kwargs):
            seen.append((url,sorted(kwargs)));return io.BytesIO(b'ok')
        k.PublicFetcher(opener=opener).flow('https://example.invalid/t',{'q':'x'})
        self.assertEqual(seen,[('https://example.invalid/t',['data','timeout'])])
        self.assertNotIn('User-Agent',Path(k.__file__).read_text(encoding='utf-8').split('def flow')[1].split('def xlsx_rows')[0])

    def test_flow_gives_up_after_three_tries(self):
        calls=[]
        def opener(url, **kwargs):
            calls.append(1);raise urllib.error.URLError('down')
        sleeps=[]
        with self.assertRaises(urllib.error.URLError): k.PublicFetcher(opener=opener,sleep=sleeps.append).flow('https://example.invalid/t',{})
        self.assertEqual((len(calls),sleeps),(3,[2,4]))

    def test_flow_403_fails_at_once_and_log_has_the_code(self):
        calls=[]
        def opener(url, **kwargs):
            calls.append(1);raise urllib.error.HTTPError(k.FLOW_URL,403,'Forbidden',{},None)
        sleeps=[];fetch=k.PublicFetcher(opener=opener,sleep=sleeps.append)
        with patch('builtins.print') as out: result=k.build({},NOW,fetch)
        lines=[c.args[0] for c in out.call_args_list]
        self.assertIn('[korea_market] foreign3: HTTPError 403 Forbidden',lines)
        self.assertIn('[korea_market] foreign10: HTTPError 403 Forbidden',lines)
        self.assertEqual(sleeps.count(2),0)                                      # 403은 다시 하지 않는다 — 요청마다 한 번
        for key in ('foreign3','foreign10'):
            self.assertEqual((result['feeds'][key]['ok'],result['feeds'][key]['reason'],result['feeds'][key]['data']),(False,'unavailable',None))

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


if __name__=='__main__': unittest.main()
