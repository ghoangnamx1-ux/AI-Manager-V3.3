import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
import manager as m
from test_helpers34 import selected,review_reply
import android31 as a

class Check31(unittest.TestCase):
 def setUp(self):
    temp=tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.w=Path(temp.name)
    for name,new in [('projects',{}),('models',['demo']),('DATA',self.w/'data')]:
        change=patch.object(m,name,new);change.start();self.addCleanup(change.stop)
    self.r=self.w/'root'
    self.r.mkdir()
    m.git(self.r,'init','-q')
    (self.r/'x.py').write_text('value=0\n')
    (self.r/'test_x.py').write_text('# synthetic selected test fixture\n')
    m.git(self.r,'add','.')
    m.git(self.r,'-c','user.name=QA','-c','user.email=a@b.co','commit','-qm','baseline')
    self.key=m.api(dict(op='scan',root=str(self.r)))['root']
    self.p=m.projects[self.key]
    self.p.update(revision='sample',phase='working')
 def task(self,budget):
    return dict(op='run',goal='value',model='demo',test='python',auto=True,repairs=budget,parallel=True,test_plan=selected(['test_x.py']))
 def answer(self,w,model,role,goal,edit=False):
    if role=='AI Manager':return '\n'.join(r+': inspect files' for r in m.ROLES)
    if edit:
        f=w/'x.py'
        f.write_text('value='+str(int(f.read_text().split('=')[1])+1)+'\n')
    if role=='Independent Reviewer':
        self.assertTrue((w/'.v34-changes.txt').is_file())
        return review_reply((w/'x.py').read_text().strip()=='value=3')
    return 'done'
 def test_two_repair_cycles(self):
    with patch.object(m,'ai',self.answer),patch.object(m,'unit',return_value=(True,'ok')):
        m.operate(self.p,self.task(2))
    self.assertEqual((self.p['phase'],self.p['attempt']),('review',3))
    self.assertEqual(len(self.p['repairLog']),2)
    w=Path(self.p['workspace'])
    self.assertEqual(m.git(w,'branch','--show-current').strip(),b'v34/sample')
    self.assertEqual((self.r/'x.py').read_text(),'value=0\n')
    with self.assertRaises(ValueError):m.operate(self.p,dict(op='apply',revision='sample',candidate='bad'))
    (w/'x.py').write_text('unknown')
    with self.assertRaises(ValueError):m.check_candidate(self.p,self.r)
 def test_review_blocks_and_budget(self):
    with patch.object(m,'ai',self.answer),patch.object(m,'unit',return_value=(True,'ok')):
        m.worker(self.p,self.task(1))
    self.assertEqual(self.p['phase'],'failed')
    self.assertEqual(self.p['attempt'],2)
    with self.assertRaises(ValueError):m.operate(self.p,dict(op='repair',revision='sample'))
    m.operate(self.p,dict(op='reject',revision='sample'))
    self.assertEqual(self.p['phase'],'rejected')
 def test_notes(self):
    m.api(dict(op='memory',root=self.key,memory='local only'))
    self.assertIn('local only',m.context(self.p))
    self.assertIn('local only',json.loads((m.DATA/'state.json').read_text(encoding='utf8'))[self.key]['memory'])
    self.assertNotIn('local only',m.context({}))
 def test_inspection(self):
    xml='<?xml version="1.0"?><hierarchy><node package="'+a.pkg+'" bounds="[0,0][100,80]" text="Sổ"/></hierarchy>'
    self.assertFalse(a.inspect_ui(xml,100,80)['issues'])
    self.assertTrue(a.inspect_ui(xml,99,80)['issues'])
    self.assertTrue(a.inspect_ui(xml.replace('Sổ','ErrorWidget'),100,80)['issues'])
    self.assertTrue(a.inspect_ui(xml.replace(a.pkg,'foreign'),100,80)['issues'])
 def test_no_install_pro(self):
    item=dict(file='test.apk',sha='known',commit='reviewed')
    p=dict(artifacts={'TEST':item},candidate='reviewed')
    with patch.object(a,'devices',return_value=[dict(serial='usb',state='device')]),patch.object(a,'run',return_value='0') as calls,patch.object(a,'verify_apk',return_value='known'):
        with self.assertRaises(ValueError):a.perform(p,dict(op='install',serial='usb',sha='known',edition='Pro'))
        with self.assertRaises(ValueError):a.perform(p,dict(op='install',serial='usb',sha='stale',edition='TEST'))
        self.assertTrue(all('install' not in c.args for c in calls.call_args_list))
