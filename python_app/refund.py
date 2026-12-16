"""US W-2 only. IRS 2025 federal brackets and Rev. Proc. 2025-32 section 4."""
import re
from decimal import Decimal as D, ROUND_HALF_UP

statuses = ('Single','Married filing jointly','Married filing separately','Head of household')
tables = {
    '2026': [
        (16100,12400,50400,105700,201775,256225,640600),
        (32200,24800,100800,211400,403550,512450,768700),
        (16100,12400,50400,105700,201775,256225,384350),
        (24150,17700,67450,105700,201750,256200,640600)],
    '2025': [
        (15750,11925,48475,103350,197300,250525,626350),
        (31500,23850,96950,206700,394600,501050,751600),
        (15750,11925,48475,103350,197300,250525,375800),
        (23625,17000,64850,103350,197300,250500,626350)]
}

def parse(raw):
    if not re.fullmatch(r'\$?(?:[0-9]{1,7}|[0-9]{1,3}(?:,[0-9]{3}){1,2})(?:\.[0-9]{1,2})?',raw.strip()):
        raise ValueError('Use dollar amounts only, for example 75,000.00.')
    number = D(raw.strip().replace(',','').replace('$',''))
    if number >= 10000000:
        raise ValueError('This estimator supports amounts below $10 million.')
    return number

def estimate(year,status,wages,withheld):
    deduction,*limits = tables[year][statuses.index(status)]
    taxable = max(D(0),wages-deduction)
    tax = D(0)
    low = 0
    for high, rate in zip(limits+[10000000],(10,12,22,24,32,35,37)):
        tax += max(0,min(high,taxable)-low)*D(rate)/100
        low = high
    return deduction,taxable,tax,withheld-tax

def report(year,status,box1,box2,rounded=True):
    wages,held = parse(box1),parse(box2)
    if wages <= 0 or held > wages:
        raise ValueError('Check Box 1 and Box 2. Enter positive wages and federal withholding up to those wages.')
    deduction,taxable,tax,balance = estimate(year,status,wages,held)
    label = 'Estimated refund' if balance>0 else 'Estimated amount owed' if balance<0 else 'Estimated balance'
    private = (f'{label}   \u0024{abs(balance):,.2f}\nStandard deduction  \u0024{deduction:,}     Taxable income  \u0024{taxable:,.2f}     Federal tax  \u0024{tax:,.2f}\n'
               + ('Check for missing withholding or estimated payments. For future paychecks, review Form W-4.' if balance<0 else
                  'Your withholding covers the estimated tax. Extra withholding reduces take-home pay.')
               + '\nCheck eligibility for earned income, dependent and education credits before filing.')
    def display(value):
        if not rounded:
            return f'\u0024{value:,.2f}'
        if 0 < value < 500:
            return 'under $500'
        return 'about $'+format(value.quantize(D('1E3'),rounding=ROUND_HALF_UP),',.0f')
    public = (f'For tax year {year}, assume a U.S. taxpayer filing as {status.lower()} with total W-2 wages '
              f'of {display(wages)} (Box 1) and {display(held)} in federal income tax withheld (Box 2). '
              'Assuming only wage income and the standard deduction, what federal refund or balance due would you estimate? '
              'Show the calculation. Which credits or deductions should I check, and what eligibility questions can I answer without sharing identifying details?')
    return private,public
