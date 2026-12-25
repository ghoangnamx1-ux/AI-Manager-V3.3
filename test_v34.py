"""V3.4 regressions; all fixtures are synthetic. No live AI or external calls."""
import copy,json,threading,time,http.client,unittest,shutil
from pathlib import Path
from unittest.mock import patch
import manager as m
import policy34 as policy
import test_v32
from test_helpers34 import selected,review_reply

class PlanTests(unittest.TestCase):
    def test_strict_selected_allowlist(self):
        tracked=['test_a.py','test_b.py','a.py']
        self.assertEqual(policy.validate_plan(selected(['test_a.py']),'python',tracked)['files'],['test_a.py'])
        for bad in [None,selected(['a.py']),selected(['../test_a.py']),selected(['--test.py']),selected(['test_x.py']),selected(['test_a.py','test_a.py']),selected(['test_a.py'],True),dict(selected(['test_a.py']),trusted_offline=False),dict(selected(['test_a.py']),command='whoami')]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                policy.validate_plan(bad,'python',tracked)
        self.assertEqual(policy.validate_plan(selected(['test_b.py','test_a.py'],True),'python',tracked)['files'],['test_a.py','test_b.py'])
    def test_nonzero_test_result(self):
        for suite,good,bad in [('python','Ran 1 test in 0.2s\nOK','Ran 1 test in 0.2s\nOK (skipped=1)'),('node','# tests 2\n# pass 2','# tests 2\n# pass 0'),('flutter','00:01 +1: All tests passed!','00:00 +0: All tests passed!')]:
            self.assertTrue(policy.positive_test_count(suite,good))
            self.assertFalse(policy.positive_test_count(suite,bad))
    def test_reviewer_json_checklist(self):
        self.assertIsNone(policy.validate_review('PASS'))
        obj=json.loads(review_reply())
        obj['checklist']['safety']['status']='UNKNOWN'
        self.assertIsNone(policy.validate_review(json.dumps(obj)))
        obj['decision']='FIX'
        self.assertEqual(policy.validate_review(json.dumps(obj))['decision'],'FIX')

class CandidateTests(unittest.TestCase):
    setUp=test_v32.RecoveryTests.setUp
    def operation(self,op,**kw):
        return dict(op=op,root=self.key,revision=self.p['revision'],candidate=self.p['candidate'],**kw)
    def test_actual_selected_test_review_apply(self):
        p=self.p
        with patch.object(m,'ai',side_effect=AssertionError('No AI allowed')):
            m.operate(p,self.operation('test'))
        self.assertEqual(p['phase'],'tested')
        self.assertEqual(m.test_evidence(p)['stage'],'subset')
        self.assertEqual(m.test_evidence(p)['targets'],['test_a.py'])
        self.assertFalse(p['approvedReview'])
        with patch.object(m,'ai',return_value=review_reply(manual=['Check device manually'])):
            m.operate(p,self.operation('review'))
        self.assertEqual(m.review_gate(p)['manual_checks'],['Check device manually'])
        for args in ({},{'owner_approved':True},{'owner_approved':True,'ack_subset':True}):
            with self.assertRaises(ValueError):
                m.operate(p,self.operation('apply',**args))
        log=Path(p['latest_test']['file']);data=log.read_bytes();log.write_bytes(data+b'x')
        with self.assertRaises(ValueError): m.review_gate(p)
        log.write_bytes(data)
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')
        m.operate(p,self.operation('apply',owner_approved=True,ack_subset=True,manual_evidence={'Check device manually':'Synthetic owner confirmed fixture'}))
        self.assertEqual(p['phase'],'applied')
        self.assertEqual((self.r/'a.py').read_text(),'value=1\n')
    def test_plan_reset(self):
        p=self.p
        m.operate(p,self.operation('test'))
        self.assertTrue(m.test_evidence(p))
        m.api(self.operation('plan',test='python',test_plan=selected(['test_a.py'])))
        self.assertIsNone(p['latest_test'])
        self.assertIsNone(p['reviewEvidence'])
        with self.assertRaises(ValueError): m.test_evidence(p)
    def test_portable_bundle_roundtrip(self):
        p=self.p;origin=p['candidate'];rev=p['revision'];tree=p['candidate_tree']
        b=m.api(self.operation('export',confirm_export=True))['bundle']
        self.assertEqual(set(b),policy.BUNDLE_KEYS|{'bundle_sha256'})
        bad=copy.deepcopy(b);bad['patch']+='\n'
        with self.assertRaises(ValueError):m.api(self.operation('import',confirm_import=True,bundle=bad))
        wrong=copy.deepcopy(b);wrong['baseline_commit']='1'*40;wrong['bundle_sha256']=policy.digest_json({k:v for k,v in wrong.items() if k!='bundle_sha256'})
        with self.assertRaises(ValueError):m.api(self.operation('import',confirm_import=True,bundle=wrong))
        with patch.object(m,'ai',side_effect=AssertionError),patch.object(m,'unit',side_effect=AssertionError):
            out=m.api(self.operation('import',confirm_import=True,bundle=b))
        self.assertNotEqual(out['revision'],rev)
        self.assertEqual(out['origin_candidate'],origin)
        self.assertEqual(p['candidate_tree'],tree)
        self.assertEqual(p['phase'],'pending')
        self.assertIsNone(p['test_plan'])
        self.assertIsNone(p['latest_test'])
        self.assertFalse(p['approvedReview'])
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')
    def test_model_absent_no_provider_call(self):
        with patch.object(m.shutil,'which',return_value=None),patch.object(m,'cmd',side_effect=AssertionError):
            self.assertFalse(m.api(dict(op='state'))['cli_available'])
            with self.assertRaises(ValueError):m.api(dict(op='models'))
            self.assertEqual(m.api(dict(op='models',confirm_models=True)),dict(models=[],available=False))
    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_actual_node_selected_files(self):
        root=self.w/'node';root.mkdir()
        (root/'test_a.js').write_text("const test=require('node:test'); test('chosen',()=>{});")
        (root/'test_excluded.js').write_text("throw new Error('Unselected fixture must not run');")
        m.git(root,'init','-q');m.git(root,'add','.')
        m.git(root,'-c','user.name=QA','-c','user.email=a@b.co','commit','-qm','base')
        ok,log=m.unit(root,'node',selected(['test_a.js']))
        self.assertTrue(ok,log)
        self.assertRegex(log,r'(?:#|ℹ) tests 1')
        self.assertNotIn('Unselected fixture',log)
    def test_actual_http_local_test(self):
        server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Handler)
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        def close():
            server.shutdown();server.server_close();worker.join(5)
        self.addCleanup(close)
        def send(d,authorized=True):
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=10)
            try:
                conn.request('POST','/api',json.dumps(d),{'Host':m.URL[7:],'Origin':m.URL,'X-Key':m.TOKEN if authorized else 'invalid','Content-Type':'application/json'})
                r=conn.getresponse();return r.status,json.loads(r.read())
            finally:conn.close()
        self.assertEqual(send(dict(op='state'),False)[0],403)
        with patch.object(m,'ai',side_effect=AssertionError):
            self.assertEqual(send(self.operation('test'))[0],200)
            deadline=time.monotonic()+15
            while m.busy and time.monotonic()<deadline:time.sleep(.05)
            self.assertFalse(m.busy)
            self.assertEqual(send(dict(op='state'))[1]['projects'][self.key]['phase'],'tested')
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')

if __name__=='__main__':unittest.main()
