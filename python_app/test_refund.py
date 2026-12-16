import unittest
from refund import *
from privacy import salaries

class Tests(unittest.TestCase):
    def test_rates(self):
        for year, amounts in [('2026',[11600,11600,5800,7740]),('2025',[10657,11157,5578.5,7442])]:
            for i,status in enumerate(statuses):
                d,a,b,*_ = tables[year][i]
                self.assertEqual(estimate(year,status,d,0)[2],0)
                self.assertEqual(estimate(year,status,d+b,0)[2],D(a)*10/100+D(b-a)*12/100)
        self.assertEqual(estimate('2026','Single',86100,12000)[3],1888)
        self.assertEqual(estimate('2025','Single',64225,0)[2],D('5578.50'))
    def test_private(self):
        raw = 'Jane Doe SSN 123-45-6789\nWages, tips, other compensation 86,123.45'
        wages, = salaries(raw)
        local,public = report('2026','Single',wages,'12000.45')
        for item in ['Jane','Doe','6789','86,123','12000.45','1,883']:
            self.assertNotIn(item,public)
        self.assertIn('86,000',public)
        self.assertIn('86,123.45',report('2026','Single',wages,'12000.45',False)[1])
        for invalid in ['Jane','123-45-6789','123456789','1,2','', '123\nname']:
            with self.assertRaises(ValueError): report('2026','Single',invalid,'0')

class CleanImport(unittest.TestCase):
    def test_clean(self):
        from app import process
        raw = """Jane Example 123-45-6789
Employer: Example Inc. 12-3456789
123 Main Street, Portland OR 97205
jane@example.com 503-555-0123
1 Wages, tips, other compensation 2 Federal income tax withheld
86,123.45 12,000.45
Medicare wages and tips 86,123.45
Instructions for employee"""
        data = process({'document':raw+'\n'+raw})
        self.assertEqual(data['wages'],'86123.45')
        self.assertEqual(data['held'],'12000.45')
        self.assertEqual(data['summary'],'Wages: $86,123.45\nFederal income tax withheld: $12,000.45\nMedicare wages and tips: $86,123.45')
    def test_ambiguous(self):
        from privacy import extract
        for value in ['123-45-6789','123456789','12-3456789','123 45 6789','123 Main Street','2026','123456.00\nBox 1 7890.00']:
            self.assertEqual(extract('Box 1 '+value)['wages'],'')

class Mapping(unittest.TestCase):
    def test_lines(self):
        from privacy import extract
        header='1 Wages, tips, other compensation 2 Federal income tax withheld\n'
        for tail,w,h in [('82000.00\n9000.00','82000.00','9000.00'),('82000.00','','')]:
            out=extract(header+tail)
            self.assertEqual((out['wages'],out['held']),(w,h))

    def test_positions(self):
        from privacy import extract
        labels = [('Wages',100,0,9),('Federal',250,0,9),('income',282,0,9),('tax',317,0,9),('withheld',333,0,9)]
        for x,w,h in [(190,'82000.00',''),(320,'','82000.00')]:
            out=extract('',[[('82000.00',x,14,10)]+labels])
            self.assertEqual((out['wages'],out['held']),(w,h))
        pages=[labels+[('9000.00',320,14,10),(v,190,14,10)] for v in ['82000.00','83000.00']]
        self.assertEqual(extract('',pages)['wages'],'')
