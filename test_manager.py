import tempfile, unittest, threading
from pathlib import Path
from unittest.mock import patch
import manager as m
from test_helpers34 import selected,review_reply

class Scenario(unittest.TestCase):
 def test_server(self):
    import http.client,json
    with m.ThreadingHTTPServer(('127.0.0.1',0),m.Handler) as server:
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            c=http.client.HTTPConnection(*server.server_address,timeout=5)
            headers={'Host':m.URL[7:],'Origin':m.URL}
            c.request('GET','/',headers=headers)
            self.assertIn(b'Leader Manager',c.getresponse().read())
            for key,status in [('bad',403),(m.TOKEN,200)]:
                headers['X-Key']=key
                c.request('POST','/api',json.dumps(dict(op='state')),headers)
                r=c.getresponse();self.assertEqual(r.status,status);r.read()
            c.close()
        finally:server.shutdown();t.join()

 def test_windows_newlines(self):
    with tempfile.TemporaryDirectory() as t:
        r=Path(t)
        m.git(r,'init','-q')
        m.git(r,'config','core.autocrlf','true')
        f=r/'x.py';f.write_bytes(b'x=42\r\n')
        m.git(r,'-c','core.autocrlf=true','add','.')
        m.git(r,'-c','user.name=Demo','-c','user.email=test@example.invalid','commit','-qm','base')
        f.write_bytes(b'x=42\r\n')
        self.assertTrue(m.clean(r))
        f.write_bytes(b'x=41\r\n')
        with self.assertRaises(ValueError):m.clean(r)

 def test_equal_size(self):
    import os
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);w=root/'copy';w.mkdir()
        f=root/'same.txt';f.write_bytes(b'abc')
        other=w/'same.txt';other.write_bytes(b'def')
        stamp=f.stat().st_mtime_ns
        os.utime(other,ns=(stamp,stamp))
        diff=m.patch(w,root,['same.txt'])
        self.assertIn('+def',diff)
        self.assertIn('-abc',diff)
        self.assertEqual(f.read_bytes(),b'abc')
 def test_plan(self):
    self.assertFalse(m.valid_plan('Waiting for the subagent'))
    self.assertFalse(m.valid_plan('Developer: sửa lỗi'))
    self.assertTrue(m.valid_plan('\n'.join(r+': kiểm tra' for r in m.ROLES)))
 def test_cycle(self):
    with tempfile.TemporaryDirectory() as t:
        r=Path(t)/'sample';r.mkdir()
        m.DATA=Path(t)/'data';m.models=['fake']
        (r/'maths.py').write_text('a=0\n')
        (r/'test_a.py').write_text('import unittest,maths\nclass Test(unittest.TestCase):\n def test_a(self):self.assertEqual(maths.a,2)\n')
        (r/'.env').write_text('EXAMPLE=demo')
        m.git(r,'init','-q');m.git(r,'add','.')
        m.git(r,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base')
        m.api(dict(op='scan',root=str(r)))
        p=m.projects[str(r.resolve())]
        self.assertNotIn('.env',p['files'])
        p.update(revision='test1234')
        barrier=threading.Barrier(4,timeout=15)
        def fake(w,model,role,goal,edit=False):
            self.assertFalse((w/'.env').exists())
            if role=='Independent Reviewer':return review_reply()
            if role in m.ROLES and 'Sửa lỗi kiểm thử' not in goal: barrier.wait()
            if edit:
                (w/'maths.py').write_text('a=2\n' if 'Sửa lỗi kiểm thử' in goal else 'a=1\n')
                (w/'guide.md').write_text('sample\n')
            if edit:
                m.git(w,'add','.')
                m.git(w,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','agent')
            return '\n'.join(r+': example' for r in m.ROLES) if role=='AI Manager' else 'example'
        d=dict(op='run',goal='test',model='fake',test='python',parallel=True,auto=True,test_plan=selected(['test_a.py']))
        with patch.object(m,'ai',fake):
            m.operate(p,d)
        self.assertEqual(p['phase'],'review')
        self.assertEqual(set(p['timing']),set(m.ROLES))
        self.assertLessEqual(max(t[0] for t in p['timing'].values()),min(t[1] for t in p['timing'].values()))
        self.assertIn('FAILED',p['logs']);self.assertIn('OK',p['logs'])
        self.assertEqual((r/'maths.py').read_text(),'a=0\n')
        (r/'extra').write_text('new')
        with self.assertRaises(ValueError):m.operate(p,dict(op='apply',revision='test1234',candidate=p['candidate'],owner_approved=True,ack_subset=True))
        (r/'extra').unlink()
        with self.assertRaises(ValueError):m.operate(p,dict(op='apply',revision='stale'))
        m.operate(p,dict(op='apply',revision='test1234',candidate=p['candidate'],owner_approved=True,ack_subset=True))
        self.assertEqual((r/'maths.py').read_text(),'a=2\n')
        (r/'maths.py').write_text('a=9\n')
        with self.assertRaises(ValueError):m.operate(p,dict(op='restore',revision=p['revision']))
        (r/'maths.py').write_text('a=2\n')
        m.operate(p,dict(op='restore',revision=p['revision']))
        self.assertFalse((r/'guide.md').exists())
        self.assertEqual(m.clean(r),p['head'])
        def sequential(w,model,role,goal,edit=False):
            if role=='Independent Reviewer':return review_reply()
            if edit:
                (w/'maths.py').write_text('a=2\n')
                (w/'guide.md').write_text('sample\n')
            elif role in m.ROLES:
                self.assertEqual((w/'maths.py').read_text(),'a=2\n')
                self.assertEqual((w/'guide.md').read_text(),'sample\n')
            return '\n'.join(r+': example' for r in m.ROLES) if role=='AI Manager' else 'example'
        with patch.object(m,'ai',sequential):
            m.operate(p,dict(d,parallel=False,auto=False))
        self.assertEqual(p['phase'],'pending')
        with patch.object(m,'ai',sequential):m.operate(p,dict(op='test',revision=p['revision'],review_after=True))
        self.assertEqual(p['phase'],'review')
        self.assertFalse((r/'guide.md').exists())
        for name in ['../outside','file.pem','x/.git/config','C:/test','foo:bar']:
            with self.assertRaises(ValueError):m.safe(r,name)

if __name__=='__main__': unittest.main()


