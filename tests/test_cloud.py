"""Integration tests against Google's Firestore emulator; never use production credentials."""
import concurrent.futures
from datetime import datetime
import io
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error
import http.cookiejar
import uuid

@unittest.skipUnless(os.environ.get('FIRESTORE_EMULATOR_HOST'),'Requires Firestore emulator')
class CloudTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['FIREBASE_PROJECT_ID']='demo-joy-cloud'
        os.environ['ADMIN_PASSWORD']='test-password-only'
        os.environ['ADMIN_SESSION_SECRET']='test-session-secret-only-'+('x'*40)
        import cloud_handler
        cls.module=cloud_handler
        cls.servers=[cloud_handler.server.ThreadingHTTPServer(('127.0.0.1',0),cloud_handler.CloudHandler) for _ in range(2)]
        for s in cls.servers:threading.Thread(target=s.serve_forever,daemon=True).start()
        cls.bases=[f'http://127.0.0.1:{s.server_port}' for s in cls.servers]
    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:s.shutdown();s.server_close()
    def setUp(self):
        os.environ['FIREBASE_EVENT_ID']='test-'+uuid.uuid4().hex
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.clock=patch.object(self.module.typhoon,'now',return_value=datetime.fromisoformat('2026-12-12T20:00:00+07:00'));self.clock.start();self.addCleanup(self.clock.stop)
        self.assertEqual(self.call('/api/login',{'password':'test-password-only'})[0],200)
    def call(self,path,data=None,base=None,client=None):
        r=urllib.request.Request((base or self.bases[0])+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-Toy-Admin':'1'} if data is not None else {})
        try:response=(client or self.client).open(r)
        except urllib.error.HTTPError as e:response=e
        body=response.read()
        return response.status,json.loads(body) if 'application/json' in response.headers.get('Content-Type','') else body
    def batch(self,code='TF-001',name='Nadia',number=None,amount=1500000):
        return {'id':str(uuid.uuid4()),'firstName':name,'memberCode':code,'receipts':[{'merchant':'Store','receiptNumber':number or str(uuid.uuid4()),'amount':amount,'category':'non_jewel'}]}
    def test_batch_survives_instances_and_duplicate_global(self):
        data=self.batch(number='ABC-01')
        status,result=self.call('/api/transactions/batch',data);self.assertEqual(status,200,result)
        self.assertEqual(result['memberPoints'],30)
        self.assertEqual(self.call('/api/leaderboard',base=self.bases[1])[1]['customers'][0]['points'],30)
        self.assertTrue(self.call('/api/transactions/batch',data,base=self.bases[1])[1]['duplicate'])
        duplicate=self.batch('TF-002','Bima',number=' a b c - 01 ');duplicate['receipts'][0]['merchant']='Different'
        self.assertEqual(self.call('/api/transactions/batch',duplicate)[0],409)
        self.assertEqual(self.call('/api/overview')[1]['receiptCount'],1)
        self.assertEqual(len(self.call('/api/transactions')[1]['transactions']),1)
    def test_concurrent_duplicate_and_batch_atomicity(self):
        items=[self.batch(code='TF-00'+str(i),number='SAME') for i in range(4)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda d:self.call('/api/transactions/batch',d),items))
        self.assertEqual(sorted(s for s,_ in results),[200,409,409,409],results)
        bad=self.batch('TF-999');bad['receipts']*=2
        self.assertEqual(self.call('/api/transactions/batch',bad)[0],409)
        self.assertEqual(self.call('/api/overview')[1]['receiptCount'],1)
    def test_typhoon_void_export_and_second_opportunity(self):
        data=self.batch(number='USED-1');status,result=self.call('/api/transactions/batch',data);self.assertEqual(status,200,result)
        pid=data['id']+'-1';claim={'id':str(uuid.uuid4()),'memberCode':'TF-001','receiptIds':[pid]}
        status,result=self.call('/api/typhoon/claim',claim);self.assertEqual(status,200,result)
        state=self.call('/api/typhoon/member?code=TF-001')[1];self.assertIsNone(state['availableSlot'])
        status,result=self.call('/api/transactions/void',{'id':pid,'reason':'Nominal salah'});self.assertEqual(status,200,result)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'],[])
        state=self.call('/api/typhoon/member?code=TF-001')[1];self.assertTrue(state['tickets'][0]['needsReview'])
        self.assertEqual(self.call('/api/typhoon/status',{'id':claim['id'],'status':'playing'})[0],409)
        self.assertIn(b'Nominal salah',self.call('/api/export/transactions.csv')[1])
        self.assertIn(b'Dibatalkan',self.call('/api/export/typhoon.csv')[1])
        self.assertTrue(self.call('/api/transactions/batch',data)[1]['cancelledCount'])
        with patch.object(self.module.typhoon,'now',return_value=datetime.fromisoformat('2026-12-12T23:00:00+07:00')):
            corrected=self.batch(number='USED-1');self.assertEqual(self.call('/api/transactions/batch',corrected)[0],200)
            state=self.call('/api/typhoon/member?code=TF-001')[1];self.assertEqual(state['availableSlot'],'night');self.assertFalse(state['eligible'])
            fresh=self.batch(number='NEW-NIGHT');self.assertEqual(self.call('/api/transactions/batch',fresh)[0],200)
            state=self.call('/api/typhoon/member?code=TF-001')[1];self.assertTrue(state['eligible'])
            night={'id':str(uuid.uuid4()),'memberCode':'TF-001','receiptIds':[fresh['id']+'-1']}
            self.assertEqual(self.call('/api/typhoon/claim',night)[0],200)
            self.assertIsNone(self.call('/api/typhoon/member?code=TF-001')[1]['availableSlot'])
    def test_schedule_refresh_and_auth(self):
        d=self.batch();self.call('/api/transactions/batch',d)
        self.assertEqual(self.call('/api/session',base=self.bases[1])[1]['authenticated'],True)
        schedule={'startsAt':'2026-12-13T10:00:00+07:00','endsAt':'2026-12-14T00:00:00+07:00'}
        status,result=self.call('/api/event',schedule);self.assertEqual(status,200,result)
        state=self.call('/api/typhoon/member?code=TF-001')[1];self.assertEqual(state['phase'],'before');self.assertFalse(state['eligible'])
        self.assertEqual(self.call('/api/testing/seed',{})[0],404)
        self.call('/api/logout',{});self.assertFalse(self.call('/api/session')[1]['authenticated'])
        self.assertEqual(self.call('/api/transactions')[0],401)
    def test_top15_promotes_next_and_search(self):
        first=None
        for i in range(16):
            d=self.batch(code=f'TF-{i:03}',amount=(50-i)*50000)
            status,result=self.call('/api/transactions/batch',d);self.assertEqual(status,200,result)
            if i==0:first=d
        self.assertEqual(len(self.call('/api/leaderboard')[1]['customers']),15)
        status,result=self.call('/api/transactions/void',{'id':first['id']+'-1','reason':'Salah input'});self.assertEqual(status,200,result)
        self.assertEqual(self.call('/api/leaderboard')[1]['customers'][-1]['memberCode'],'TF-015')
        self.assertEqual(len(self.call('/api/transactions?q=TF-015')[1]['transactions']),1)

    def test_rewritten_routes_and_private_exports(self):
        self.assertEqual(self.call('/api/index?__route=/api/session')[1]['authenticated'],True)
        self.assertEqual(self.call('/api/index?__route=/api/leaderboard')[0],200)
        self.assertEqual(self.call('/api/index?__route=/.env')[0],404)
        anonymous=urllib.request.build_opener()
        self.assertEqual(self.call('/api/index?__route=/api/transactions',client=anonymous)[0],401)
        self.assertEqual(self.call('/api/index?__route=/api/export/transactions.csv',client=anonymous)[0],401)

    def test_migration_keeps_receipts_tickets_and_source_unchanged(self):
        import tempfile,hashlib
        from tools.migrate_firestore import prepare,migrate
        from cloud_store import Store,memory_db,projected
        source=memory_db()
        with projected(source):
            payload=self.batch(number='MIGRATE-01')
            self.module.server.save_batch(source,payload)
            self.module.typhoon.claim(source,{'id':str(uuid.uuid4()),'memberCode':'TF-001','receiptIds':[payload['id']+'-1']})
        source.commit()
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'source.sqlite3'
            target=__import__('sqlite3').connect(path);source.backup(target);target.close();source.close()
            before=hashlib.sha256(path.read_bytes()).hexdigest()
            copy=prepare(path)
            try:migrate(copy,Store())
            finally:copy.close()
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)
        state=self.call('/api/typhoon/member?code=TF-001')[1]
        self.assertEqual(state['memberPoints'],30);self.assertEqual(len(state['tickets']),1);self.assertIsNone(state['availableSlot'])
        self.assertEqual(self.call('/api/transactions')[1]['transactions'][0]['receiptNumber'],'MIGRATE-01')
        copy=memory_db()
        with self.assertRaises(SystemExit):migrate(copy,Store())
        copy.close()

    def test_global_request_ids_cannot_overwrite_another_member(self):
        one=self.batch(number='FIRST-ID');self.assertEqual(self.call('/api/transactions/batch',one)[0],200)
        single={'id':one['id']+'-1','firstName':'Bima','memberCode':'TF-002','amount':500000,'category':'non_jewel',
                'merchant':'Other','receiptNumber':'SECOND-ID','purchasedAt':'2026-12-12T19:00:00+07:00'}
        self.assertEqual(self.call('/api/transactions',single)[0],409)
        claim={'id':str(uuid.uuid4()),'memberCode':'TF-001','receiptIds':[one['id']+'-1']}
        self.assertEqual(self.call('/api/typhoon/claim',claim)[0],200)
        two=self.batch('TF-002','Bima',number='SECOND-MEMBER');self.assertEqual(self.call('/api/transactions/batch',two)[0],200)
        self.assertEqual(self.call('/api/typhoon/claim',{**claim,'memberCode':'TF-002','receiptIds':[two['id']+'-1']})[0],409)
        self.assertEqual(self.call('/api/overview')[1]['typhoon']['counts']['queued'],1)
        self.assertEqual(self.call('/api/typhoon/member?code=TF-001')[1]['memberPoints'],30)
