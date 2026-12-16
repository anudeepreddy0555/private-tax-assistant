import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root/'python_app'))
from test_documents import cases, base

def run(payload):
    return json.loads(subprocess.check_output(['bash',str(root/'container/run.sh')],input=json.dumps(payload).encode()))

extras=[]
for kind,raw,expected in cases:
    result=run({'document':raw})
    assert result['kind']==kind and expected in result['boxed'],kind
    if kind!='W-2':
        extras.append({'kind':kind,'values':json.loads(result['fields'])})
    print(kind,'passed')
assert '1099-INT' in run(dict(base,extras=extras))['public']
broker=run(dict(document='2025 Tax Reporting Statement\nForm 1099-B\nProceeds Cost basis Wash sale loss disallowed Net gain or loss\nGrand total $5,100.00 $5,300.00 $25.00 ($175.00)'))
assert broker['kind']=='1099-B' and broker['year']=='2025'
fields=json.loads(broker['fields'])
assert fields['Reported net gain or loss']=='-175.00'
assert 'loss of' in run(dict(base,extras=[dict(kind='1099-B',values=fields)]))['summary']
assert run(dict(document='2025 Tax Reporting Statement\nBox 1d: $315.00',formType='1099-B'))['kind']=='1099-B'
print('1099-B offline summary and manual classification passed')
terms=run(dict(document='2025 Tax Reporting Statement\nForm 1099-B\nShort-term gain or loss: $150.00\nLong-term capital loss: $20.00\n4 Federal income tax withheld $15.00'))
summary=run(dict(base,incomeOnly=True,rounded=False,extras=[dict(kind=terms['kind'],values=json.loads(terms['fields']))]))['summary']
assert '130.00' in summary and '15.00' in summary and 'Short-term' in summary and 'Long-term' in summary
print('Income and withholding passed')
