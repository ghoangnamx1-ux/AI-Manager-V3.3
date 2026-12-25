"""Deterministic V3.4 plan, evidence, and portable-patch validation. No subprocesses."""
import hashlib
import json
import re

SUITES = ('python', 'node', 'flutter')
CHECKLIST = ('scope', 'safety', 'regression', 'coverage')
MAX_PATCH = 500_000
SHA_RE = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
DIGEST_RE = re.compile(r'[0-9a-f]{64}')
REV_RE = re.compile(r'[A-Za-z0-9_-]{1,80}')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()

def digest_json(value):
    return digest_bytes(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf8'))

def test_path(suite, path):
    if not isinstance(path,str) or len(path)>220 or not re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*',path):
        return False
    parts=path.split('/')
    if any(p in ('.','..') or p.startswith(('-', '.')) or p.endswith('.') for p in parts):
        return False
    name=parts[-1]
    if suite=='python':
        return bool(re.fullmatch(r'test[A-Za-z0-9_]*\.py',name))
    if suite=='node':
        return bool(re.fullmatch(r'(?:test[-_.][A-Za-z0-9_.-]+|[A-Za-z0-9_.-]+[-_.](?:test|spec))\.(?:js|mjs|cjs)',name) or
            parts[0] in ('test','tests') and len(parts)>1 and re.fullmatch(r'[A-Za-z0-9_.-]+\.(?:js|mjs|cjs)',name))
    if suite=='flutter':
        return len(parts)>1 and parts[0]=='test' and bool(re.fullmatch(r'[A-Za-z0-9_]+_test\.dart',name))
    return False

def eligible(suite, files):
    return sorted({f for f in files if test_path(suite,f)})

def validate_plan(plan, suite, files):
    require(suite in SUITES and isinstance(plan,dict),'Select an explicit test plan.')
    require(set(plan)=={'scope','files','trusted_offline','full_safe'},'Invalid test plan fields.')
    require(plan['scope'] in ('subset','full') and plan['trusted_offline'] is True and type(plan['full_safe']) is bool,
            'Confirm trusted offline-compatible selected test files; no implicit full run.')
    targets=plan['files']
    require(isinstance(targets,list) and 0<len(targets)<=300 and all(isinstance(t,str) for t in targets),
            'Select 1-300 tracked test files.')
    require(len(set(targets))==len(targets) and sum(map(len,targets))<=5000,'Duplicate or oversized test list.')
    allowed=eligible(suite,files)
    require(all(t in allowed for t in targets),'Unknown, disallowed or untracked test file.')
    if plan['scope']=='full':
        require(plan['full_safe'] is True and set(targets)==set(allowed),'Full scope requires explicit safe confirmation and EVERY recognized tracked test file.')
    else:
        require(not plan['full_safe'],'Full-scope confirmation is not applicable to subset.')
    return {'scope':plan['scope'],'files':sorted(targets),'trusted_offline':True,'full_safe':plan['full_safe']}

def validate_review(raw):
    try:
        obj=json.loads(raw)
    except (ValueError,TypeError):
        return None
    if not isinstance(obj,dict) or set(obj)!={'decision','checklist','manual_checks'} or obj['decision'] not in ('PASS','FIX'):
        return None
    checks=obj['checklist']
    if not isinstance(checks,dict) or set(checks)!=set(CHECKLIST):
        return None
    for item in checks.values():
        if not isinstance(item,dict) or set(item)!={'status','evidence'} or item['status'] not in ('PASS','FIX','UNKNOWN') or not isinstance(item['evidence'],str) or not 5<=len(item['evidence'].strip())<=500:
            return None
    manual=obj['manual_checks']
    if not isinstance(manual,list) or len(manual)>10 or any(not isinstance(x,str) or not 5<=len(x.strip())<=200 for x in manual) or len(set(manual))!=len(manual):
        return None
    if obj['decision']=='PASS' and any(item['status']!='PASS' for item in checks.values()):
        return None
    return obj

def positive_test_count(suite,log):
    if suite=='python':
        count=re.findall(r'(?m)^Ran (\d{1,9}) tests? in ',log)
        summary=re.findall(r'(?m)^OK(?: \(([^\n]*)\))?\s*$',log)
        if not count or not summary:return False
        excluded=sum(int(n) for n in re.findall(r'(?:skipped|expected failures)=(\d+)',summary[-1]))
        return int(count[-1])>excluded
    if suite=='node':
        count=re.findall(r'(?m)^(?:#|ℹ) tests (\d{1,9})\s*$',log)
        passed=re.findall(r'(?m)^(?:#|ℹ) pass (\d{1,9})\s*$',log)
        return bool(count and passed and int(count[-1])>=int(passed[-1])>0)
    if suite=='flutter':
        return 'All tests passed!' in log and any(int(n)>0 for n in re.findall(r'(?m)^\d{1,3}:\d{2}(?:\.\d+)? \+(\d{1,9}):',log))
    return False

BUNDLE_KEYS={'format','origin_revision','baseline_commit','baseline_manifest_sha256','candidate_commit','candidate_tree','patch_sha256','patch'}
def make_bundle(revision,head,manifest,candidate,tree,patch):
    result=dict(format='ai-manager-v34-patch-1',origin_revision=revision,baseline_commit=head,
                baseline_manifest_sha256=manifest,candidate_commit=candidate,candidate_tree=tree,
                patch_sha256=digest_bytes(patch.encode()),patch=patch)
    result['bundle_sha256']=digest_json(result)
    return validate_bundle(result)

def validate_bundle(obj):
    require(isinstance(obj,dict) and set(obj)==BUNDLE_KEYS|{'bundle_sha256'},'Invalid bundle fields.')
    require(obj['format']=='ai-manager-v34-patch-1' and isinstance(obj['origin_revision'],str) and REV_RE.fullmatch(obj['origin_revision']),'Unknown bundle format or revision.')
    for key in ('baseline_commit','candidate_commit','candidate_tree'):
        require(isinstance(obj[key],str) and SHA_RE.fullmatch(obj[key]),'Invalid commit/tree hash.')
    for key in ('baseline_manifest_sha256','patch_sha256','bundle_sha256'):
        require(isinstance(obj[key],str) and DIGEST_RE.fullmatch(obj[key]),'Invalid SHA256.')
    require(isinstance(obj['patch'],str) and 0<len(obj['patch'].encode())<=MAX_PATCH and '\x00' not in obj['patch'],'Invalid patch size.')
    patch=obj['patch']
    require('GIT binary patch' not in patch and 'Binary files ' not in patch and not re.search(r'(?m)^(?:deleted file mode|old mode|new mode|rename from|rename to|copy from|copy to|new file mode (?!100644$))',patch),'Only text changes/new regular files; no deletes, renames or mode changes.')
    require(digest_bytes(patch.encode())==obj['patch_sha256'],'Patch checksum mismatch.')
    require(digest_json({k:v for k,v in obj.items() if k!='bundle_sha256'})==obj['bundle_sha256'],'Bundle checksum mismatch.')
    return obj
