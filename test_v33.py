"""V3.3 regressions: no external AI, devices or real project."""
import os, subprocess, sys, unittest
from pathlib import Path
from unittest.mock import patch
import manager as m
from test_helpers34 import selected,review_reply
import process_runner as pr
import test_v32

class Diagnostics(unittest.TestCase):
    def test_full_output_and_error_context(self):
        failure="00:03 +2 -1: test/dealer_test.dart: dealer validation [E]\nExpected: true\nActual: false\n"
        raw=failure + ("00:04 +3 -1: passing test\n"*1500) + "Some tests failed."
        with patch.object(m,'scan',return_value=(['test_a.py'],0)),patch.object(m,'cmd',return_value=subprocess.CompletedProcess([],1,raw.encode(),b'last stderr')):
            ok,log=m.unit(Path('.'),'python',selected(['test_a.py']))
        self.assertFalse(ok)
        self.assertIn(failure,log)
        self.assertTrue(log.endswith('last stderr'))
        diagnostic=m.diagnostic(log)
        self.assertIn('Expected: true',diagnostic)
        self.assertLessEqual(len(diagnostic),8000)

    def test_target_paths_are_allowlisted(self):
        files=['test/dealer_test.dart','test/other_test.dart','lib/main.dart']
        log=('00:03 +2 -1: test/dealer_test.dart: validation [E]\n'
             'To run this test again: dart test test/dealer_test.dart -p vm --plain-name "x"\n'
             '00:04 +3 -1: test/other_test.dart: passes\n')
        self.assertEqual(m.failed_flutter_files(log,files),['test/dealer_test.dart'])
        self.assertEqual(m.failed_flutter_files('00:03 +2 -1: ../../test/dealer_test.dart: [E]',files),[])
        self.assertEqual(m.failed_flutter_files('00:03 +2 -1: test/missing_test.dart: [E]',files),[])
        self.assertEqual(m.failed_flutter_files(log+'00:03 +2 -2: test/missing_test.dart: [E]',files),[])

    def test_absolute_flutter_paths_only_within_trial(self):
        trial=Path(r'C:\Users\TEMP\trial') if os.name=='nt' else Path('/tmp/ai-manager-trial')
        log='00:03 +2 -1: '+trial.as_posix()+'/test/dealer_test.dart: validation [E]\n'
        self.assertEqual(m.failed_flutter_files(log,['test/dealer_test.dart'],trial),['test/dealer_test.dart'])
        self.assertEqual(m.failed_flutter_files(log,['test/dealer_test.dart'],Path(r'C:\other\trial') if os.name=='nt' else Path('/tmp/other-trial')),[])

    def test_deadline_keeps_captured_output(self):
        with self.assertRaises(pr.ProcessDeadline) as caught:
            pr.run([sys.executable,'-c',"import sys,time;print('first failure',flush=True);print('stderr failure',file=sys.stderr,flush=True);time.sleep(5)"],timeout=1)
        self.assertIn(b'first failure',caught.exception.stdout)
        self.assertIn(b'stderr failure',caught.exception.stderr)

class CandidateTests(unittest.TestCase):
    def setUp(self):
        test_v32.RecoveryTests.setUp(self)

    def test_log_archive_and_gates(self):
        p=self.p
        log='00:03 +2 -1: test/dealer_test.dart: failure [E]\nExpected: false\n'+('passing\n'*4000)
        with patch.object(m,'unit',return_value=(False,log)),patch.object(m,'review',side_effect=AssertionError):
            ok,_=m.evaluate(p,self.r,Path(p['workspace']))
        self.assertFalse(ok)
        self.assertEqual(len(p['testRuns']),1)
        entry=p['testRuns'][0]
        self.assertEqual(Path(entry['file']).read_text(encoding='utf8'),log)
        self.assertEqual(entry['candidate'],p['candidate'])
        self.assertIn('Expected: false',p['logs'])
        self.assertFalse(p['approvedReview'])

    def test_manual_repair_auto_checks_and_review(self):
        p=self.p;p['phase']='failed'
        def edit(w,*args,**kwargs):
            (w/'a.py').write_text('value=2\n')
            return 'fixed'
        with patch.object(m,'ai',side_effect=lambda w,model,role,*args: review_reply() if role=='Independent Reviewer' else edit(w)),patch.object(m,'unit',return_value=(True,'Ran 1 test\nOK')):
            m.operate(p,dict(op='repair',revision=p['revision'],candidate=p['candidate'],review_after=True))
        self.assertEqual(p['phase'],'review')
        self.assertTrue(p['approvedReview'])
        self.assertEqual(p['repairs_used'],1)
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')

    def test_authorized_subset_never_escalates_to_full(self):
        p=self.p;p['test']='flutter';p['test_plan']=selected(['test/dealer_test.dart'])
        seen=[]
        def fake(w,test,plan):
            seen.append(plan)
            return True,'target OK'
        with patch.object(m,'unit',side_effect=fake),patch.object(m,'review',return_value=(False,'FIX')),patch.object(m,'scan',return_value=(['test/dealer_test.dart','test/other_test.dart'],0)),patch.object(m,'snapshot'),patch.object(m,'check_candidate'):
            ok,_=m.evaluate(p,self.r,Path(p['workspace']),focused=True)
        self.assertFalse(ok)
        self.assertFalse(p['approvedReview'])
        self.assertEqual(seen,[selected(['test/dealer_test.dart'])])
        self.assertEqual([e['stage'] for e in p['testRuns']],['subset'])

    def test_failed_reviewer_diagnostic_survives_worker_failure(self):
        p=self.p
        def fail(p,d):
            p['reviewer']='FIX\\nSpecific evidence'
            raise ValueError('budget exhausted')
        with patch.object(m,'operate',side_effect=fail):
            m.worker(p,dict(op='run'))
        self.assertEqual(p['phase'],'failed')
        self.assertIn('Specific evidence',p['reviewer'])
        self.assertFalse(p['approvedReview'])

    def test_selected_failure_stops_before_reviewer(self):
        p=self.p;p['test']='flutter';p['test_plan']=selected(['test/dealer_test.dart'])
        with patch.object(m,'unit',return_value=(False,'00:03 +2 -1: test/dealer_test.dart: validation [E]')) as unit,patch.object(m,'review',side_effect=AssertionError),patch.object(m,'scan',return_value=(['test/dealer_test.dart'],0)),patch.object(m,'snapshot'):
            ok,_=m.evaluate(p,self.r,Path(p['workspace']),focused=True)
        self.assertFalse(ok)
        unit.assert_called_once()
        self.assertEqual(p['failed_targets'],['test/dealer_test.dart'])
        self.assertEqual([e['stage'] for e in p['testRuns']],['subset'])
        self.assertFalse(p['approvedReview'])

    def test_explicit_full_success_still_requires_reviewer(self):
        p=self.p;p['test']='flutter';p['test_plan']=selected(['test/dealer_test.dart'],full=True)
        with patch.object(m,'unit',return_value=(True,'OK')) as unit,patch.object(m,'review',return_value=(False,'FIX')) as review,patch.object(m,'scan',return_value=(['test/dealer_test.dart'],0)),patch.object(m,'snapshot'),patch.object(m,'check_candidate'):
            ok,_=m.evaluate(p,self.r,Path(p['workspace']),focused=True)
        self.assertFalse(ok)
        unit.assert_called_once()
        review.assert_called_once()
        self.assertEqual(p['testRuns'][0]['stage'],'full-selected')
        self.assertFalse(p['approvedReview'])


if __name__=='__main__':unittest.main()
