import json
import unittest
from app import process

cases = [
    ('W-2','Form W-2\nBox 1 82123.00\nBox 2 9100.00','82,123.00'),
    ('Property tax','Property Tax Statement\nAssessed value: $450,000\nTotal property tax billed $8,500.00\nTax paid $4,250.00\nBalance due $4,250.00','8,500.00'),
    ('1098','Form 1098 Mortgage Interest Statement\n1 Mortgage interest received from payer(s)/borrower(s)\n$12,345.67\nBox 2: $260,000','12,345.67'),
    ('1099-INT','Form 1099-INT\n1 Interest income\n$365.40\n4 Federal income tax withheld $25.00','365.40'),
    ('Charitable receipt','Donation receipt\nDonation amount: $125.00\nValue of goods or services $20.00','125.00')]
base=dict(year='2025',status='Single',rounded=True,wages='',held='')

class Documents(unittest.TestCase):
    def test_all(self):
        extras=[]
        for kind,raw,expected in cases:
            data=process(dict(document=raw+'\nJohn Sample 123-45-6789\nParcel ID 12345678'))
            self.assertEqual(data['kind'],kind)
            self.assertIn(expected,data['boxed'])
            self.assertNotIn('Sample',str(data))
            self.assertNotIn('6789',str(data))
            if kind!='W-2':
                self.assertNotIn('wages',data)
                extras.append(dict(kind=kind,values=json.loads(data['fields'])))
        preview=process(dict(base,extras=extras))
        for item in extras:
            self.assertIn(item['kind'],preview['public'])
        self.assertNotIn('365.40',preview['public'])
        self.assertNotIn('W-2 wages',preview['public'])
        both=process(dict(base,extras=extras,wages='82123',held='9100'))
        self.assertIn('W-2 only',both['private'])
        self.assertIn('82,000',both['public'])
    def test_conflicts(self):
        data=process(dict(document='Donation receipt\nAmount: $10\nDonation: $20'))
        self.assertIn('conflicting',data['boxed'])
        self.assertFalse(any(json.loads(data['fields']).values()))
    def test_unknown(self):
        for raw in ['Form 1098-T\nBox 1 $500','W-2\n1099-INT','Parcel ID: 1234567','1099-DIV\nBox 1 1350.00']:
            self.assertNotIn('fields',process(dict(document=raw)))
            self.assertNotIn('wages',process(dict(document=raw)))
    def test_reject(self):
        with self.assertRaises(ValueError):
            process(dict(base,extras=[dict(kind='Property tax',values={'Tax paid':'123-45-6789'})]))
    def test_columns(self):
        rows=[('Box',0,0,10),('1',25,0,10),('Box',180,0,10),('4',210,0,10),
              ('$25.00',225,15,10),('$350.00',50,15,10)]
        data=process(dict(document='1099-INT\nBox 1 Box 4\n25.00\n350.00',pages=[rows]))
        values=json.loads(data['fields'])
        self.assertEqual(values['Box 1 · Interest income'],'350.00')
        self.assertEqual(values['Box 4 · Federal withholding'],'25.00')
    def test_wrapped_mortgage(self):
        raw='Form 1098\n1 Mortgage interest received from\npayer(s)/borrower(s)*\n$\n12,345.67\n2 Outstanding mortgage\nprincipal\n$\n310,000.00\n5 Mortgage insurance premiums\n$120.00'
        data=process(dict(document=raw))
        for value in ['12,345.67','310,000.00','120.00']:
            self.assertIn(value,data['boxed'])
    def test_mortgage_empty_neighbor(self):
        page=[('2',100,0,10),('Outstanding',110,0,10),('mortgage',170,0,10),
              ('principal',110,11,10),('3',250,0,10),('Mortgage',260,0,10),('origination',310,0,10),
              ('01/01/2025',260,24,10),('4',100,40,10),('Refund',110,40,10),('of',150,40,10),
              ('5',250,40,10),('Mortgage',265,40,10),('insurance',315,40,10),('120.00',290,60,10)]
        data=process(dict(document='Form 1098',pages=[page]))
        self.assertEqual(data['boxed'],'Box 5 · Mortgage insurance premiums: $120.00')
    def test_share_totals(self):
        gifts=[dict(kind='Charitable receipt',values={'Donation amount':x,'Name':'PRIVATE'}) for x in ('125.25','125.25')]
        extras=gifts+[dict(kind='Property tax',values={'Tax paid':'5000','Tax billed':'6000'}),
                      dict(kind='1098',values={'Property tax paid':'5000'})]
        data=process(dict(base,extras=extras,wages='86123',held='9000'))
        self.assertIn('$250.50',data['exact'])
        self.assertIn('about $250',data['summary'])
        self.assertIn('overlap',data['summary'])
        self.assertNotIn('10,000',data['summary'])
        self.assertNotIn('PRIVATE',str(data))
        self.assertNotIn('86,123',data['public'])
        self.assertNotIn('refund',data['summary'])

class YearState(unittest.TestCase):
    def test_year(self):
        for raw,year in [('Form W-2 2025','2025'),('Form 1098\nFor calendar year 2024\nLoan date 01/01/2020','2024'),
                         ('Property Tax Statement\nTax year: 2024-2025',''),('Donation receipt\nDonation date: 02/07/2023','2023'),
                         ('W-2\nTax year: 2025\nTax year: 2026',''),('1099-INT\nPaid $2025.00','')]:
            self.assertEqual(process({'document':raw})['year'],year)
    def test_state(self):
        raw='W-2\nEmployer address: Boston MA 02111\nBox 15 State CA\nBox 17 State income tax 999.50\nBox 15 OR\nBox 17 $20.00'
        rows=json.loads(process({'document':raw})['states'])
        self.assertEqual(rows,[dict(code='CA',amount='999.50'),dict(code='OR',amount='20.00')])
        data=process(dict(base,wages='60000',held='5000',states=[dict(kind='W-2',**r) for r in rows+rows]))
        self.assertIn('1,999.00',data['exact'])
        self.assertNotIn('California',data['public'])
        self.assertIn('Oregon',data['exact'])
        self.assertNotIn('Massachusetts',data['exact'])
    def test_property(self):
        raw='Property tax bill\nProperty state: Texas\nTax paid $4321'
        self.assertEqual(json.loads(process({'document':raw})['states'])[0]['code'],'TX')
    def test_grid(self):
        words=[('15',0,0,10),('State',14,0,10),('16',120,0,10),('17',240,0,10),('18',350,0,10),
               ('NJ',10,20,10),('12345678',60,20,10),('40000.00',160,20,10),('892.38',280,20,10)]
        self.assertEqual(json.loads(process(dict(document='W-2',pages=[words]))['states']),[dict(code='NJ',amount='892.38')])

class PartialSummary(unittest.TestCase):
    def test_conflict(self):
        doc=process(dict(document="Form W-2 2025\nBox 1 56000.00\nBox 1 57000.00\nBox 2 5200.25"))
        values=dict(base,hasW2=True,wages=doc['wages'],held=doc['held'],states=[dict(kind='W-2',code='CA',amount='875.12')])
        result=process(values)
        self.assertIn('Wages — Not available',result['summary'])
        self.assertIn('5,200.25',result['exact'])
        self.assertNotIn('California',result['public'])
        self.assertNotIn('Estimated refund',result['private'])
        self.assertIn('875.12',process(dict(values,shareStates=True,rounded=False))['public'])
        self.assertIn('Federal withholding — Not available',process(dict(values,held='',wages='56000'))['summary'])
        self.assertIn('Partial summary',process(dict(values,held=''))['public'])
        self.assertNotIn('Partial summary',process(dict(values,wages='56000'))['public'])

class Brokerage(unittest.TestCase):
    header='2025 TAX REPORTING STATEMENT\nForm 1099-B\nProceeds Cost basis Market discount Wash sale loss disallowed Net gain or loss\n'
    def test_totals(self):
        text=self.header+'Total Short-term 500.00 550.00 0.00 10.00 (40.00)\nTotal Long-term 200.00 210.00 0.00 0.00 (10.00)\nGrand total 700.00 760.00 0.00 10.00 (50.00)'
        for t in (text,text.split('Grand')[0]):
            data=process(dict(document=t))
            self.assertEqual(data['year'],'2025')
            vals=json.loads(data['fields'])
            self.assertEqual(vals['Box 1d · Proceeds'],'700.00')
            self.assertEqual(vals['Reported net gain or loss'],'-50.00')
            self.assertIn('-',process(dict(base,extras=[dict(kind=data['kind'],values=vals)]))['summary'])
    def test_consolidated(self):
        text='2025 Tax Reporting Statement\n1099-DIV\n1a Total ordinary dividends $504.00\n1099 INT\n1 Interest income $75.00\n1099–B\n1d Proceeds $568.90\n1e Cost or other basis $345.00\nAccount: 1234567'
        data=process(dict(document=text))
        self.assertEqual(data['kind'],'Consolidated 1099')
        for phrase in ('504.00','75.00','568.90','345.00'):
            self.assertIn(phrase,data['boxed'])
        self.assertNotIn('1234567',str(data))
    def test_broker_title(self):
        data=process(dict(document='2025 Tax Reporting Statement\nProceeds From Broker and Barter Exchange Transactions\nBox 1d: $345.00'))
        self.assertEqual(data['kind'],'1099-B')
        self.assertIn('345.00',data['boxed'])
    def test_broker_manual(self):
        data=process(dict(document='2025 Tax Reporting Statement\nBox 1d: $320.00',formType='1099-B'))
        self.assertEqual(data['kind'],'1099-B')
        self.assertIn('320.00',data['boxed'])

class Income(unittest.TestCase):
    def test_terms(self):
        text='2025 Tax Reporting Statement\n1099-DIV\n1a Total ordinary dividends $100.00\n1b Qualified dividends $90.00\n4 Federal income tax withheld $15.00\n'+Brokerage.header+'Total Short-term 500.00 550.00 0.00 10.00 (40.00)\nTotal Long-term 200.00 100.00 0.00 0.00 100.00\nGrand total 700.00 650.00 0.00 10.00 60.00'
        data=process(dict(document=text))
        fields=json.loads(data['fields'])
        q=dict(base,wages='70000',held='5000',incomeOnly=True,rounded=False,extras=[dict(kind=data['kind'],values=fields)])
        out=process(q)['summary']
        for value in ['Short-term gain or loss — −$40.00','Long-term gain or loss — $100.00','70,160.00','5,015.00']:
            self.assertIn(value,out)
        self.assertNotIn('Proceeds',out)
    def test_simple(self):
        d=process(dict(document='1099-B\nShort-term gain or loss: $123.45\nLong-term capital loss: $10.00'))
        self.assertIn('-10.00',d['boxed'])
        self.assertIn('123.45',d['boxed'])
