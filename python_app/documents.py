"""Local form detection. Only fixed labels and validated amounts leave this module."""
import json
import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from jurisdictions import state_summary
from privacy import extract
from refund import parse, report, statuses, tables

W2 = 'W-2'
PROPERTY = 'Property tax'
MORTGAGE = '1098'
INTEREST = '1099-INT'
GIFT = 'Charitable receipt'

# The description is also the only field name allowed in the public prompt.
SCHEMA = {
    PROPERTY: {
        'Tax billed': r'(?:total )?(?:(?:real estate|property) )?tax(?:es)? (?:billed|levied|assessed)|total (?:annual )?(?:property )?tax(?:es)?',
        'Tax paid': r'(?:total )?(?:(?:real estate|property) )?tax(?:es)? paid|(?:total )?(?:amount paid|payments received)',
        'Balance due': r'(?:outstanding |remaining |unpaid )?balance(?: due)?|(?:total )?amount due',
        'Assessed value': r'(?:total )?assessed (?:property )?value|total assessment',
        'Land value': r'(?:assessed )?land(?: value)?',
        'Improvement value': r'(?:assessed )?improvements?(?: value)?',
    },
    MORTGAGE: {
        'Box 1 · Mortgage interest': r'mortgage interest(?: received(?: from (?:payer(?:\(s\))?\s*/\s*)?borrower(?:\(s\))?)?| paid)?\s*\*?',
        'Box 2 · Outstanding principal': r'outstanding mortgage principal',
        'Box 4 · Interest refund': r'refund of overpaid interest',
        'Box 5 · Mortgage insurance premiums': r'mortgage insurance premiums?',
        'Box 6 · Points paid': r'points paid(?: on purchase of principal residence)?',
        'Property tax paid': r'(?:real estate|property) tax(?:es)? paid',
    },
    INTEREST: {
        'Box 1 · Interest income': r'interest income',
        'Box 2 · Early withdrawal penalty': r'early withdrawal penalty',
        'Box 3 · Treasury and savings bond interest': r'interest on (?:u\.?s\.? )?savings bonds and (?:treas\.?|treasury) obligations',
        'Box 4 · Federal withholding': r'federal income tax withheld',
        'Box 8 · Tax-exempt interest': r'tax[- ]exempt interest',
    },
    GIFT: {
        'Donation amount': r'(?:total |cash |charitable )?(?:gift|donation|contribution)(?: amount| received|s)?|amount (?:donated|contributed|received)|amount',
        'Goods or services received': r'(?:fair market )?value of goods (?:and|or) services(?: received)?',
    },
}

WITHHELD={'Box 4 · Federal withholding':r'federal (?:income )?tax withheld'}
SCHEMA.update({
    '1099-DIV':{
        'Box 1a · Ordinary dividends':r'(?:total )?ordinary dividends',
        'Box 1b · Qualified dividends':r'qualified dividends',
        'Box 2a · Capital gain distributions':r'(?:total )?capital gain (?:distributions?|distr\.?)',
        'Box 3 · Nondividend distributions':r'non[- ]?dividend distributions',
        'Box 5 · Section 199A dividends':r'(?:section|sec\.?) 199a dividends',
        'Box 7 · Foreign tax paid':r'foreign tax paid',
        'Box 12 · Exempt-interest dividends':r'exempt[- ]interest dividends',**WITHHELD},
    '1099-B':{
        'Box 1d · Proceeds':r'(?:total )?(?:sales )?proceeds',
        'Box 1e · Cost or other basis':r'(?:total )?cost (?:or other )?basis',
        'Box 1g · Wash sale loss disallowed':r'wash sale loss disallowed',**WITHHELD},
    '1099-NEC':{'Box 1 · Nonemployee compensation':r'non[- ]?employee compensation',**WITHHELD},
    '1099-MISC':{'Box 1 · Rents':r'rents','Box 2 · Royalties':r'royalties','Box 3 · Other income':r'other income',**WITHHELD},
    '1099-R':{'Box 1 · Gross distribution':r'gross distribution','Box 2a · Taxable amount':r'taxable amount',**WITHHELD},
    '1099-G':{'Box 1 · Unemployment compensation':r'unemployment compensation','Box 2 · State or local refunds':r'state or local income tax refunds,? credits,? or offsets',**WITHHELD},
    '1099-K':{'Box 1a · Gross payments':r'gross amount of payment card and third party network transactions',**WITHHELD},
})
# Common consolidated brokerage summaries. Only explicitly named aggregate
# rows can override the named fields. Never infer column meanings by position alone.
BROKER='1099-B'
PROCEEDS,BASIS,WASH,FEDERAL=SCHEMA[BROKER]
GAIN='Reported net gain or loss'
SHORT='Short-term gain or loss'
LONG='Long-term gain or loss'
BROKER_TITLE=r'proceeds from broker and barter exchange|summary of proceeds,? (?:gains|gain)|summary of (?:sales|broker transactions)|short.term transactions for which basis'
COL=re.compile(r'(?i)\b(proceeds|cost(?: or other)?(?:/other)? basis|cost or other basis|market discount|wash[- ]sale(?: loss)?(?: disallowed)?|(?:net |realized )?gain(?:s)?\s*(?:/|or|and)\s*(?:loss(?:es)?|\(loss\))|gain\s*\(loss\)|federal (?:income )?tax withheld|adjustments?)')
TOKEN=re.compile(r'(?<![\d.])(?:\(?-?\$? *(?:\d{1,3}(?:,\d{3})+|\d{1,7})\.\d\d\)?)(?![\d.])')

def broker_rows(text,found):
    lines=[s.strip() for s in text.splitlines() if s.strip()]
    columns=[]
    groups={}
    explicit={}
    for i,line in enumerate(lines):
        if re.search(r'(?i)\bproceeds\b',line):
            header=' '.join(lines[i:i+5])
            header=re.split(r'(?i)\b(?:grand total|totals?|short[- ]term|long[- ]term)\b|\d+\.\d\d',header)[0]
            cols=[]
            for m in COL.finditer(header.lower()):
                title=m[0]
                cols.append(PROCEEDS if title=='proceeds' else BASIS if title.startswith('cost') else
                            WASH if title.startswith('wash') else FEDERAL if title.startswith('federal') else
                            GAIN if 'gain' in title else None)
            if PROCEEDS in cols and BASIS in cols and len(cols)==len(set(cols)):
                columns=cols
        labeled=re.fullmatch(r'(?i)(?:grand )?total (?:sales )?(proceeds|cost(?: or other)? basis|wash sale loss disallowed|federal income tax withheld)[: .]*('+MONEY+r')',line)
        if labeled:
            key={'proceeds':PROCEEDS,'cost':BASIS,'wash':WASH,'federal':FEDERAL}[labeled[1].lower().split()[0]]
            value=amount(labeled[2])
            if value is not None:
                explicit.setdefault(key,set()).add(value)
        simple=re.fullmatch(r'(?i)(?:total )?(?:net )?(short|long)[- ]term (?:net )?(?:capital )?(?:gain(?: or loss|/loss)?|loss)[: ]+('+TOKEN.pattern+r')',line)
        if simple:
            number=simple[2].strip().replace('$','').replace(' ','').replace(',','')
            val=Decimal(number.strip('()'))
            if number.startswith('(') or re.search(r'(?i)term (?:capital )?loss[: ]',line):
                val=-abs(val)
            found[SHORT if simple[1].lower()=='short' else LONG].add(val)
        if not columns:
            continue
        m=re.match(r'(?i)^(grand totals?|overall totals?|total all transactions|totals? (?:short|long)[- ]term|(?:short|long)[- ]term totals?|totals?)\b',line)
        if not m:
            continue
        label=m[1].lower()
        key='short' if 'short' in label else 'long' if 'long' in label else 'all' if label not in ('total','totals') else 'subtotal'
        data=line[m.end():].strip(' :|')
        for more in lines[i+1:i+1+len(columns)]:
            if len(TOKEN.findall(data))>=len(columns) or not TOKEN.fullmatch(more):
                break
            data+=' '+more
        vals=TOKEN.findall(data)
        if len(vals)!=len(columns) or TOKEN.sub('',data).strip(' |:'):
            continue
        mapped={}
        for field,token in zip(columns,vals):
            if field is None:
                continue
            token=token.strip().replace(' ','').replace('$','')
            val=Decimal(token.strip('()').replace(',',''))
            if token.startswith('('):
                val=-abs(val)
            if val>=0 or field==GAIN:
                mapped[field]=val
        groups.setdefault(key,[]).append(mapped)
    for term,key in [('short',SHORT),('long',LONG)]:
        for row in groups.get(term,[]):
            if GAIN in row:
                found[key].add(row[GAIN])
    chosen=None
    if groups.get('all'):
        chosen=groups['all']
    elif 'short' in groups and 'long' in groups and all(len(groups[k])==1 for k in ('short','long')):
        a,b=groups['short'][0],groups['long'][0]
        chosen=[{k:a[k]+b[k] for k in a.keys() & b.keys()}]
    elif set(groups)=={'subtotal'} and len(groups['subtotal'])==1:
        chosen=groups['subtotal']
    if groups or columns:
        for key in (PROCEEDS,BASIS,WASH,GAIN):
            found[key].clear()
    if chosen:
        for row in chosen:
            for key,value in row.items():
                explicit.setdefault(key,set()).add(value)
    for key,values in explicit.items():
        found[key]=values

for field in (GAIN,SHORT,LONG):
    SCHEMA[BROKER][field]=r'(?!)'
FORMS=[k for k in SCHEMA if k.startswith('1099-')]
COMBO='Consolidated 1099'
SCHEMA[COMBO]={f'{k} · {field}':'' for k in FORMS for field in SCHEMA[k]}
TAG=re.compile(r'(?i)(?<!\w)[1il][0o]99\s*[-: ]?\s*(INT|DIV|NEC|MISC|B|R|G|K|[1l]NT)\b')
def form_kind(m):
    return '1099-'+re.sub(r'^[1L]NT$','INT',m[1].upper())

def read_1099(text,pages,override):
    tags=list(TAG.finditer(text))
    kinds={form_kind(m) for m in tags}
    if re.search(r'(?im)^total[s]? (?:short|long)[- ]term\b',text) or re.search(r'(?im)^(?:total )?(?:short|long)[- ]term (?:totals?|(?:net )?(?:capital )?gain(?: or loss|/loss)?)\b',text) or re.search(BROKER_TITLE+r'|\b(?:box )?1d[. :\-]+proceeds\b',text,re.I):
        kinds.add(BROKER)
    if override in FORMS:
        return override,fields_for(override,text,pages)
    if re.search(r'(?i)\b(?:W-2|1098)\b',text) and kinds:
        return None,None
    if len(kinds)==1:
        kind=kinds.pop()
        return kind,fields_for(kind,text,pages)
    if kinds:
        found={}
        # Box numbers only have meaning within their own section.
        for index,tag in enumerate(tags):
            kind=form_kind(tag)
            segment=text[tag.end():tags[index+1].start() if index+1<len(tags) else len(text)]
            segment=re.split(r'(?i)\b1099\s*-\s*[a-z]+',segment)[0]
            for key,values in fields_for(kind,segment,None).items():
                found.setdefault(f'{kind} · {key}',set()).update(values)
        if BROKER in kinds:
            aggregate={key:set() for key in SCHEMA[BROKER]}
            broker_rows(text,aggregate)
            for field,values in aggregate.items():
                found.setdefault(BROKER+' · '+field,set()).update(values)
        for key in (SHORT,LONG,FEDERAL):
            found.setdefault(BROKER+' · '+key,set())
        return COMBO,found
    return None,None

def detect(text):
    patterns = {
        W2:r'\bw[- ]?2\b|wage and tax statement|wages,? tips,? (?:other )?compensation',
        MORTGAGE:r'\b1098\b(?!\s*-\s*[a-z])|mortgage interest statement',
        INTEREST:r'\b1099\s*[- ]?\s*int\b',
        PROPERTY:r'(?:real estate|property) tax(?:es)? (?:statement|bill|receipt|notice|payment|summary)|tax collector.*parcel',
        GIFT:r'(?:donation|contribution|charitable (?:gift|donation)|gift) (?:receipt|acknowledg(?:e)?ment)|charitable (?:donation|contribution)|thank you for your (?:generous )?(?:gift|donation|contribution)',
    }
    kinds = [kind for kind,pattern in patterns.items() if re.search(pattern,text,re.I)]
    if len(kinds)==1:
        return kinds[0]
    if kinds or re.search(r'\b(?:1098|1099|w-2)\b',text,re.I):
        return None
    if re.search(r'\b(?:property|real estate) tax(?:es)?\b',text,re.I):
        return PROPERTY
    if re.search(r'\binterest income\b',text,re.I):
        return INTEREST
    if re.search(r'\b(?:salary|wages|federal income tax withheld|box 1\b.*box 2\b)',text,re.I|re.S):
        return W2
    return None

MONEY = r'(?:\$\s*)?(?:[0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,7})(?:\.[0-9]{2})?'
def amount(raw):
    raw = raw.strip()
    if not re.fullmatch(MONEY,raw):
        return None
    if raw.isdigit() and (len(raw)>=5 or 1900<=int(raw)<=2100 or 1<=int(raw)<=19):
        return None
    try:
        return parse(raw.replace(' ',''))
    except ValueError:
        return None

# Bound the search at adjacent boxes, including non-financial boxes (dates, IDs).
MORTGAGE_HEAD = re.compile(
    r'^(?:box\s*)?(?P<num>1[01]|[1-9])[\s.:)-]*'
    r'(?P<title>mortgage interest|outstanding mortgage|mortgage origination|refund of|'
    r'mortgage insurance|points paid|if address|address or|number of|other\b|mortgage acquisition)',re.I)
MORTGAGE_VALUE = re.compile(r'^(?:\$\s*)?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,7})\.[0-9]{2}$')

def mortgage_layout(pages,found):
    labels={key.split()[1]:key for key in found if key.startswith('Box ')}
    for page in pages:
        rows=[]
        for word in sorted(page,key=lambda w:w[2]):
            if not rows or word[2]-rows[-1][0][2] > .55*min(word[3],rows[-1][0][3]):
                rows.append([])
            rows[-1].append(word)
        for row in rows:
            row.sort(key=lambda w:w[1])
        for n,row in enumerate(rows):
            heads=[]
            for k,(_,x,y,h) in enumerate(row):
                part=' '.join(w[0] for w in row[k:k+6])
                match=MORTGAGE_HEAD.match(part)
                if match and (not heads or match['num']!=heads[-1][0]):
                    heads.append((match['num'],x,y,h))
            for j,(num,x,y,h) in enumerate(heads):
                if num not in labels:
                    continue
                right=heads[j+1][1] if j+1<len(heads) else x+(39 if num in ('1','6') else 19)*h
                for below in rows[n+1:n+9]:
                    if below[0][2]-y>6*h:
                        break
                    cell=' '.join(w[0] for w in below if x-.5*h<=w[1]<right-.25*h)
                    if not cell or cell=='$':
                        continue
                    if MORTGAGE_HEAD.match(cell) or re.search(r'\b(?:ssn|tin|account|address|zip|phone|id)\b',cell,re.I):
                        break
                    if MORTGAGE_VALUE.fullmatch(cell):
                        value=amount(cell)
                        if value is not None:
                            found[labels[num]].add(value)
                        break
                    if re.search(r'\d',cell):
                        break

def mortgage_lines(lines,found,rules):
    # Support wrapped lender headings and a separate dollar-sign line.
    for i,line in enumerate(lines):
        if not re.match(r'(?i)^(?:box\s*)?[12456](?:\b|[a-z])|^(?:mortgage|outstanding|refund|points|real estate|property)\b',line):
            continue
        block=' '.join(lines[i:i+6])
        for key,rule in rules.items():
            match=rule.match(block)
            if not match:
                continue
            tail=block[match.end():].lstrip(' :=')
            value=re.match(r'(\$?\s*(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,7})\.[0-9]{2})(?=\s|$)',tail)
            if value:
                number=amount(value[1])
                if number is not None:
                    found[key].add(number)


def fields_for(kind,text,pages):
    rules = {}
    for label,pattern in SCHEMA[kind].items():
        if label.startswith('Box '):
            num = label.split()[1]
            pattern = rf'(?:(?:box )?{num}[. :]+)?(?:{pattern})|box {num}\b'
        rules[label] = re.compile(rf'^(?:{pattern})(?=[: $=]|$)',re.I)
    found = {key:set() for key in rules}
    def match_line(line):
        if kind in FORMS:
            line=re.sub(r'(?i)^((?:box\s*)?\d{1,2}[a-g]?)\s*[-–:]\s*',r'\1 ',line)
            line=re.sub(r'\.{2,}', ' ',line)
            if kind=='1099-NEC':
                line=re.sub(r'(?i)^(?:box )?1a\b','Box 1',line)
        for label,rule in rules.items():
            match = rule.match(line)
            if match:
                tail = line[match.end():].strip(' :=|')
                return label,tail
        return None,''

    # Reconstruct columns when a PDF or scan returns strings out of order.
    for page in pages or []:
        rows = []
        for word in sorted(page,key=lambda w:w[2]):
            if not rows or word[2]-rows[-1][0][2] > .5*min(word[3],rows[-1][0][3]):
                rows.append([])
            rows[-1].append(word)
        for n,row in enumerate(rows):
            row.sort(key=lambda w:w[1])
            heads=[]
            for k,word in enumerate(row):
                # Bound work per row even on malformed PDFs.
                text_part=' '.join(w[0] for w in row[k:k+14])
                label,tail=match_line(text_part)
                if label and (not heads or heads[-1][1]!=label):
                    heads.append((k,label))
            for j,(k,label) in enumerate(heads):
                end=heads[j+1][0] if j+1<len(heads) else len(row)
                _,tail=match_line(' '.join(w[0] for w in row[k:end]))
                if tail in ('','$') and n+1<len(rows):
                    left,top,h=row[k][1:]
                    right=row[end][1] if end<len(row) else left+32*h
                    below=rows[n+1]
                    if below[0][2]-top <= 3.5*h:
                        tail=' '.join(w[0] for w in sorted(below,key=lambda w:w[1])
                                      if left-h <= w[1] < right-h)
                value=amount(tail)
                if value is not None:
                    found[label].add(value)

    lines = [s.strip(' |') for s in text.splitlines() if s.strip()]
    for i,line in enumerate(lines):
        label,tail=match_line(line)
        if not label:
            continue
        # With coordinates available do not guess based on the next text line.
        if tail in ('','$') and i+1<len(lines) and not any(pages or []):
            tail += lines[i+1]
        value=amount(tail)
        if value is not None:
            found[label].add(value)
    if kind in FORMS:
        for i,line in enumerate(lines):
            # Join wrapped labels, but never cross a different heading.
            block=' '.join(lines[i:i+4])
            key,tail=match_line(block)
            if not key:
                continue
            hit=re.match(r'(\$? *(?:\d{1,3}(?:,\d{3})+|\d{1,7})\.\d\d)(?=\s|$)',tail)
            if hit and (not any(pages or []) or re.search(r'\d\.\d\d',line)):
                value=amount(hit[1])
                if value is not None:
                    found[key].add(value)
    if kind==BROKER:
        broker_rows(text,found)
    if kind==MORTGAGE:
        if any(pages or []):
            mortgage_layout(pages,found)
        else:
            mortgage_lines(lines,found,rules)
    return found

def read_document(raw,pages=None,override=None):
    text = unicodedata.normalize('NFKC',raw).translate(str.maketrans('‐‑–—','----'))
    text = re.sub(r'(?i)\b1[0o]99\s*[- ]\s*8\b(?=.{0,30}proceeds)', '1099-B',text)
    text = re.sub(r'[^\S\n]+',' ',text.replace('\r\n','\n').replace('\r','\n'))
    kind,found=read_1099(text,pages,override)
    if not kind:
        kind = detect(text)
    if kind=='1099-DIV' and not any(found.values()) and not override and re.search(r'(?i)\bbox 1\s+\$?\d',text):
        return dict(kind='1099-DIV · Verify subtype',boxed='Box 1a and Box 1b need separate values. Choose the type to enter them.')
    if not kind:
        return dict(kind='Unrecognized or mixed',boxed='Use one supported form per file. No values imported.')
    if kind==W2:
        return dict(kind=W2,**extract(text,pages))
    if found is None:
        found = fields_for(kind,text,pages)
    values = {key:f'{next(iter(nums)):.2f}' if len(nums)==1 else '' for key,nums in found.items()}
    conflicts = [key for key,nums in found.items() if len(nums)>1]
    summary = [f'{key}: \u0024{Decimal(v):,.2f}' for key,v in values.items() if v]
    summary += [f'{key}: conflicting values, check original' for key in conflicts]
    if kind in (BROKER,COMBO):
        summary.append('Check against the broker summary. Use annual totals only. Blank fields need review.')
    if kind==MORTGAGE and not summary:
        summary.append("No labeled amounts matched. Try Import with OCR on the same PDF, or enter the amounts below.")
    return dict(kind=kind,boxed='\n'.join(summary) or 'No clear amounts. Enter verified values below.',
                fields=json.dumps(values))

def income_overview(request,totals,display,approx):
    income={}
    federal=[]
    missing=False
    notes=[]
    def add(label,value):
        if value is not None:
            income[label]=income.get(label,Decimal(0))+value
    if W2 in totals:
        wages,held=totals[W2].values()
        add('Wages',wages)
        if wages is None:
            notes.append('Wages unavailable')
        if held is not None:
            federal.append(held)
        else:
            missing=True
    for item in request.get('extras',[]):
        for form in FORMS:
            if item['kind'] not in (form,COMBO):
                continue
            prefix=form+' · ' if item['kind']==COMBO else ''
            fields={k:item['values'][prefix+k].strip() for k in SCHEMA[form] if prefix+k in item['values']}
            if not fields or (form==BROKER and item['kind']==COMBO and not any(fields.values()) and prefix+PROCEEDS not in item['values']):
                continue
            def get(key):
                raw=fields.get(key,'')
                if not raw:
                    return None
                return -parse(raw[1:]) if raw.startswith('-') else parse(raw)
            held=get(FEDERAL)
            if held is None:
                missing=True
            else:
                federal.append(held)
            if form==BROKER:
                st,lt,net=map(get,(SHORT,LONG,GAIN))
                if st is not None and lt is not None:
                    if net is not None and st+lt!=net:
                        notes.append('Broker totals disagree. Verify the gain or loss before including it.')
                        continue
                    add('Short-term gain or loss',st)
                    add('Long-term gain or loss',lt)
                elif net is not None:
                    add('Net trading gain or loss (term split incomplete)',net)
                    notes.append('Verify the missing holding period breakdown.')
                else:
                    add('Short-term gain or loss',st)
                    add('Long-term gain or loss',lt)
                    notes.append('Missing brokerage gain or loss. Verify both terms.')
            elif form=='1099-DIV':
                ordinary=get('Box 1a · Ordinary dividends')
                add('Ordinary dividends (includes qualified)',ordinary)
                add('Capital gain distributions',get('Box 2a · Capital gain distributions'))
                if ordinary is None and get('Box 1b · Qualified dividends') is not None:
                    notes.append('Verify total ordinary dividends.')
            elif form==INTEREST:
                add('Interest',get('Box 1 · Interest income'))
                add('Treasury and savings bond interest',get('Box 3 · Treasury and savings bond interest'))
            elif form=='1099-NEC':
                add('Nonemployee compensation',get('Box 1 · Nonemployee compensation'))
            elif form=='1099-MISC':
                for key in SCHEMA[form]:
                    if key!=FEDERAL:
                        add(key.split(' · ')[1],get(key))
            elif form=='1099-G':
                add('Unemployment compensation',get('Box 1 · Unemployment compensation'))
            elif form=='1099-R':
                add('Taxable distributions',get('Box 2a · Taxable amount'))
    if not income and not federal and not missing:
        return ''
    def money(x):
        if x<0:
            return '−'+display(-x,approx)
        return display(x,approx)
    lines=['Income and withholding · '+request['year']]
    lines.extend(f'{key} — {money(value)}' for key,value in income.items())
    if income:
        lines.append('Reported income subtotal — '+money(sum(income.values())))
    lines.append('Federal income tax withheld — '+(money(sum(federal)) if federal else 'Not available'))
    if missing:
        lines.append('Some withholding fields are missing. Only reported amounts are included.')
    if not approx or request.get('shareStates'):
        rows=[row for row in request.get('states',[]) if row['kind'] in (W2,INTEREST)]
        known=[parse(row['amount']) for row in rows if row['amount'].strip()]
        if known:
            lines.append('Reported state income tax withheld — '+money(sum(known)))
            if federal:
                lines.append('Combined reported withholding — '+money(sum(known)+sum(federal)))
    lines.extend(dict.fromkeys(notes))
    lines.append('Reported amounts only. Excludes unreported payments, tax adjustments and final tax liability.')
    return '\n'.join(lines)

def preview(request):
    year,status,rounded = request['year'],request['status'],request['rounded']
    if year not in {str(y) for y in range(2000,2027)} or status not in statuses:
        raise ValueError('Check year and filing status.')
    totals={}
    private='No W-2 estimate. Supplemental amounts are for discussion only.'
    wages,held=request['wages'].strip(),request['held'].strip()
    partial=False
    if wages or held or request.get('hasW2'):
        totals[W2]={'Box 1 · Wages':parse(wages) if wages else None,
                    'Box 2 · Federal withholding':parse(held) if held else None}
        if not wages or not held:
            partial=True
            private='Partial summary. Verify Boxes 1 and 2 on all included W-2s to calculate a refund estimate.'
        elif year in tables:
            private='W-2 only · Excludes all supplemental documents\n'+report(year,status,wages,held,rounded)[0]
        else:
            private='Summary only. Federal estimates support 2025 and 2026.'
    for item in request.get('extras',[]):
        kind=item['kind']
        if kind not in SCHEMA:
            raise ValueError('Unsupported document.')
        amounts=totals.setdefault(kind,{})
        for key in SCHEMA[kind]:
            raw=item['values'].get(key,'').strip()
            if raw:
                value=-parse(raw[1:]) if key.endswith((GAIN,SHORT,LONG)) and raw.startswith('-') else parse(raw)
                amounts[key]=amounts.get(key,Decimal(0))+value
        if not any(item['values'].get(k,'').strip() for k in SCHEMA[kind]):
            raise ValueError('An included form has no amounts. Fill it in or uncheck Include.')
    if not totals:
        raise ValueError('Include a form with verified amounts or enter W-2 totals.')

    def display(value,approx):
        if value is None:
            return 'Not available'
        if not approx or not value:
            return f'\u0024{value:,.2f}'
        if value<0:
            return 'loss of '+display(-value,approx)
        if value<5:
            return 'under $5'
        unit=Decimal('1E3') if value>=1000 else Decimal('1E1')
        return f'about \u0024{value.quantize(unit,rounding=ROUND_HALF_UP):,.0f}'

    def summary(approx):
        lines=[f'US federal tax year {year} · {status}']
        if partial:
            lines.append('Partial summary · Missing amounts are unknown, not zero.')
        for kind in (W2,*SCHEMA):
            if kind not in totals:
                continue
            lines.append('\n'+kind)
            for key,value in totals[kind].items():
                lines.append(f'• {key} — {display(value,approx)}')
        if 'Tax paid' in totals.get(PROPERTY,{}) and 'Property tax paid' in totals.get(MORTGAGE,{}):
            lines.append('\nProperty tax appears on both statements. Check for overlap before adding those amounts.')
        return '\n'.join(lines)
    overview=income_overview(request,totals,display,False)
    concise=income_overview(request,totals,display,rounded)
    exact=summary(False)
    public=summary(rounded)
    breakdown=state_summary(request,display,False)
    if breakdown:
        header='\n\nBy state · Breakdown only, not additional amounts\n'
        exact+=header+breakdown
        if request.get('shareStates'):
            public+=header+state_summary(request,display,rounded)
    if request.get('incomeOnly') and not concise:
        raise ValueError('No income or withholding figures found. Turn off Income and withholding only to show other amounts.')
    if request.get('incomeOnly') and concise:
        public=concise+'\nFiling status · '+status
        if request.get('shareStates') and breakdown:
            public+=header+breakdown
    prompt='What else is needed to estimate my federal refund or balance due? Check for overlapping amounts and explain which deductions or credits might apply.'
    return private,public+'\n\n'+prompt,public,exact,overview,concise
