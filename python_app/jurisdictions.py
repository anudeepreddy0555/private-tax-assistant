"""Recognize tax-period labels and state tax rows without exposing addresses or IDs."""
import re
import json
import unicodedata
from collections import defaultdict
from refund import parse

CODES = 'AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split()
NAMES = 'Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|District of Columbia|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming'.split('|')
STATES = dict(zip(CODES,NAMES))
LOOKUP = {v.upper():k for k,v in STATES.items()}
LOOKUP.update({k:k for k in CODES})
STATE = r'('+'|'.join(LOOKUP)+r')\b'
DOLLARS = r'\$? *((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,7})\.[0-9]{2})(?![\d.-])'
YEAR = r'\b(20[0-9]{2})\b(?![.,]\d| *[-/–] *\d)'
FORM = r'(?:FORM +)?(?:W-?2|1098|1099\s*-?\s*(?:INT|DIV|MISC|NEC|B|R|K|G)|WAGE AND TAX STATEMENT|PROPERTY TAX (?:BILL|STATEMENT)|MORTGAGE INTEREST STATEMENT|DONATION RECEIPT)\b'

def tax_year(t,kind):
    explicit=set(re.findall(r'\b(?:TAX(?:ABLE)? YEAR|CALENDAR YEAR|FOR YEAR|TAX PERIOD YEAR)[ :#\n]*'+YEAR,t))
    heading=set(re.findall(FORM+r'[ :()\-]*'+YEAR,t))
    heading.update(re.findall(r'(?m)^ *'+YEAR+r' +'+FORM,t))
    heading.update(re.findall(r'(?m)^ *'+YEAR+r' +(?:PROPERTY TAX|REAL ESTATE TAX|TAX YEAR)\b',t))
    heading.update(re.findall(r'(?m)^\s*'+YEAR+r' +(?:TAX REPORTING|CONSOLIDATED (?:TAX|1099)|TAX INFORMATION|FORM 1099)\b',t))
    years=explicit|heading
    if not years and kind=='Charitable receipt':
        years.update(re.findall(r'(?:DONATION DATE|DATE OF (?:GIFT|DONATION)|CONTRIBUTION DATE)[: ]+\d{1,2}[-/]\d{1,2}[-/]'+YEAR,t))
        years.update(re.findall(r'(?:DONATION DATE|DATE OF (?:GIFT|DONATION)|CONTRIBUTION DATE)[: ]+(20\d\d)-\d\d-\d\d\b',t))
    if not years and (kind in ('W-2','1098') or '1099' in kind):
        years.update(re.findall(r'(?m)^ *'+YEAR+r' *$',t))
    return next(iter(years)) if len(years)==1 else ''

def state_rows(t,kind,pages):
    found=defaultdict(set)
    if kind in ('Property tax','1098'):
        matches=re.findall(r'(?m)^\s*(?:PROPERTY (?:TAX )?STATE|TAXING STATE|TAX JURISDICTION) *[:=] *'+STATE+r' *$',t)
        if kind=='Property tax':
            matches+=re.findall(r'(?m)^ *(?:STATE OF )?'+STATE+r' (?:REAL ESTATE|PROPERTY) TAX\b',t)
        codes={LOOKUP[m] for m in matches}
        return [{'code':codes.pop(),'amount':''}] if len(codes)==1 else []
    if kind not in ('W-2','1099-INT'):
        return []
    def add(code,amt):
        if code not in LOOKUP:
            return
        bucket=found[LOOKUP[code]]
        if amt:
            try:
                bucket.add(f'{parse(amt):.2f}')
            except ValueError:
                pass
    # Explicit labels, including two or more state rows.
    head=r'\b(?:(?:BOX *)?15[ .:]*|TAX )STATE(?: CODE)?[ :=\n]+|\bBOX *15[ :=\n]+|^ *STATE *: *'
    tax=r'\b(?:BOX *17\b|17 +STATE (?:INCOME )?TAX|STATE (?:INCOME )?TAX)(?: WITHHELD)?[ :=\n]+'
    hits=list(re.finditer('(?:'+head+')'+STATE,t,re.M))
    for i,m in enumerate(hits):
        end=hits[i+1].start() if i+1<len(hits) else len(t)
        segment=t[m.end():min(end,m.end()+230)]
        value=re.search(tax+DOLLARS,segment)
        add(m[1],value[1] if value else '')
    # Read a state grid by the columns beneath its numbered header.
    for page in pages or []:
        rows=[]
        for w in sorted(page,key=lambda x:x[2]):
            if not rows or w[2]-rows[-1][0][2]>.5*min(w[3],rows[-1][0][3]):
                rows.append([])
            rows[-1].append(w)
        for i,row in enumerate(rows):
            cols={w[0]:w[1] for w in row if w[0] in ('15','16','17','18')}
            if not {'15','16','17'}<=cols.keys() or not cols['15']<cols['16']<cols['17']:
                continue
            if 'STATE' not in ' '.join(w[0] for w in row).upper():
                continue
            h=row[0][3]
            for below in rows[i+1:i+6]:
                if below[0][2]-row[0][2]>8*h:
                    break
                codes=[w[0].upper() for w in below if abs(w[1]-cols['15'])<4*h and w[0].upper() in CODES]
                amounts=[w[0] for w in below if cols['17']-h<=w[1]<cols.get('18',cols['17']+15*h)-h and re.fullmatch(DOLLARS,w[0])]
                if len(codes)==1:
                    add(codes[0],amounts[0] if len(amounts)==1 else '')
    return [dict(code=k,amount=next(iter(v)) if len(v)==1 else '') for k,v in found.items()]

def metadata(raw,kind,pages):
    text=unicodedata.normalize('NFKC',raw).upper().replace('‑','-')
    text=re.sub(r'[^\S\n]+',' ',text)
    yr=tax_year(text,kind)
    return dict(year=yr if yr and '2000'<=yr<='2026' else '',
                states=json.dumps(state_rows(text,kind,pages)))

def state_summary(request,display,rounded):
    totals=defaultdict(dict)
    for row in request.get('states',[]):
        code=row['code'].strip().upper()
        if code not in STATES or row['kind'] not in ('W-2','1099-INT','Property tax','1098'):
            raise ValueError('Verify the two-letter tax state or remove the state row.')
        label={'W-2':'W-2 withholding','1099-INT':'1099-INT withholding','Property tax':'Property tax paid','1098':'Property tax paid per 1098'}[row['kind']]
        bucket=totals[code].setdefault(label,[])
        bucket.append(parse(row['amount']) if row['amount'].strip() else None)
    lines=[]
    for code,items in sorted(totals.items()):
        lines.append(STATES[code]+' ('+code+')')
        for label,values in items.items():
            shown='Verify amount' if None in values else display(sum(values),rounded)
            lines.append('• '+label+' — '+shown)
    return '\n'.join(lines)
