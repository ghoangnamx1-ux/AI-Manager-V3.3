"""V3.2 regressions. No external AI, network, real device or live project."""
import json, os, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch
import manager as m
from test_helpers34 import selected,review_reply
import process_runner as pr

class TreeTests(unittest.TestCase):
    def test_stdin_stdout_and_stderr(self):
        p=pr.run([sys.executable,'-c',
          "import sys; print(sys.stdin.read()); print('stderr',file=sys.stderr)"],
          stdin=b'data',timeout=5)
        self.assertEqual(p.returncode,0)
        self.assertEqual(p.stdout.strip(),b'data')
        self.assertEqual(p.stderr.strip(),b'stderr')
    def test_timeout_kills_grandchildren_not_unrelated(self):
        with tempfile.TemporaryDirectory() as t:
            w=Path(t); ready=w/'ready'; bad=w/'orphan'; good=w/'unrelated'
            child="import pathlib,time,sys; pathlib.Path(sys.argv[1]).write_text('ready'); time.sleep(3); pathlib.Path(sys.argv[2]).write_text('unexpected')"
            wrapper="import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3]]); print('secret-output-that-must-not-be-live',flush=True); time.sleep(30)"
            unrelated=subprocess.Popen([sys.executable,'-c',
                "import pathlib,sys,time; time.sleep(2.2); pathlib.Path(sys.argv[1]).write_text('ok')",str(good)])
            progress=[]; started=time.monotonic()
            try:
                with self.assertRaises(pr.ProcessDeadline):
                    pr.run([sys.executable,'-c',wrapper,child,str(ready),str(bad)],timeout=1.5,
                           label='Test Flutter',progress=progress.append)
                self.assertLess(time.monotonic()-started,6)
                self.assertTrue(ready.is_file(),'test must prove the descendant started')
                unrelated.wait(timeout=5)
                self.assertTrue(good.is_file(),'unrelated process was not killed')
                time.sleep(max(0,3.8-(time.monotonic()-started)))
                self.assertFalse(bad.exists(),'orphan escaped the job')
                self.assertTrue(any('timeout' in s for s in progress))
                self.assertNotIn('secret-output',' '.join(progress))
            finally:
                if unrelated.poll() is None: unrelated.kill(); unrelated.wait()
    def test_wrapper_exits_with_inherited_output_handles(self):
        with tempfile.TemporaryDirectory() as t:
            w=Path(t); ready=w/'ready'; bad=w/'orphan'
            child="import pathlib,time,sys; pathlib.Path(sys.argv[1]).write_text('ready'); time.sleep(2); pathlib.Path(sys.argv[2]).write_text('unexpected')"
            wrapper="import subprocess,sys,time,pathlib; subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2],sys.argv[3]]); p=pathlib.Path(sys.argv[2]); deadline=time.monotonic()+2; exec('while not p.exists() and time.monotonic()<deadline:\\n time.sleep(.02)'); print('done')"
            at=time.monotonic()
            r=pr.run([sys.executable,'-c',wrapper,child,str(ready),str(bad)],timeout=4)
            self.assertEqual(r.returncode,0)
            self.assertIn(b'done',r.stdout)
            self.assertTrue(ready.exists())
            self.assertLess(time.monotonic()-at,2.5)
            time.sleep(2.3)
            self.assertFalse(bad.exists())

    @unittest.skipUnless(os.name=='nt','Windows command wrapper')
    def test_cmd_wrapper_timeout(self):
        with tempfile.TemporaryDirectory() as t:
            w=Path(t)
            ready=w/'ready';bad=w/'orphan'
            f=w/'worker.py'
            f.write_text("import pathlib,time\npathlib.Path('ready').write_text('yes')\ntime.sleep(2.5)\npathlib.Path('orphan').write_text('unexpected')\n")
            batch=w/'worker.cmd'
            batch.write_text('@echo off\n"'+sys.executable+'" worker.py\n')
            with self.assertRaises(pr.ProcessDeadline):
                pr.run([str(batch)],cwd=w,timeout=1.2,label='Windows wrapper')
            self.assertTrue(ready.exists())
            time.sleep(2.7)
            self.assertFalse(bad.exists())
    def test_output_limit(self):
        with patch.object(pr,'MAX_CAPTURE',100):
            with self.assertRaises(pr.ProcessOutputLimit):
                pr.run([sys.executable,'-c','print("x"*300)'],timeout=5)

    def test_progress_does_not_include_arbitrary_output(self):
        p=pr.safe_progress('Test Flutter',4,231,b'00:05 +101 -2: private test detail\npassword=test-credential\n')
        self.assertIn('+101 -2',p)
        self.assertNotIn('credential',p)
        self.assertNotIn('private test',p)

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup);self.w=Path(temp.name)
        for name,new in [('projects',{}),('models',['demo']),('DATA',self.w/'data'),('busy','')]:
            change=patch.object(m,name,new);change.start();self.addCleanup(change.stop)
        self.r=self.w/'sample';self.r.mkdir()
        file=self.r/'a.py';file.write_text('value=0\n')
        (self.r/'test_a.py').write_text('import unittest,a\nclass Test(unittest.TestCase):\n def test_a(self): self.assertEqual(a.value,1)\n')
        (self.r/'test_excluded.py').write_text('raise RuntimeError("Unselected fixture must not run")\n')
        m.git(self.r,'init','-q');m.git(self.r,'add','.')
        m.git(self.r,'-c','user.name=QA','-c','user.email=a@b.co','commit','-qm','base')
        self.key=m.api(dict(op='scan',root=str(self.r)))['root'];self.p=m.projects[self.key]
        self.p.update(revision='resume32',phase='working',attempt=1,budget=1,goal='test',model='demo',test='python',
                      report='',reviewer='',logs='',repairLog=[],test_plan=selected(['test_a.py']))
        w=self.w/'draft';m.snapshot(self.r,w,self.p['files']);(w/'a.py').write_text('value=1\n')
        m.branch_copy(self.p,self.r,m.patch(w,self.r,self.p['files']),attempt=1)
    def test_deadline_is_failed_and_retry_keeps_exact_candidate(self):
        p=self.p; old=(p['revision'],p['candidate'],p['workspace'],p['diff'],p['attempt'])
        d=dict(op='test',revision=p['revision'],candidate=p['candidate'],review_after=True)
        with patch.object(m,'scan',return_value=(['test_a.py'],0)),patch.object(m,'cmd',side_effect=pr.ProcessDeadline('Test Python',.1)):
            ok,log=m.unit(self.r,'python',selected(['test_a.py']))
        self.assertFalse(ok);self.assertIn('timeout',log)
        with patch.object(m,'unit',return_value=(False,log)),patch.object(m,'review',side_effect=AssertionError):
            m.worker(p,d)
        self.assertEqual(p['phase'],'failed')
        self.assertFalse(p['approvedReview'])
        self.assertEqual((p['revision'],p['candidate'],p['workspace'],p['diff'],p['attempt']),old)
        self.assertIn('timeout',p['logs'])
        self.assertFalse(m.busy)
        with patch.object(m,'unit',return_value=(True,'ok')),patch.object(m,'ai',return_value=review_reply()):
            m.worker(p,d)
        self.assertEqual(p['phase'],'review')
        self.assertTrue(p['approvedReview'])
        self.assertEqual((p['revision'],p['candidate'],p['workspace'],p['diff'],p['attempt']),old)
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')
    def test_unexpected_test_exception_fails_pending(self):
        p=self.p
        with patch.object(m,'evaluate',side_effect=RuntimeError('synthetic lock error')):
            m.worker(p,dict(op='test',revision=p['revision'],candidate=p['candidate']))
        self.assertEqual(p['phase'],'failed')
        self.assertFalse(p['approvedReview'])
        self.assertIn('synthetic lock error',p['status'])
        self.assertIsNone(p['active'])
        self.assertEqual(json.loads((m.DATA/'state.json').read_text(encoding='utf8'))[self.key]['phase'],'failed')
    def test_restart_preserves_identity_and_never_runs_anything(self):
        p=self.p; old=p['candidate'];p.update(active={'op':'repair'},approvedReview=True)
        m.save()
        raw=json.loads((m.DATA/'state.json').read_text(encoding='utf8'))
        with patch.object(m,'ai',side_effect=AssertionError),patch.object(m,'unit',side_effect=AssertionError):
            recovered=m.recover_projects(raw)[self.key]
        self.assertEqual(recovered['phase'],'failed')
        self.assertEqual(recovered['candidate'],old)
        self.assertFalse(recovered['approvedReview'])
        self.assertIsNone(recovered['active'])
        self.assertEqual(m.check_candidate(recovered,self.r),Path(p['workspace']))
        # Altered candidate cannot pass even after restart.
        (Path(p['workspace'])/'a.py').write_text('tampered\n')
        with self.assertRaises(ValueError):m.check_candidate(recovered,self.r)
    def test_interrupted_source_write_is_blocked(self):
        p=self.p;p.update(active={'op':'apply'},source_mutation_started='apply',approvedReview=True)
        m.recover_projects(m.projects)
        self.assertEqual(p['phase'],'blocked');self.assertTrue(p['recovery_required'])
        self.assertFalse(p['approvedReview'])
        with self.assertRaises(ValueError):m.api(dict(op='scan',root=str(self.r)))
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')

    def test_failed_repair_consumes_budget_and_preserves_candidate(self):
        p=self.p;old=p['candidate'];p['phase']='failed'
        d=dict(op='repair',revision=p['revision'],candidate=p['candidate'])
        with patch.object(m,'ai',side_effect=pr.ProcessDeadline('AI Developer',.1)) as ai:
            m.worker(p,d)
            self.assertEqual(ai.call_count,1)
            m.worker(p,d)
            self.assertEqual(ai.call_count,1)
        self.assertEqual(p['repairs_used'],1)
        self.assertEqual(p['candidate'],old)
        self.assertEqual(p['phase'],'failed')
        self.assertEqual((self.r/'a.py').read_text(),'value=0\n')

    def test_dispatch_checkpoint_before_worker(self):
        p=self.p
        # Don't launch any worker; verify exact active revision/candidate was persisted at API dispatch.
        with patch.object(threading.Thread,'start'):
            m.api(dict(op='test',root=self.key,revision=p['revision'],candidate=p['candidate']))
        disk=json.loads((m.DATA/'state.json').read_text(encoding='utf8'))[self.key]
        self.assertEqual(disk['active']['op'],'test')
        self.assertEqual(disk['active']['revision'],p['revision'])
        self.assertEqual(disk['active']['candidate'],p['candidate'])
        self.assertEqual(disk['live_log'],[])

if __name__=='__main__': unittest.main()

