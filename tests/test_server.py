import csv
from datetime import datetime
import io
import sqlite3
import os
from unittest.mock import patch
import concurrent.futures
import http.cookiejar
import importlib.util
import json
import hashlib
from pathlib import Path
import tempfile
import subprocess
import sys
import threading
import unittest
import urllib.request
import urllib.error
import uuid

spec = importlib.util.spec_from_file_location('server', Path(__file__).resolve().parents[1] / 'server.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)

class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        app.DB = Path(cls.temp.name) / 'test.sqlite3'
        app.PASSWORD_HASH = hashlib.scrypt(b'test-password-only', salt=app.SALT, n=16384, r=8, p=1)
        app.initialize()
        cls.server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.temp.cleanup()

    def setUp(self):
        with app.connect() as db:
            db.execute('DELETE FROM settings')
            db.execute('DELETE FROM typhoon_settings_audit')
            db.execute('DELETE FROM purchase_batches')
            db.execute('DELETE FROM typhoon_audit')
            db.execute('DELETE FROM typhoon_receipts')
            db.execute('DELETE FROM typhoon_tickets')
            db.execute('DELETE FROM purchases')
            db.execute('DELETE FROM customers')
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.call('/api/login', {'password':'test-password-only'})

    def call(self, path, data=None, client=None, headers=None):
        request = urllib.request.Request(self.base+path, data=json.dumps(data).encode() if data is not None else None,
          headers=headers or ({'Content-Type':'application/json', 'X-Toy-Admin':'1'} if data is not None else {}))
        try:
            response=(client or self.client).open(request)
        except urllib.error.HTTPError as error:
            response=error
        return response.status, json.loads(response.read())

    def purchase(self, name='Nadia', code='TF-001', amount=500000, key=None, category='fnb'):
        return {'firstName':name,'memberCode':code,'amount':amount,'category':category,'id':key or str(uuid.uuid4())}

    def test_authentication_csrf_and_private_files(self):
        anonymous=urllib.request.build_opener()
        self.assertEqual(self.call('/api/transactions', client=anonymous)[0],401)
        self.assertEqual(self.call('/api/transactions',self.purchase(),client=anonymous)[0],401)
        self.assertEqual(self.call('/api/login',{'password':'wrong'})[0],401)
        self.assertEqual(self.call('/api/transactions',self.purchase(),headers={'Content-Type':'application/json'})[0],403)
        self.assertEqual(self.call('/api/transactions',self.purchase(),headers={'Content-Type':'application/json','X-Toy-Admin':'1','Origin':'https://attacker.example'})[0],403)
        for path in ['/.data/leaderboard.sqlite3','/server.py','/../server.py']:
            self.assertEqual(self.call(path)[0],404)
        self.call('/api/logout',{})
        self.assertEqual(self.call('/api/transactions')[0],401)

    def test_totals_sort_idempotency_and_persistence(self):
        transaction=self.purchase()
        self.assertEqual(self.call('/api/transactions',transaction)[0],201)
        self.assertTrue(self.call('/api/transactions',transaction)[1]['duplicate'])
        self.call('/api/transactions',self.purchase(amount=500000))
        self.call('/api/transactions',self.purchase('Bima','TF-002',1500000))
        result=self.call('/api/leaderboard')[1]['customers']
        self.assertEqual([row['firstName'] for row in result],['Bima','Nadia'])
        self.assertEqual(result[1]['points'],20)
        self.assertEqual(set(result[0]),{'firstName','memberCode','points'})
        app.initialize()  # Reopening storage does not clear transactions.
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'],result)
        self.assertEqual(len(self.call('/api/transactions')[1]['transactions']),3)

    def test_validation_and_conflicting_name(self):
        for fields in [{'amount':-1},{'amount':1.5},{'amount':True},{'amount':1000000000},{'firstName':'Nadia Putri'},{'firstName':'<script>'},{'memberCode':'../x'}]:
            transaction=self.purchase();transaction.update(fields)
            self.assertEqual(self.call('/api/transactions',transaction)[0],400)
        self.call('/api/transactions',self.purchase())
        self.assertEqual(self.call('/api/transactions',self.purchase('Clara'))[0],409)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)

    def test_countdown_deadline_enforces_closure_and_reopens(self):
        transaction = self.purchase()
        self.call('/api/transactions', transaction)
        status, state = self.call('/api/collection', {'deadline': '2001-12-12T23:59:00+07:00'})
        self.assertEqual(status, 200)
        self.assertTrue(state['closed'])
        self.assertEqual(state['deadline'], '2001-12-12T16:59:00+00:00')
        self.assertEqual(self.call('/api/transactions', self.purchase(amount=500000))[0], 423)
        self.assertTrue(self.call('/api/transactions', transaction)[1]['duplicate'])
        app.initialize()
        self.assertTrue(self.call('/api/leaderboard')[1]['collection']['closed'])
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'], 10)
        self.call('/api/collection', {'deadline': '2099-12-12T23:59:00+09:00'})
        self.assertFalse(self.call('/api/collection')[1]['closed'])
        self.assertEqual(self.call('/api/transactions', self.purchase(amount=500000))[0], 201)
        self.call('/api/collection', {'deadline': None})
        self.assertIsNone(self.call('/api/collection')[1]['deadline'])

    def test_countdown_auth_and_validation(self):
        anonymous = urllib.request.build_opener()
        self.assertEqual(self.call('/api/collection', {'deadline': None}, client=anonymous)[0], 401)
        for data in [{}, {'deadline': 123}, {'deadline': 'invalid'},
                     {'deadline': '2026-12-12T23:59:00'}, {'deadline': '2026-02-30T12:00:00+07:00'}]:
            self.assertEqual(self.call('/api/collection', data)[0], 400)
        self.assertIsNone(self.call('/api/collection')[1]['deadline'])

    def fetch_raw(self, path, client=None):
        try:
            response = (client or self.client).open(self.base + path)
        except urllib.error.HTTPError as error:
            response = error
        return response.status, response.headers, response.read()

    def test_exports_include_all_rows_and_all_members(self):
        with app.connect() as db:
            for index in range(12):
                db.execute('INSERT INTO customers(code,name) VALUES(?,?)', (f'TF-{index:03}', 'Nadia'))
            for index in range(125):
                db.execute('INSERT INTO purchases(id,code,amount) VALUES(?,?,?)',
                           (str(uuid.uuid4()), f'TF-{index%12:03}', index+1))
        anonymous = urllib.request.build_opener()
        for path in ['/api/export/transactions.csv', '/api/export/members.csv']:
            self.assertEqual(self.fetch_raw(path, anonymous)[0], 401)
        status, headers, body = self.fetch_raw('/api/export/transactions.csv')
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b'\xef\xbb\xbf'))
        self.assertIn('attachment;', headers['Content-Disposition'])
        self.assertEqual(headers['Cache-Control'], 'no-store')
        records = list(csv.DictReader(io.StringIO(body.decode('utf-8-sig'))))
        self.assertEqual(len(records), 125)
        self.assertEqual(sum(int(row['Nominal IDR']) for row in records), sum(range(1,126)))
        self.assertTrue(all('+07:00' in row['Waktu WIB'] for row in records))
        records = list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/members.csv')[2].decode('utf-8-sig'))))
        self.assertEqual(len(records), 12)
        self.assertEqual(sum(int(row['Jumlah Transaksi']) for row in records), 125)
        self.assertEqual(sum(int(row['Total IDR']) for row in records), sum(range(1,126)))
        self.assertTrue(all(row['Peringkat']=='' for row in records))
        self.assertEqual(sum(int(row['Transaksi Belum Dikategorikan']) for row in records),125)
        self.assertTrue(all(row['Total Poin']=='0' for row in records))

    def test_csv_formula_protection_and_empty_export(self):
        self.assertEqual(len(list(csv.reader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))), 1)
        self.call('/api/transactions', self.purchase('Élodie', '-123', 300000))
        records = list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))
        self.assertEqual(records[0]['Nama Depan'], 'Élodie')
        self.assertEqual(records[0]['Member Code'], "'-123")
        for value in ['=1+1', '+1', '-1', '@SUM(A1)', '\tformula', '  =1']:
            self.assertTrue(app.csv_cell(value).startswith("'"))
        self.assertEqual(app.csv_cell('TF-001'), 'TF-001')
        self.assertEqual(app.csv_cell('00123'), "'00123")
        self.assertEqual(app.csv_cell(250000), 250000)

    def test_public_share_qr_and_health(self):
        anonymous = urllib.request.build_opener()
        self.assertEqual(self.call('/healthz', client=anonymous), (200, {'ok': True}))
        for path in ['/api/share', '/api/share/qr.svg']:
            self.assertEqual(self.fetch_raw(path, anonymous)[0], 401)
        with patch.dict(os.environ, {'PUBLIC_URL': '', 'RENDER_EXTERNAL_URL': ''}):
            self.assertIsNone(self.call('/api/share')[1]['publicUrl'])
            self.assertEqual(self.fetch_raw('/api/share/qr.svg')[0], 409)
        with patch.dict(os.environ, {'PUBLIC_URL': '', 'RENDER_EXTERNAL_URL': 'https://toy-example.onrender.com'}):
            self.assertEqual(self.call('/api/share')[1]['publicUrl'], 'https://toy-example.onrender.com/')
            status, headers, svg = self.fetch_raw('/api/share/qr.svg')
            self.assertEqual(status, 200)
            self.assertEqual(headers['Content-Type'], 'image/svg+xml')
            self.assertIn(b'<svg', svg)
            self.assertIn(b'<path', svg)
        for value in ['http://example.com', 'https://example.com/admin', 'https://user:pass@example.com', 'https://localhost', 'https://example.com?token=secret']:
            with patch.dict(os.environ, {'PUBLIC_URL': value}):
                self.assertIsNone(app.public_url())

    def test_points_use_tariff_groups_not_nominal_ranking(self):
        # A smaller Fashion purchase earns more points than a larger electronic purchase.
        self.assertEqual(self.call('/api/transactions', self.purchase('Nadia','TF-001',500000,category='fashion'))[1]['memberPoints'], 10)
        self.assertEqual(self.call('/api/transactions', self.purchase('Bima','TF-002',1000000,category='electronics'))[1]['memberPoints'], 2)
        result = self.call('/api/leaderboard')[1]['customers']
        self.assertEqual([(r['firstName'],r['points']) for r in result], [('Nadia',10),('Bima',2)])
        self.assertEqual(self.call('/api/transactions', self.purchase('Clara','TF-003',500000,category='jewelry'))[1]['memberPoints'], 1)
        self.assertEqual(self.call('/api/transactions', self.purchase('Dewi','TF-004',500000,category='fnb'))[1]['memberPoints'], 10)

    def test_points_round_down_per_receipt_without_combining_remainders(self):
        for category in ['fnb','fashion']:
            self.call('/api/transactions', self.purchase(amount=525000,category=category))
        for category in ['electronics','jewelry']:
            self.call('/api/transactions', self.purchase(amount=750000,category=category))
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],22)
        for amount in [1,30000,299999]:
            result=self.call('/api/transactions', self.purchase(amount=amount,category='fnb'))
            self.assertEqual(result[0],400)
            # Archived receipts remain available without earning points under the new minimum.
            with app.connect() as db:
                db.execute("INSERT INTO purchases(id,code,amount,category) VALUES(?,'TF-001',?,'fnb')",(str(uuid.uuid4()),amount))
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],22)
        data=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/members.csv')[2].decode('utf-8-sig'))))[0]
        self.assertEqual(data['Total Poin'],'22')
        self.assertEqual(data['Struk Memenuhi Minimum'],'4')
        self.assertEqual(data['Struk di Bawah Minimum'],'3')
        transactions=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))
        self.assertEqual(sum(int(row['Poin Struk']) for row in transactions),22)
        self.call('/api/transactions', self.purchase('Aditya','TF-000',1100000,category='fnb'))
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['memberCode'],'TF-000')

    def test_minimum_applies_per_receipt_to_every_category(self):
        cases=[('non_jewel',6),('jewel',0),('fnb',6),('fashion',6),('electronics',0),('jewelry',0),('luxury',0)]
        for category,_ in cases:
            for amount in [1,30000,299999]:
                self.assertEqual(self.call('/api/transactions',self.purchase(amount=amount,category=category))[0],400)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'],[])
        for category,points in cases:
            result=self.call('/api/transactions',self.purchase(amount=300000,category=category))
            self.assertEqual(result[0],201);self.assertEqual(result[1]['transactionPoints'],points);self.assertTrue(result[1]['eligible'])
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],18)
        self.assertEqual(len(self.call('/api/transactions')[1]['transactions']),7)

    def test_category_validation_and_duplicate_payload(self):
        for category in [None, 'unknown', 123, {}, []]:
            self.assertEqual(self.call('/api/transactions', self.purchase(category=category))[0],400)
        transaction=self.purchase(category='fnb')
        self.call('/api/transactions', transaction)
        transaction['category']='electronics'
        self.assertEqual(self.call('/api/transactions', transaction)[0],409)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)

    def test_legacy_purchases_are_preserved_and_require_classification(self):
        key=str(uuid.uuid4())
        with app.connect() as db:
            db.execute("INSERT INTO customers(code,name) VALUES('TF-001','Nadia')")
            db.execute("INSERT INTO purchases(id,code,amount) VALUES(?,'TF-001',500000)",(key,))
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'],[])
        self.assertEqual(self.call('/api/uncategorized')[1]['count'],1)
        self.assertEqual(self.call('/api/uncategorized',client=urllib.request.build_opener())[0],401)
        self.assertEqual(self.call('/api/transactions/classify',{'id':key,'category':'fnb'},client=urllib.request.build_opener())[0],401)
        self.assertEqual(self.call('/api/transactions/classify',{'id':key,'category':'invalid'})[0],400)
        self.assertEqual(self.call('/api/transactions/classify',{'id':'missing','category':'fnb'})[0],404)
        self.call('/api/collection',{'deadline':'2001-01-01T00:00:00+07:00'})
        self.assertEqual(self.call('/api/transactions/classify',{'id':key,'category':'electronics'})[0],200)
        self.assertEqual(self.call('/api/transactions/classify',{'id':key,'category':'electronics'})[0],200)
        self.assertEqual(self.call('/api/transactions/classify',{'id':key,'category':'fnb'})[0],409)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],1)
        self.assertEqual(self.call('/api/uncategorized')[1]['count'],0)
        self.assertEqual(len(self.call('/api/transactions')[1]['transactions']),1)
        self.assertEqual(self.call('/api/transactions')[1]['transactions'][0]['amount'],500000)

    def test_jewel_flag_and_points_match_csv_category(self):
        for category, amount in [('jewelry',750000),('fnb',500000),('fashion',500000),('electronics',1000000)]:
            self.call('/api/transactions',self.purchase(category=category,amount=amount))
        rows=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))
        self.assertEqual([row['Jenis Belanja'] for row in rows],['Jewel','Non-jewel','Non-jewel','Jewel'])
        self.assertEqual([row['Poin Struk'] for row in rows],['1','10','10','2'])
        summary=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/members.csv')[2].decode('utf-8-sig'))))[0]
        self.assertEqual(summary['Jumlah Struk Jewel'],'2')
        self.assertEqual(summary['Jumlah Struk Non-jewel'],'2')
        self.assertEqual(summary['Poin Jewel'],'3')
        self.assertEqual(summary['Poin Non-jewel'],'20')
        self.assertEqual(summary['Total Poin'],'23')

    def test_display_version_and_cache_prevent_old_currency_ui(self):
        status, headers, html = self.fetch_raw('/')
        self.assertEqual(status,200)
        self.assertIn('no-store',headers['Cache-Control'])
        self.assertNotIn(b'__DISPLAY_VERSION__',html)
        self.assertIn(f'content="{app.DISPLAY_VERSION}"'.encode(),html)
        self.assertIn(f'/leaderboard.js?v={app.DISPLAY_VERSION}'.encode(),html)
        self.assertNotIn(b'customer.total',html)
        self.assertNotIn(b'const rupiah',html)
        self.assertEqual(self.call('/api/leaderboard')[1]['displayVersion'],app.DISPLAY_VERSION)

    def test_theme_styles_and_original_assets_are_served(self):
        for name in ('leaderboard.css','christmas.css','presentation.css','admin.css'):
            status, headers, content = self.fetch_raw('/'+name)
            self.assertEqual(status,200)
            self.assertIn('text/css',headers['Content-Type'])
            self.assertTrue(content)
        for name in ('joy-robot.svg','joy-train.svg','joy-gift.svg','joy-moon.svg','joy-crown.svg','joy-sparkle.svg',
                     'joy-bear.svg','joy-tree.svg','joy-bauble.svg','joy-snowglobe.svg','joy-clockwork.svg','joy-workshop.svg'):
            status, headers, content = self.fetch_raw('/assets/'+name)
            self.assertEqual(status,200)
            self.assertIn('image/svg+xml',headers['Content-Type'])
            self.assertIn(b'<svg',content)
        status, headers, content = self.fetch_raw('/assets/joy-factory-parade.png')
        self.assertEqual(status,200)
        self.assertIn('image/png',headers['Content-Type'])
        self.assertTrue(content.startswith(b'\x89PNG\r\n\x1a\n'))
        for name in ('joy-left-factory.png','joy-bear-factory.png','joy-plush-bear.png','joy-crystal-globe.png','joy-couture-gifts.png'):
            status, headers, content = self.fetch_raw('/assets/'+name)
            self.assertEqual(status,200)
            self.assertIn('image/png',headers['Content-Type'])
            self.assertTrue(content.startswith(b'\x89PNG\r\n\x1a\n'))
        manifest = json.loads((app.ROOT / 'assets/bears/manifest.json').read_text())
        for asset in manifest['assets']:
            status, headers, content = self.fetch_raw('/assets/bears/'+asset['file'])
            self.assertEqual(status,200)
            self.assertIn('image/png',headers['Content-Type'])
            self.assertEqual(hashlib.sha256(content).hexdigest(),asset['sha256'])
        status, headers, content = self.fetch_raw('/motion.js')
        self.assertEqual(status,200)
        self.assertIn('text/javascript',headers['Content-Type'])
        self.assertIn(b'JoyMotion',content)
        for name in ('BerkshireSwash-Regular.ttf','GreatVibes-Regular.ttf'):
            status, headers, content = self.fetch_raw('/assets/fonts/'+name)
            self.assertEqual(status,200)
            self.assertIn('font/ttf',headers['Content-Type'])
            self.assertTrue(content.startswith(b'\x00\x01\x00\x00'))
        self.assertEqual(self.fetch_raw('/assets/../server.py')[0],404)

    def test_original_database_schema_is_migrated_idempotently(self):
        legacy=Path(self.temp.name)/('legacy-'+str(uuid.uuid4())+'.sqlite3')
        with patch.object(app,'DB',legacy):
            with app.connect() as db:
                db.executescript("CREATE TABLE customers(code TEXT PRIMARY KEY,name TEXT NOT NULL);"
                    "CREATE TABLE purchases(id TEXT PRIMARY KEY,code TEXT,amount INTEGER,created_at TEXT);"
                    "INSERT INTO customers VALUES('TF-001','Nadia');"
                    "INSERT INTO purchases VALUES('legacy-transaction','TF-001',30000,'2026-11-01T00:00:00Z');")
            app.initialize();app.initialize()
            with app.connect() as db:
                row=db.execute('SELECT * FROM purchases').fetchone()
                self.assertEqual(row['amount'],30000)
                self.assertIsNone(row['category'])
                self.assertEqual(db.execute('SELECT COUNT(*) FROM purchases').fetchone()[0],1)

    def test_concurrent_duplicate_is_saved_once(self):
        transaction=self.purchase()
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            results=list(pool.map(lambda _:self.call('/api/transactions',transaction),range(5)))
        self.assertEqual(sum(status==201 for status,_ in results),1)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)


    def configure_typhoon(self, **changes):
        config = dict(eventDate='2026-12-12', nightReceiptAfter22=True, allowSmallReceipts=False, lateFirstGetsTwo=False)
        config.update(changes)
        self.assertEqual(self.call('/api/typhoon/rules',config)[0],200)
        return config

    def verified(self, amount=500000, code='TF-001', name='Nadia', stamp='2026-12-12T19:00:00+07:00', category='fnb', number=None, merchant='Toy Store'):
        data=self.purchase(name,code,amount,category=category)
        data.update(merchant=merchant,receiptNumber=number or str(uuid.uuid4()),purchasedAt=stamp)
        self.assertEqual(self.call('/api/transactions',data)[0],201)
        return data

    def claim_payload(self, receipts, code='TF-001'):
        return dict(id=str(uuid.uuid4()),memberCode=code,receiptIds=[r['id'] for r in receipts])

    def member_typhoon(self, code='TF-001'):
        return self.call('/api/typhoon/member?code='+code)[1]

    def typhoon_clock(self, value='2026-12-12T20:00:00+07:00'):
        return patch.object(app.typhoon,'now',return_value=datetime.fromisoformat(value))

    def test_typhoon_requires_explicit_rules_and_protects_admin_routes(self):
        anonymous=urllib.request.build_opener()
        self.assertEqual(self.call('/api/typhoon',client=anonymous)[1]['phase'],'unconfigured')
        for path in ['/api/overview','/api/typhoon/rules','/api/typhoon/member?code=TF-001']:
            self.assertEqual(self.call(path,client=anonymous)[0],401)
        for path in ['/api/typhoon/rules','/api/typhoon/claim','/api/typhoon/status','/api/transactions/receipt']:
            self.assertEqual(self.call(path,{},client=anonymous)[0],401)
        self.assertEqual(self.fetch_raw('/api/export/typhoon.csv',anonymous)[0],401)
        self.assertEqual(self.call('/api/typhoon/rules',{'eventDate':'2026-12-12'})[0],400)
        self.assertIsNone(self.call('/api/typhoon/rules')[1]['rules'])
        with self.typhoon_clock():
            receipts=[self.verified(amount=1500000)]
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(receipts))[0],423)
            self.configure_typhoon()
            self.assertEqual(self.call('/api/transactions',self.purchase())[0],400)

    def test_typhoon_single_validation_updates_both_programs_and_luxury(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            receipts=[self.verified(category=c) for c in ['jewelry','fashion','luxury']]
            state=self.member_typhoon('tf-001')
            self.assertTrue(state['eligible']);self.assertEqual(state['bestTotal'],1500000)
            self.assertEqual(state['memberPoints'],12);self.assertEqual(state['receiptCount'],3)
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],12)
            claim=self.claim_payload(receipts)
            self.assertEqual(self.call('/api/typhoon/claim',claim)[0],200)
            self.assertTrue(self.call('/api/typhoon/claim',claim)[1]['duplicate'])
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],12)
            self.assertEqual(self.call('/api/overview')[1]['receiptCount'],3)
            self.assertEqual(self.call('/api/typhoon')[1]['counts']['queued'],1)
            self.assertIsNone(self.member_typhoon()['availableSlot'])
            self.assertEqual(self.member_typhoon()['receipts'],[])
            app.initialize()
            self.assertEqual(len(self.member_typhoon()['tickets']),1)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(receipts))[0],409)

    def test_typhoon_max_three_actual_receipts_and_threshold(self):
        with self.typhoon_clock():
            self.configure_typhoon(allowSmallReceipts=True)
            receipts=[self.verified(amount=400000) for _ in range(4)]
            self.assertFalse(self.member_typhoon()['eligible'])
            self.assertEqual(self.member_typhoon()['bestTotal'],1200000)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(receipts))[0],400)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(receipts[:3]))[0],400)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([receipts[0]]*3))[0],400)
            other=[self.verified(amount=1500000,code='TF-002',name='Bima')]
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(other))[0],409)
            self.assertEqual(self.call('/api/typhoon')[1]['counts']['queued'],0)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(other,'TF-002'))[0],200)

    def test_physical_receipt_uniqueness_across_members_and_request_ids(self):
        with self.typhoon_clock():
            original=self.verified(number='STR-001',merchant='Toy Store')
            self.assertTrue(self.call('/api/transactions',original)[1]['duplicate'])
            for fields in [dict(id=str(uuid.uuid4())),dict(id=str(uuid.uuid4()),memberCode='TF-002',firstName='Bima',merchant=' TOY  STORE ',receiptNumber=' str-001 ',purchasedAt='2026-12-12T19:01:00+07:00')]:
                retry={**original,**fields}
                self.assertEqual(self.call('/api/transactions',retry)[0],409)
            self.assertEqual(self.call('/api/transactions',{**original,'receiptNumber':'STR-002'})[0],409)
            self.assertEqual(self.call('/api/overview')[1]['receiptCount'],1)
            self.assertEqual(self.call('/api/overview')[1]['memberCount'],1)

    def test_typhoon_concurrent_operators_cannot_issue_two_tickets(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            receipts=[self.verified(amount=1500000) for _ in range(2)]
            claims=[self.claim_payload([receipt]) for receipt in receipts]
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda payload:self.call('/api/typhoon/claim',payload),claims))
            self.assertEqual(sorted(status for status,_ in results),[200,409])
            self.assertEqual(len(self.member_typhoon()['tickets']),1)
            with app.connect() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM typhoon_receipts').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM typhoon_audit').fetchone()[0],1)

    def test_typhoon_concurrent_retries_reserve_receipts_once(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            payload=self.claim_payload([self.verified(amount=1500000)])
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                results=list(pool.map(lambda _:self.call('/api/typhoon/claim',payload),range(5)))
            self.assertTrue(all(status==200 for status,_ in results))
            self.assertEqual(sum(not body['duplicate'] for _,body in results),1)
            self.assertEqual(len(self.member_typhoon()['tickets']),1)

    def test_typhoon_night_boundary_second_chance_and_midnight_close(self):
        with self.typhoon_clock('2026-12-12T21:59:59+07:00'):
            self.configure_typhoon()
            receipts=[self.verified(amount=1500000)]
            day=self.claim_payload(receipts)
            self.assertEqual(self.call('/api/typhoon/claim',day)[0],200)
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'day')
        with self.typhoon_clock('2026-12-12T22:00:00+07:00'):
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'night')
            self.assertEqual(self.member_typhoon()['availableSlot'],'night')
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(receipts))[0],409)
            fresh=[self.verified(amount=1500000,stamp='2026-12-12T22:00:00+07:00')]
            night=self.claim_payload(fresh)
            self.assertEqual(self.call('/api/typhoon/claim',night)[0],200)
            self.assertIsNone(self.member_typhoon()['availableSlot'])
            self.assertEqual(len(self.member_typhoon()['tickets']),2)
        with self.typhoon_clock('2026-12-13T00:00:00+07:00'):
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'closed')
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(fresh))[0],423)
            self.assertTrue(self.call('/api/typhoon/claim',night)[1]['duplicate'])

    def test_typhoon_receipt_window_and_late_arrival_policy(self):
        with self.typhoon_clock('2026-12-12T22:30:00+07:00'):
            self.configure_typhoon()
            old=[self.verified(amount=1500000)]
            self.assertEqual(self.member_typhoon()['receipts'],[])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(old))[0],409)
            self.configure_typhoon(nightReceiptAfter22=False)
            self.assertTrue(self.member_typhoon()['eligible'])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(old))[0],200)
            self.assertEqual(self.member_typhoon()['tickets'][0]['slot'],'night')
            self.assertIsNone(self.member_typhoon()['availableSlot'])

    def test_typhoon_optional_two_late_opportunities_still_need_distinct_receipts(self):
        with self.typhoon_clock('2026-12-12T23:00:00+07:00'):
            self.configure_typhoon(lateFirstGetsTwo=True)
            first=[self.verified(amount=1500000,stamp='2026-12-12T22:10:00+07:00')]
            second=[self.verified(amount=1500000,stamp='2026-12-12T22:20:00+07:00')]
            self.assertEqual(self.member_typhoon()['availableSlot'],'day')
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(first))[0],200)
            self.assertEqual(self.member_typhoon()['availableSlot'],'night')
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(first))[0],409)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(second))[0],200)
            self.assertIsNone(self.member_typhoon()['availableSlot'])

    def test_typhoon_minimum_300k_overrides_legacy_small_receipt_toggle(self):
        with self.typhoon_clock():
            self.configure_typhoon(allowSmallReceipts=False)
            receipts=[self.verified(amount=amount) for amount in [300000,400000,800000]]
            self.assertTrue(self.member_typhoon()['eligible'])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload(receipts))[0],200)
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],30)

    def test_typhoon_rules_lock_after_first_ticket_and_validate_types(self):
        with self.typhoon_clock():
            config=self.configure_typhoon()
            for changes in [dict(eventDate='invalid'),dict(allowSmallReceipts=1),dict(nightReceiptAfter22='false'),dict(lateFirstGetsTwo=None)]:
                self.assertEqual(self.call('/api/typhoon/rules',{**config,**changes})[0],400)
            self.call('/api/typhoon/claim',self.claim_payload([self.verified(amount=1500000)]))
            self.assertTrue(self.call('/api/typhoon/rules')[1]['locked'])
            self.assertEqual(self.call('/api/typhoon/rules',{**config,'eventDate':'2026-12-13'})[0],200)
            self.assertEqual(len(self.member_typhoon()['tickets']),1)
            for key in ('nightReceiptAfter22','lateFirstGetsTwo'):
                self.assertEqual(self.call('/api/typhoon/rules',{**config,key:not config[key]})[0],409)
            self.assertEqual(self.call('/api/typhoon/rules',config)[0],200)

    def test_typhoon_verified_legacy_receipts_do_not_duplicate_points(self):
        with self.typhoon_clock():
            old=self.purchase(amount=1500000)
            self.call('/api/transactions',old)
            self.configure_typhoon()
            self.assertFalse(self.member_typhoon()['eligible'])
            metadata=dict(id=old['id'],merchant='Legacy Store',receiptNumber='001',purchasedAt='2026-12-12T18:00:00+07:00')
            self.assertEqual(self.call('/api/transactions/receipt',metadata)[0],200)
            self.assertEqual(self.call('/api/transactions/receipt',metadata)[0],200)
            self.assertEqual(self.call('/api/transactions/receipt',{**metadata,'receiptNumber':'002'})[0],409)
            self.assertTrue(self.member_typhoon()['eligible'])
            self.assertEqual(self.call('/api/overview')[1]['receiptCount'],1)
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],30)

    def test_typhoon_status_lifecycle_audit_and_public_privacy(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            receipt=self.verified(amount=1500000)
            claim=self.claim_payload([receipt]);self.call('/api/typhoon/claim',claim)
            key=claim['id']
            self.assertEqual(self.call('/api/typhoon/status',dict(id=key,status='completed'))[0],409)
            for status in ['playing','playing','completed','completed']:
                self.assertEqual(self.call('/api/typhoon/status',dict(id=key,status=status))[0],200)
            self.assertEqual(self.call('/api/typhoon/status',dict(id=key,status='playing'))[0],409)
            with app.connect() as db:
                actions=[row[0] for row in db.execute('SELECT action FROM typhoon_audit ORDER BY id')]
                self.assertEqual(actions,['queued','playing','completed'])
            public=self.call('/api/typhoon',client=urllib.request.build_opener())[1]
            self.assertEqual(set(public['tickets'][0]),{'firstName','memberCode','slot','status'})
            self.assertEqual(public['counts']['completed'],1)
            exported=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/typhoon.csv')[2].decode('utf-8-sig'))))
            self.assertEqual(exported[0]['ID Tiket'],key)
            self.assertEqual(exported[0]['Nomor Struk'],receipt['receiptNumber'])
            self.assertEqual(exported[0]['Status'],'completed')
            transactions=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))
            self.assertEqual(transactions[0]['ID Tiket Typhoon'],key)
            self.assertEqual(transactions[0]['Poin Struk'],'30')

    def test_typhoon_receipt_validation_event_date_and_future_time(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            for fields in [dict(purchasedAt='2026-12-12T21:00:00+07:00'),dict(purchasedAt='2026-12-12T19:00'),dict(merchant=''),dict(receiptNumber='bad\nnumber')]:
                payload=self.purchase();payload.update(merchant='Toy Store',receiptNumber=str(uuid.uuid4()),purchasedAt='2026-12-12T19:00:00+07:00');payload.update(fields)
                self.assertEqual(self.call('/api/transactions',payload)[0],400)
            receipt=self.verified(amount=1500000,stamp='2026-12-11T19:00:00+07:00')
            self.assertFalse(self.member_typhoon()['eligible'])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([receipt]))[0],409)
        with self.typhoon_clock('2026-12-11T23:59:59+07:00'):
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'before')
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([receipt]))[0],423)


    def test_confirmed_typhoon_defaults_preserve_saved_rules(self):
        with app.connect() as db:
            app.typhoon.ensure_default_rules(db)
            self.assertEqual(app.typhoon.rules(db),dict(eventDate='2026-12-12',nightReceiptAfter22=True,allowSmallReceipts=True,lateFirstGetsTwo=False))
        self.configure_typhoon(allowSmallReceipts=False)
        with app.connect() as db:
            app.typhoon.ensure_default_rules(db)
            self.assertFalse(app.typhoon.rules(db)['allowSmallReceipts'])

    def test_typhoon_claim_uses_one_server_instant_at_session_boundary(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            payload=self.claim_payload([self.verified(amount=1500000)])
        with patch.object(app.typhoon,'now',side_effect=[datetime.fromisoformat('2026-12-12T21:59:59.999999+07:00'),datetime.fromisoformat('2026-12-12T22:00:00+07:00')]) as clock:
            self.assertEqual(self.call('/api/typhoon/claim',payload)[0],200)
            clock.assert_called_once()
        with app.connect() as db:
            self.assertEqual(db.execute('SELECT slot FROM typhoon_tickets').fetchone()[0],'day')

    def test_physical_receipt_concurrent_requests_are_saved_once(self):
        with self.typhoon_clock():
            original=self.purchase();original.update(merchant='Toy Store',receiptNumber='ONE-STRUK',purchasedAt='2026-12-12T19:00:00+07:00')
            copies=[{**original,'id':str(uuid.uuid4())} for _ in range(4)]
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                results=list(pool.map(lambda data:self.call('/api/transactions',data),copies))
            self.assertEqual(sorted(status for status,_ in results),[201,409,409,409])
            self.assertEqual(self.call('/api/overview')[1]['receiptCount'],1)

    def test_typhoon_suggestion_uses_fewer_receipts_when_one_is_enough(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            large=self.verified(amount=1500000)
            self.verified();self.verified()
            self.assertEqual(self.member_typhoon()['suggestedReceiptIds'],[large['id']])

    def test_typhoon_queue_is_fifo_even_with_identical_timestamps(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            for index,(name,code) in enumerate([('Bima','TF-002'),('Nadia','TF-001'),('Clara','TF-003')]):
                receipt=self.verified(amount=1500000,code=code,name=name)
                payload=self.claim_payload([receipt],code)
                payload['id']='ticket-'+str(999999999999999-index)
                self.assertEqual(self.call('/api/typhoon/claim',payload)[0],200)
            self.assertEqual([ticket['firstName'] for ticket in self.call('/api/typhoon')[1]['tickets']],['Bima','Nadia','Clara'])


    def batch(self, amounts=(300000,700000,500000), categories=('non_jewel','non_jewel','jewel'), code='TF-001', name='Nadia'):
        return {'id':str(uuid.uuid4()),'firstName':name,'memberCode':code,'receipts':[
          {'amount':amount,'category':categories[index%len(categories)],'merchant':'Toy Store','receiptNumber':str(uuid.uuid4())}
          for index,amount in enumerate(amounts)]}

    def test_batch_three_receipts_one_member_updates_both_programs_and_csv(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            payload=self.batch();status,result=self.call('/api/transactions/batch',payload)
            self.assertEqual(status,200);self.assertEqual(result['savedCount'],3)
            self.assertEqual(result['transactionPoints'],21);self.assertEqual(result['memberPoints'],21)
            self.assertTrue(result['typhoon']['eligible']);self.assertEqual(result['typhoon']['bestTotal'],1500000)
            rows=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))
            self.assertEqual([row['Jenis Belanja'] for row in rows],['Non-jewel','Non-jewel','Jewel'])
            self.assertEqual([row['Poin Struk'] for row in rows],['6','14','1'])
            self.assertEqual({row['ID Input'] for row in rows},{payload['id']})
            self.assertTrue(all(row['Waktu Belanja UTC'].startswith('2026-12-12T13:00') for row in rows))
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([{'id':payload['id']+'-'+str(i)} for i in range(1,4)]))[0],200)
            self.assertIsNone(self.member_typhoon()['availableSlot'])

    def test_batch_invalid_last_receipt_rolls_back_all_rows_and_customer(self):
        with self.typhoon_clock():
            payload=self.batch(amounts=(500000,700000,299999))
            self.assertEqual(self.call('/api/transactions/batch',payload)[0],400)
            overview=self.call('/api/overview')[1]
            self.assertEqual(overview['receiptCount'],0);self.assertEqual(overview['memberCount'],0)
            with app.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM purchase_batches').fetchone()[0],0)

    def test_batch_duplicate_last_physical_receipt_rolls_back_first_two(self):
        with self.typhoon_clock():
            existing=self.verified(amount=500000)
            payload=self.batch(code='TF-002',name='Bima')
            payload['receipts'][-1]['receiptNumber']=existing['receiptNumber']
            self.assertEqual(self.call('/api/transactions/batch',payload)[0],409)
            overview=self.call('/api/overview')[1]
            self.assertEqual(overview['receiptCount'],1);self.assertEqual(overview['memberCount'],1)

    def test_batch_retries_after_reload_and_concurrent_posts_save_once(self):
        with self.typhoon_clock():
            payload=self.batch()
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                results=list(pool.map(lambda _:self.call('/api/transactions/batch',payload),range(5)))
            self.assertTrue(all(status==200 for status,_ in results))
            self.assertEqual(sum(not result['duplicate'] for _,result in results),1)
            self.assertEqual(self.call('/api/overview')[1]['receiptCount'],3)
            app.initialize()
            self.assertTrue(self.call('/api/transactions/batch',payload)[1]['duplicate'])
            changed=json.loads(json.dumps(payload));changed['receipts'][0]['amount']=600000
            self.assertEqual(self.call('/api/transactions/batch',changed)[0],409)
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],21)

    def test_batch_requires_one_to_three_valid_receipts_and_authentication(self):
        anonymous=urllib.request.build_opener()
        self.assertEqual(self.call('/api/transactions/batch',self.batch(),client=anonymous)[0],401)
        for receipts in [[],[{}, {}, {}, {}],None,[1],['bad']]:
            payload=self.batch();payload['receipts']=receipts
            self.assertEqual(self.call('/api/transactions/batch',payload)[0],400)
        with self.typhoon_clock():
            for value in [True,300000.5,0,-1]:
                payload=self.batch();payload['receipts'][0]['amount']=value
                self.assertEqual(self.call('/api/transactions/batch',payload)[0],400)
            payload=self.batch();payload['receipts'][2]['receiptNumber']=payload['receipts'][0]['receiptNumber']
            self.assertEqual(self.call('/api/transactions/batch',payload)[0],409)
            self.assertEqual(self.call('/api/overview')[1]['receiptCount'],0)

    def test_archived_below_300k_receipt_cannot_be_used_for_typhoon(self):
        with self.typhoon_clock():
            self.configure_typhoon(allowSmallReceipts=True)
            good=self.verified(amount=1300000)
            with app.connect() as db:
                db.execute("INSERT INTO purchases(id,code,amount,category,merchant,receipt_number,receipt_day,purchased_at,merchant_key,receipt_key) VALUES('archived-small','TF-001',200000,'fnb','Toy Store','OLD','2026-12-12','2026-12-12T12:00:00+00:00','toystore','old')")
            self.assertFalse(self.member_typhoon()['eligible']);self.assertEqual(len(self.member_typhoon()['receipts']),1)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([good,{'id':'archived-small'}]))[0],409)
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],26)

    def test_test_clock_controls_are_disabled_in_production(self):
        self.assertEqual(self.call('/api/testing/session',{'phase':'night'})[0],404)
        self.assertNotIn(b'MODE UJI COBA',self.fetch_raw('/admin')[2])
        with patch.object(app,'TEST_MODE',True),patch.object(app.typhoon,'now',app.test_clock_now):
            app.set_test_session('day');self.configure_typhoon()
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'day')
            self.assertEqual(self.call('/api/testing/session',{'phase':'night'})[0],200)
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'night')
            self.assertIn(b'MODE UJI COBA',self.fetch_raw('/admin')[2])
            self.assertIn(b'test-session-night',self.fetch_raw('/admin')[2])
            self.assertIn(b'MODE UJI COBA',self.fetch_raw('/')[2])
            self.assertIn(b'data-health="connecting"',self.fetch_raw('/')[2])


    def test_trial_mode_refuses_the_production_database_path(self):
        for target in [app.DB,app.ROOT/'.data'/'leaderboard.sqlite3']:
            result=subprocess.run([sys.executable,str(app.ROOT/'server.py'),'--uji-coba','--test-database',str(target)],
              env={**os.environ,'DATABASE_PATH':str(app.DB)},capture_output=True,text=True,timeout=8)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Database uji harus berbeda',result.stderr)


    def scheduled_rules(self, **changes):
        config=dict(eventDate='2026-12-12',nightReceiptAfter22=True,allowSmallReceipts=True,lateFirstGetsTwo=False,
          startsAt='2026-12-12T18:00:00+07:00',nightStartsAt='2026-12-12T22:00:00+07:00',endsAt='2026-12-13T00:30:00+07:00')
        config.update(changes)
        return config

    def test_schedule_change_after_ticket_keeps_quota_history_and_receipt_usage(self):
        with self.typhoon_clock():
            config=self.configure_typhoon()
            receipt=self.verified(amount=1500000)
            ticket=self.claim_payload([receipt]);self.call('/api/typhoon/claim',ticket)
            with app.connect() as db:campaign=db.execute('SELECT campaign_id FROM typhoon_tickets').fetchone()[0]
            shifted={**config,'eventDate':'2026-12-13'}
            self.assertEqual(self.call('/api/typhoon/rules',shifted)[0],200)
            self.assertEqual(self.call('/api/typhoon')[1]['counts']['queued'],1)
        with self.typhoon_clock('2026-12-13T20:00:00+07:00'):
            fresh=self.verified(amount=1500000,stamp='2026-12-13T19:00:00+07:00')
            self.assertIsNone(self.member_typhoon()['availableSlot'])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([fresh]))[0],409)
            self.assertEqual(self.call('/api/typhoon/status',dict(id=ticket['id'],status='playing'))[0],200)
            self.assertEqual(self.call('/api/typhoon/status',dict(id=ticket['id'],status='completed'))[0],200)
        with self.typhoon_clock('2026-12-13T23:00:00+07:00'):
            fresh=self.verified(amount=1500000,stamp='2026-12-13T22:30:00+07:00')
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([fresh]))[0],200)
            self.assertEqual(len(self.member_typhoon()['tickets']),2)
            self.assertEqual(self.call('/api/typhoon')[1]['counts'],dict(queued=1,playing=0,completed=1))
            with app.connect() as db:
                self.assertEqual({r[0] for r in db.execute('SELECT campaign_id FROM typhoon_tickets')},{campaign})
                self.assertEqual(db.execute('SELECT COUNT(*) FROM typhoon_receipts').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM typhoon_settings_audit').fetchone()[0],2)

    def test_custom_schedule_controls_phase_receipts_and_cross_midnight_end(self):
        self.assertEqual(self.call('/api/typhoon/rules',self.scheduled_rules())[0],200)
        for stamp,expected in [('2026-12-12T17:59:59+07:00','before'),('2026-12-12T18:00:00+07:00','day'),
          ('2026-12-12T20:59:59+07:00','day'),('2026-12-12T22:00:00+07:00','night'),
          ('2026-12-13T00:29:59+07:00','night'),('2026-12-13T00:30:00+07:00','closed')]:
            with self.typhoon_clock(stamp):self.assertEqual(self.call('/api/typhoon')[1]['phase'],expected)
        with self.typhoon_clock('2026-12-13T00:15:00+07:00'):
            old=self.verified(amount=1500000,stamp='2026-12-12T20:59:00+07:00')
            fresh=self.verified(amount=1500000,stamp='2026-12-13T00:10:00+07:00')
            self.assertEqual([r['id'] for r in self.member_typhoon()['receipts']],[fresh['id']])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([old]))[0],409)
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([fresh]))[0],200)
            self.assertIn('22.00',self.call('/api/typhoon')[1]['phaseLabel'])
            self.assertIn('00.30',self.call('/api/typhoon')[1]['phaseLabel'])

    def test_schedule_can_extend_close_without_resetting_members(self):
        with self.typhoon_clock('2026-12-12T22:00:00+07:00'):
            settings=self.scheduled_rules(endsAt='2026-12-12T23:00:00+07:00')
            self.assertEqual(self.call('/api/typhoon/rules',settings)[0],200)
            receipt=self.verified(amount=1500000,stamp='2026-12-12T22:00:00+07:00')
            self.call('/api/typhoon/claim',self.claim_payload([receipt]))
        with self.typhoon_clock('2026-12-12T23:30:00+07:00'):
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'closed')
            self.assertEqual(self.call('/api/typhoon/rules',{**settings,'endsAt':'2026-12-13T00:30:00+07:00'})[0],200)
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'night')
            self.assertIsNone(self.member_typhoon()['availableSlot'])
            self.call('/api/collection',{'deadline':'2026-12-12T22:30:00+07:00'})
            self.assertEqual(self.call('/api/collection',{'deadline':None})[0],200)
            self.assertFalse(self.call('/api/collection')[1]['closed'])

    def test_invalid_schedule_is_rejected_without_changing_current_settings(self):
        config=self.scheduled_rules();self.call('/api/typhoon/rules',config)
        for changes in [dict(startsAt='bad'),dict(startsAt='2026-12-12T18:00:00'),dict(eventDate='2026-12-13'),
          dict(nightStartsAt='2026-12-12T17:00:00+07:00'),dict(endsAt='2026-12-12T17:00:00+07:00'),dict(endsAt=None)]:
            self.assertEqual(self.call('/api/typhoon/rules',{**config,**changes})[0],400)
            self.assertEqual(self.call('/api/typhoon/rules')[1]['rules'],config)
        self.assertEqual(self.call('/api/typhoon/rules',config,client=urllib.request.build_opener())[0],401)

    def test_night_first_member_cannot_gain_day_quota_by_moving_clock_back(self):
        with self.typhoon_clock('2026-12-12T23:00:00+07:00'):
            self.configure_typhoon()
            receipt=self.verified(amount=1500000,stamp='2026-12-12T22:30:00+07:00')
            self.call('/api/typhoon/claim',self.claim_payload([receipt]))
        with self.typhoon_clock('2026-12-12T20:00:00+07:00'):
            fresh=self.verified(amount=1500000)
            self.assertIsNone(self.member_typhoon()['availableSlot'])
            self.assertEqual(self.call('/api/typhoon/claim',self.claim_payload([fresh]))[0],409)
            self.assertEqual(len(self.member_typhoon()['tickets']),1)

    def test_trial_clock_can_be_set_freely_after_tickets(self):
        with patch.object(app,'TEST_MODE',True),patch.object(app.typhoon,'now',app.test_clock_now):
            app.set_test_session('day');self.configure_typhoon()
            self.call('/api/transactions/batch',self.batch(amounts=(1500000,),categories=('non_jewel',)))
            state=self.member_typhoon();self.call('/api/typhoon/claim',dict(id=str(uuid.uuid4()),memberCode='TF-001',receiptIds=state['suggestedReceiptIds']))
            self.assertEqual(self.call('/api/testing/session',{'serverNow':'2026-12-12T22:15:00+07:00'})[0],200)
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'night')
            self.assertEqual(len(self.member_typhoon()['tickets']),1)
            self.assertEqual(self.call('/api/testing/session',{'serverNow':'2026-12-12T22:15:00'})[0],400)
            self.assertEqual(self.call('/api/testing/session',{'serverNow':'bad'})[0],400)
            self.assertEqual(self.call('/api/testing/session',{'serverNow':'2026-12-11T20:00:00+07:00'})[0],200)
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'before')


    def test_legacy_tickets_migrate_without_losing_history_or_reopening_quota(self):
        legacy=Path(self.temp.name)/('ticket-legacy-'+str(uuid.uuid4())+'.sqlite3')
        with patch.object(app,'DB',legacy):
            with app.connect() as db:
                db.executescript("""
                  CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                  CREATE TABLE customers(code TEXT PRIMARY KEY,name TEXT NOT NULL);
                  CREATE TABLE purchases(id TEXT PRIMARY KEY,code TEXT REFERENCES customers(code),amount INTEGER,category TEXT,created_at TEXT);
                  CREATE TABLE typhoon_tickets(id TEXT PRIMARY KEY,code TEXT REFERENCES customers(code),event_date TEXT,slot TEXT,status TEXT,total INTEGER,created_at TEXT,updated_at TEXT,UNIQUE(code,event_date,slot));
                  CREATE TABLE typhoon_receipts(purchase_id TEXT PRIMARY KEY REFERENCES purchases(id),ticket_id TEXT REFERENCES typhoon_tickets(id));
                  CREATE TABLE typhoon_audit(id INTEGER PRIMARY KEY,ticket_id TEXT REFERENCES typhoon_tickets(id),action TEXT,created_at TEXT);
                  INSERT INTO customers VALUES('TF-001','Nadia');
                  INSERT INTO purchases VALUES('old-receipt','TF-001',1500000,'fnb','2026-12-12T12:00:00Z');
                  INSERT INTO typhoon_tickets VALUES('old-ticket','TF-001','2026-12-12','day','completed',1500000,'2026-12-12T12:00:00Z','2026-12-12T12:10:00Z');
                  INSERT INTO typhoon_receipts VALUES('old-receipt','old-ticket');
                  INSERT INTO typhoon_audit VALUES(1,'old-ticket','completed','2026-12-12T12:10:00Z');
                """)
                db.execute("INSERT INTO settings VALUES('typhoon_rules',?)",(json.dumps(app.typhoon.DEFAULT_RULES),))
            app.initialize();app.initialize()
            with self.typhoon_clock():
                state=self.member_typhoon()
                self.assertEqual(state['tickets'][0]['id'],'old-ticket');self.assertEqual(state['tickets'][0]['status'],'completed')
                self.assertIsNone(state['availableSlot']);self.assertEqual(state['memberPoints'],30)
                settings={**app.typhoon.DEFAULT_RULES,'eventDate':'2026-12-13'}
                self.assertEqual(self.call('/api/typhoon/rules',settings)[0],200)
                self.assertEqual(self.call('/api/typhoon')[1]['counts']['completed'],1)
            with self.typhoon_clock('2026-12-13T20:00:00+07:00'):
                self.assertIsNone(self.member_typhoon()['availableSlot'])
            with app.connect() as db:
                self.assertEqual(db.execute('SELECT campaign_id FROM typhoon_tickets').fetchone()[0],'event:2026-12-12')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM typhoon_receipts').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM typhoon_audit').fetchone()[0],1)


    def test_one_event_schedule_controls_countdown_and_typhoon_at_22(self):
        with self.typhoon_clock(),patch.object(app,'TEST_MODE',True):
            payload=dict(startsAt='2026-12-12T18:00:00+07:00',endsAt='2026-12-13T00:30:00+07:00')
            status,result=self.call('/api/event',payload)
            self.assertEqual(status,200)
            self.assertEqual(datetime.fromisoformat(result['collection']['deadline']),datetime.fromisoformat(payload['endsAt']))
            self.assertEqual(self.call('/api/collection')[1]['deadline'],self.call('/api/leaderboard')[1]['collection']['deadline'])
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'day')
            self.assertEqual(datetime.fromisoformat(result['schedule']['nightStartsAt']).hour,22)
            with app.connect() as db:self.assertIsNone(db.execute("SELECT 1 FROM settings WHERE key='collection_deadline'").fetchone())
        with self.typhoon_clock('2026-12-12T22:00:00+07:00'):
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'night')
        with self.typhoon_clock('2026-12-13T00:30:00+07:00'),patch.object(app,'TEST_MODE',True):
            self.assertTrue(self.call('/api/collection')[1]['closed'])
            self.assertEqual(self.call('/api/typhoon')[1]['phase'],'closed')

    def test_seed_has_30_members_public_top15_and_no_production_seed(self):
        self.assertEqual(self.call('/api/testing/seed',{})[0],404)
        with self.typhoon_clock(),patch.object(app,'TEST_MODE',True):
            self.call('/api/event',dict(startsAt='2026-12-12T00:00:00+07:00',endsAt='2026-12-13T00:00:00+07:00'))
            result=self.call('/api/testing/seed',{})
            self.assertEqual(result[0],200);self.assertEqual(result[1]['createdCount'],30)
            self.assertEqual(self.call('/api/testing/seed',{})[1]['createdCount'],0)
            self.assertEqual(self.call('/api/overview')[1]['memberCount'],30)
            public=self.call('/api/leaderboard')[1]['customers']
            self.assertEqual(len(public),15)
            self.assertEqual(public[0]['memberCode'],'DEMO-001');self.assertEqual(public[-1]['memberCode'],'DEMO-015')
            self.assertEqual(public[0]['points'],650);self.assertEqual(public[-1]['points'],412)
            self.assertEqual(len(list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/members.csv')[2].decode('utf-8-sig'))))),30)

    def test_unification_preserves_existing_main_deadline_and_ticket_identity(self):
        with self.typhoon_clock():
            self.configure_typhoon()
            receipt=self.verified(amount=1500000);self.call('/api/typhoon/claim',self.claim_payload([receipt]))
            self.call('/api/collection',dict(deadline='2026-12-13T01:00:00+07:00'))
            with app.connect() as db:app.unify_event(db)
            self.assertEqual(datetime.fromisoformat(self.call('/api/event')[1]['schedule']['endsAt']),datetime.fromisoformat('2026-12-13T01:00:00+07:00'))
            self.assertEqual(len(self.member_typhoon()['tickets']),1);self.assertIsNone(self.member_typhoon()['availableSlot'])
            self.assertEqual(self.call('/api/collection',dict(deadline=None))[0],400)
            self.assertEqual(self.call('/api/collection',dict(deadline='2026-12-13T02:00:00+07:00'))[0],200)
            self.assertEqual(datetime.fromisoformat(self.call('/api/event')[1]['schedule']['endsAt']),datetime.fromisoformat('2026-12-13T02:00:00+07:00'))

    def test_event_schedule_and_seed_require_admin_and_fixed_22_boundary(self):
        anonymous=urllib.request.build_opener()
        for path in ['/api/event','/api/testing/seed']:
            self.assertEqual(self.call(path,{},client=anonymous)[0],401)
        settings=self.scheduled_rules(nightStartsAt='2026-12-12T21:00:00+07:00')
        self.assertEqual(self.call('/api/typhoon/rules',settings)[0],400)
        self.assertEqual(self.call('/api/event',dict(startsAt='bad',endsAt='bad'))[0],400)
        status,headers,body=self.fetch_raw('/typhoon')
        self.assertEqual(status,200);self.assertIn(b'Top Spender',body);self.assertNotIn(b'queue-layout',body)

    def test_receipt_number_is_global_normalized_and_live_check_is_private(self):
        from urllib.parse import quote
        with self.typhoon_clock():
            self.verified(number=' INV-Ａ12 ')
            for number,merchant,stamp in [('inv-a12','Other Shop','2026-12-11T19:00:00+07:00'),(' I N V - A 1 2 ','Different','2026-12-12T18:00:00+07:00')]:
                data=self.purchase('Bima','TF-002');data.update(receiptNumber=number,merchant=merchant,purchasedAt=stamp)
                self.assertEqual(self.call('/api/transactions',data)[0],409)
            path='/api/receipts/check?number='+quote('inv-a12')
            self.assertTrue(self.call(path)[1]['exists'])
            self.assertEqual(self.call(path,client=urllib.request.build_opener())[0],401)
            self.assertEqual(self.call('/api/transactions')[1]['transactions'][0]['receiptNumber'],'INV-Ａ12')

    def test_global_receipt_concurrent_tenants_and_dates_save_once(self):
        with self.typhoon_clock():
            items=[]
            for i in range(5):
                data=self.purchase();data.update(receiptNumber='SAME-900',merchant='Shop '+str(i),purchasedAt=f'2026-12-{10+i%3:02}T18:00:00+07:00');items.append(data)
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
                results=list(pool.map(lambda data:self.call('/api/transactions',data),items))
            self.assertEqual(sorted(status for status,_ in results),[201,409,409,409,409])
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)

    def test_batch_duplicate_numbers_rollback_even_across_tenants(self):
        with self.typhoon_clock():
            data=self.batch();data['receipts'][2]['receiptNumber']=data['receipts'][0]['receiptNumber'].lower();data['receipts'][2]['merchant']='Another Shop'
            self.assertEqual(self.call('/api/transactions/batch',data)[0],409)
            self.assertEqual(self.call('/api/transactions')[1]['transactions'],[])
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'],[])

    def test_void_promotes_16th_member_and_preserves_audit_exports(self):
        records=[]
        for i in range(16):
            record=self.purchase(code=f'TF-{i:03}',amount=(40-i)*50000);records.append(record)
            self.assertEqual(self.call('/api/transactions',record)[0],201)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][-1]['memberCode'],'TF-014')
        payload={'id':records[0]['id'],'reason':'Nominal salah input'}
        first=self.call('/api/transactions/void',payload)
        self.assertEqual(first[0],200);self.assertEqual(first[1]['memberPoints'],0)
        self.assertTrue(self.call('/api/transactions/void',payload)[1]['duplicate'])
        result=self.call('/api/leaderboard')[1]['customers']
        self.assertEqual(result[0]['memberCode'],'TF-001');self.assertEqual(result[-1]['memberCode'],'TF-015')
        self.assertEqual(len(self.call('/api/transactions')[1]['transactions']),15)
        archived=self.call('/api/transactions?includeVoided=1&q=TF-000')[1]['transactions'][0]
        self.assertEqual(archived['points'],0);self.assertEqual(archived['voidReason'],payload['reason'])
        self.assertEqual(self.call('/api/overview')[1]['memberCount'],15)
        export=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/transactions.csv')[2].decode('utf-8-sig'))))
        row=next(row for row in export if row['ID Transaksi']==records[0]['id'])
        self.assertEqual(row['Poin Struk'],'0');self.assertEqual(row['Status Transaksi'],'Dibatalkan');self.assertEqual(row['Poin Sebelum Pembatalan'],'40');self.assertEqual(row['Alasan Pembatalan'],payload['reason'])
        with app.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM transaction_audit WHERE purchase_id=?',(records[0]['id'],)).fetchone()[0],1)
        self.assertEqual(self.call('/api/transactions',records[0])[1]['transactionPoints'],0)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'],result)
        app.initialize()
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'],result)

    def test_void_batch_replay_does_not_restore_cancelled_receipts(self):
        with self.typhoon_clock():
            data=self.batch();self.assertEqual(self.call('/api/transactions/batch',data)[0],200)
            for i in range(3):
                self.assertEqual(self.call('/api/transactions/void',{'id':data['id']+'-'+str(i+1),'reason':'Struk salah'} )[0],200)
            result=self.call('/api/transactions/batch',data)[1]
            self.assertTrue(result['duplicate']);self.assertEqual(result['cancelledCount'],3);self.assertEqual(result['transactionPoints'],0);self.assertEqual(result['memberPoints'],0)
            self.assertEqual(self.member_typhoon()['receiptCount'],0)

    def test_void_requires_auth_csrf_reason_and_has_no_partial_effects(self):
        record=self.purchase();self.call('/api/transactions',record)
        payload={'id':record['id'],'reason':'Nominal salah'}
        self.assertEqual(self.call('/api/transactions/void',payload,client=urllib.request.build_opener())[0],401)
        self.assertEqual(self.call('/api/transactions/void',payload,headers={'Content-Type':'application/json'})[0],403)
        for reason in ['',None,'ab','x'*301,'bad\nreason']:
            self.assertEqual(self.call('/api/transactions/void',{**payload,'reason':reason})[0],400)
        self.assertEqual(self.call('/api/transactions/void',{**payload,'id':'not-found'})[0],404)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.call('/api/transactions/void',payload),range(4)))
        self.assertEqual(sum(not result['duplicate'] for _,result in results),1)

    def test_voided_typhoon_ticket_is_held_without_reopening_quota_or_reusing_number(self):
        with self.typhoon_clock():
            self.configure_typhoon();receipt=self.verified(amount=1500000,number='USED-01')
            claim=self.claim_payload([receipt]);self.assertEqual(self.call('/api/typhoon/claim',claim)[0],200)
            self.call('/api/transactions/void',{'id':receipt['id'],'reason':'Nominal input salah'})
            state=self.member_typhoon();self.assertIsNone(state['availableSlot']);self.assertTrue(state['tickets'][0]['needsReview']);self.assertEqual(state['receiptCount'],0)
            self.assertEqual(self.call('/api/typhoon/status',{'id':claim['id'],'status':'playing'})[0],409)
            self.assertTrue(self.call('/api/overview')[1]['typhoon']['tickets'][0]['needsReview'])
        with self.typhoon_clock('2026-12-12T23:00:00+07:00'):
            self.verified(amount=1500000,number='used-01',stamp='2026-12-12T22:15:00+07:00')
            state=self.member_typhoon();self.assertEqual(state['memberPoints'],30);self.assertEqual(state['availableSlot'],'night');self.assertFalse(state['eligible']);self.assertEqual(state['receipts'],[])
            self.assertEqual(len(state['tickets']),1)

    def test_void_completed_game_keeps_game_history(self):
        with self.typhoon_clock():
            self.configure_typhoon();receipt=self.verified(amount=1500000)
            claim=self.claim_payload([receipt]);self.call('/api/typhoon/claim',claim)
            for status in ['playing','completed']:
                self.assertEqual(self.call('/api/typhoon/status',{'id':claim['id'],'status':status})[0],200)
            self.call('/api/transactions/void',{'id':receipt['id'],'reason':'Struk tidak sesuai'})
            state=self.member_typhoon();self.assertEqual(state['tickets'][0]['status'],'completed');self.assertTrue(state['tickets'][0]['needsReview']);self.assertIsNone(state['availableSlot'])
            export=list(csv.DictReader(io.StringIO(self.fetch_raw('/api/export/typhoon.csv')[2].decode('utf-8-sig'))))
            self.assertEqual(export[0]['Status Transaksi'],'Dibatalkan');self.assertEqual(export[0]['Tiket Perlu Pemeriksaan'],'Ya')

    def test_legacy_duplicate_migration_preserves_rows_and_flags_for_review(self):
        legacy=Path(self.temp.name)/('legacy-duplicates-'+str(uuid.uuid4())+'.sqlite3')
        with patch.object(app,'DB',legacy),self.typhoon_clock():
            app.initialize()
            with app.connect() as db:
                db.execute('DROP TRIGGER reject_duplicate_receipt_insert');db.execute('DROP TRIGGER reject_duplicate_receipt_update')
                db.execute("DELETE FROM settings WHERE key='receipt_identity_v2'")
                db.execute("INSERT INTO customers VALUES('OLD','Nadia')")
                for i,number in enumerate(['ABC-001','abc-001']):
                    db.execute('INSERT INTO purchases(id,code,amount,category,merchant,receipt_number,receipt_key) VALUES(?,?,?,?,?,?,?)',(f'old-row-{i}','OLD',500000,'non_jewel',f'Shop {i}',number,number))
            app.initialize();app.initialize()
            data=self.call('/api/transactions')[1];self.assertEqual(len(data['transactions']),2);self.assertEqual(data['duplicateReceiptCount'],1);self.assertTrue(all(row['duplicateNumber'] for row in data['transactions']))
            self.assertEqual(self.call('/api/transactions/void',{'id':'old-row-0','reason':'Duplikat terkonfirmasi'})[0],200)
            self.assertEqual(self.call('/api/transactions')[1]['duplicateReceiptCount'],0)
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)

    def test_legacy_receipt_attachment_obeys_global_identity(self):
        with self.typhoon_clock():
            self.verified(number='CHECK-01')
            legacy=self.purchase('Bima','TF-002');self.call('/api/transactions',legacy)
            payload={'id':legacy['id'],'merchant':'Another Tenant','receiptNumber':' check-01 ','purchasedAt':'2026-12-11T19:00:00+07:00'}
            self.assertEqual(self.call('/api/transactions/receipt',payload)[0],409)
            with app.connect() as db:
                self.assertIsNone(db.execute('SELECT receipt_key FROM purchases WHERE id=?',(legacy['id'],)).fetchone()[0])


    def test_database_trigger_blocks_duplicate_number_insert_and_restore(self):
        with self.typhoon_clock():
            first=self.verified(number='LOCK-01')
            with app.connect() as db:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO purchases(id,code,amount,category,receipt_key) VALUES('direct-duplicate','TF-001',500000,'fnb','lock-01')")
            self.call('/api/transactions/void',{'id':first['id'],'reason':'Nominal salah'})
            self.verified(number='LOCK-01')
            with app.connect() as db:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute('UPDATE purchases SET voided_at=NULL WHERE id=?',(first['id'],))
            self.assertEqual(self.call('/api/leaderboard')[1]['customers'][0]['points'],10)

if __name__ == '__main__':
    unittest.main()
