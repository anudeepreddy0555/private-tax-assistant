"""Build the local summary only from recognized tax labels and amounts."""
import re
from decimal import Decimal

FIELDS = [
    ('Wages',r'(?<!security )(?<!medicare )(?<!state )(?<!local )\bwages(?:[,\s]+tips[,\s]+(?:other\s+)?compensation)?|salary|annual pay|gross pay|box\s*1\b'),
    ('Federal income tax withheld',r'federal\s+income\s+tax\s+withheld|box\s*2\b'),
    ('Social Security wages',r'social\s+security\s+wages|box\s*3\b'),
    ('Social Security tax withheld',r'social\s+security\s+tax\s+withheld|box\s*4\b'),
    ('Medicare wages and tips',r'medicare\s+wages(?:\s+and\s+tips)?|box\s*5\b'),
    ('Medicare tax withheld',r'medicare\s+tax\s+withheld|box\s*6\b'),
    ('State income tax',r'state\s+income\s+tax|box\s*17\b'),
    ('Local income tax',r'local\s+income\s+tax|box\s*19\b'),
]
LABEL = re.compile(r'\b(?:'+ '|'.join(f'(?P<f{i}>{p})' for i,(_,p) in enumerate(FIELDS))+r')\b',re.I)
NUMBER = r'(?:[0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,7})'
AMOUNT = re.compile(r'(?i)[ \t:=]*(?:(?:is|of|was|USD)[ \t]+)?(?:\n[ \t]*)?(\$?)[ \t]*('+NUMBER+r'(?:\.[0-9]{1,2})?)(?=$|\s|[;,]|[.](?!\d))')
PAIR = re.compile(r'[\s:]*\$?('+NUMBER+r'\.\d{2})\s+\$?('+NUMBER+r'\.\d{2})[ \t]*(?:\n|$)')

def text_fields(raw,found):
    text = re.sub(r'[^\S\n]+',' ',raw.replace('\r\n','\n').replace('\r','\n'))
    hits = list(LABEL.finditer(text))
    for pos,hit in enumerate(hits):
        idx = int(hit.lastgroup[1:])
        end = hits[pos+1].start() if pos+1<len(hits) else len(text)
        tail = text[hit.end():min(end,hit.end()+120)]
        # Some PDF readers return both headings followed by a row of amounts.
        if pos and idx in (1,3,5) and hits[pos-1].lastgroup == f'f{idx-1}' and re.fullmatch(
                r'[\s:]*[246]?\s*',text[hits[pos-1].end():hit.start()]):
            pair = PAIR.match(tail)
            if pair:
                for j,amount in enumerate(pair.groups(),idx-1):
                    found[j].add(Decimal(amount.replace(',','')))
                continue
            continue  # A single amount after two headings has no reliable owner.
        match = AMOUNT.match(tail)
        if not match:
            continue
        number = match[2]
        rest = tail[match.end():]
        if re.match(r'[ \t]*[0-9]',rest) and not re.match(r'^[ \t]+(?:[1-9]|1[0-9])\s*$',rest):
            continue
        if not match[1] and '.' not in number and ',' not in number:
            if number != '0' and (len(number)<3 or len(number)==7 or 1900 <= int(number) <= 2100):
                continue
            if rest.strip() and not rest.startswith('\n'):
                continue
        amount = Decimal(number.replace(',',''))
        if amount < 10000000:
            found[idx].add(amount)

BOXES = (1,2,3,4,5,6,17,19)
CASH = re.compile(r'\$?('+NUMBER+r'\.[0-9]{2})')

def layout_fields(words,found):
    # Coordinates are page-local. Group by baseline before looking for columns.
    rows = []
    for word in sorted(words,key=lambda w:w[2]):
        if not rows or word[2]-rows[-1][0][2] > .48*min(word[3],rows[-1][0][3]):
            rows.append([])
        rows[-1].append(word)
    for row in rows:
        row.sort(key=lambda w:w[1])
    for n,row in enumerate(rows):
        line = ' '.join(w[0] for w in row)
        hits = list(LABEL.finditer(line))
        if not hits:
            continue
        anchors = []
        for hit in hits:
            i = int(hit.lastgroup[1:])
            k = line.count(' ',0,hit.start())
            if k and row[k-1][0].rstrip('.:') == str(BOXES[i]):
                k -= 1
            if anchors and anchors[-1][0] == i and not line[anchors[-1][2]:hit.start()].strip(' :'):
                continue
            anchors.append((i,row[k][1],hit.end()))
        if len(anchors)==1:
            i,x,_ = anchors[0]
            if CASH.search(line):
                text_fields(line,found)
            elif n+1<len(rows):
                below = rows[n+1]
                if below[0][2]-row[0][2] <= 4*row[0][3] and below[0][1]>=x-row[0][3]:
                    value = ' '.join(w[0] for w in below)
                    if CASH.fullmatch(value):
                        found[i].add(Decimal(value.strip('$').replace(',','')))
            continue
        if CASH.search(line):
            if len(CASH.findall(line)) == len(anchors):
                text_fields(line,found)
            continue
        if n+1>=len(rows):
            continue
        below = rows[n+1]
        if below[0][2]-row[0][2] > 4*row[0][3]:
            continue
        for (i,left,_),(j,right,_) in zip(anchors,anchors[1:]):
            if (i,j) not in ((0,1),(2,3),(4,5)) or right<=left:
                continue
            width = right-left
            for idx,start in ((i,left),(j,right)):
                candidates = [w[0] for w in below if start-.025*width <= w[1] < start+.975*width and w[0]!='$']
                if len(candidates)==1 and CASH.fullmatch(candidates[0]):
                    found[idx].add(Decimal(candidates[0].strip('$').replace(',','')))

def extract(raw,pages=None):
    found = [set() for _ in FIELDS]
    if pages and any(pages):
        for page in pages:
            layout_fields(page,found)
    else:
        text_fields(raw,found)
    unique = [next(iter(values)) if len(values)==1 else None for values in found]
    lines = [f'{label}: \u0024{value:,.2f}' for (label,_),value in zip(FIELDS,unique) if value is not None]
    boxed = [f'Box {BOXES[i]} · {FIELDS[i][0]}: '+(f'${v:,.2f}' if v is not None else 'Conflicting amounts — verify manually')
             for i,v in enumerate(unique) if found[i]]
    for idx in (0,1):
        if len(found[idx]) > 1:
            choices = ' or '.join(f'${v:,.2f}' for v in sorted(found[idx]))
            boxed.append(f'Box {idx+1} candidates · {choices} · Verify against the original')
    return dict(boxed='\n'.join(boxed) or 'No reliable box matches. Check the original or try OCR.',wages='' if unique[0] is None else f'{unique[0]:.2f}',
                held='' if unique[1] is None else f'{unique[1]:.2f}',
                summary='\n'.join(lines) or 'No clear tax amounts found. Check the original locally or try OCR.')

def salaries(text):
    value = extract(text)['wages']
    return ['$'+value] if value else []
