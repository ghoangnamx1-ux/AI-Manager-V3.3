import json
from policy34 import CHECKLIST

def selected(files, full=False):
    return dict(scope='full' if full else 'subset',files=list(files),trusted_offline=True,full_safe=full)

def review_reply(passed=True, manual=()):
    return json.dumps(dict(decision='PASS' if passed else 'FIX',checklist={key:dict(status='PASS' if passed else 'FIX',evidence='Synthetic file check evidence') for key in CHECKLIST},manual_checks=list(manual)))
