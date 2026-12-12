"""Vercel HTTP adapter. Responses are emitted only after Firestore commits."""
import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
from urllib.parse import urlsplit,parse_qs,urlencode
from google.cloud import firestore
import server
import typhoon
from cloud_store import Store,projected,key


def secret():
    value=os.environ.get('ADMIN_SESSION_SECRET','')
    password=os.environ.get('ADMIN_PASSWORD','')
    if len(value)<32 or not 12<=len(password)<=1024: raise RuntimeError('Admin credentials are not configured')
    return hmac.digest(value.encode(),password.encode(),'sha256')


def sign_session():
    payload=str(int(time.time())+43200)+'.'+secrets.token_hex(24)
    return payload+'.'+hmac.new(secret(),payload.encode(),hashlib.sha256).hexdigest()


def valid_session(token):
    try:
        expiry,nonce,signature=token.split('.')
        payload=expiry+'.'+nonce
        return int(expiry)>time.time() and hmac.compare_digest(signature,hmac.new(secret(),payload.encode(),hashlib.sha256).hexdigest())
    except (ValueError,TypeError): return False


class CloudHandler(server.Handler):
    def authorized(self): return valid_session(self.token())
    def session_cookie(self,token,age):
        secure='; Secure' if os.environ.get('VERCEL') or os.environ.get('COOKIE_SECURE')=='1' else ''
        return f'toy_admin={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}'
    def send_response(self,status,message=None):
        if getattr(self,'_capture',False): self._status=status
        else: super().send_response(status,message)
    def send_header(self,name,value):
        if getattr(self,'_capture',False): self._headers.append((name,value))
        else: super().send_header(name,value)
    def end_headers(self):
        if not getattr(self,'_capture',False): super().end_headers()
    def capture(self,method,db,body=b''):
        original_writer,original_reader=self.wfile,self.rfile
        self._capture=True;self._status=200;self._headers=[];self.wfile=io.BytesIO();self.rfile=io.BytesIO(body)
        try:
            with projected(db): getattr(server.Handler,'do_'+method)(self)
            return self._status,list(self._headers),self.wfile.getvalue()
        finally:
            self._capture=False;self.wfile=original_writer;self.rfile=original_reader
    def emit(self,response):
        status,headers,body=response
        self.send_response(status)
        for name,value in headers:self.send_header(name,value)
        self.end_headers();self.wfile.write(body)
    def do_GET(self): self.dispatch('GET')
    def do_POST(self): self.dispatch('POST')
    def dispatch(self,method):
        route=urlsplit(self.path).path;query=parse_qs(urlsplit(self.path).query)
        routed=query.pop('__route',[None])[0]
        if routed is not None:
            if not (routed.startswith('/api/') or routed=='/healthz'):
                return self.reply(404,{'error':'Endpoint tidak ditemukan.'})
            route=routed
            self.path=route+('?' + urlencode(query,doseq=True) if query else '')
        # Local cloud rehearsal serves the same static assets as the local application.
        if not route.startswith('/api/') and route!='/healthz':
            return server.Handler.do_GET(self) if method=='GET' else self.reply(404,{'error':'Endpoint tidak ditemukan.'})
        try:
            secret()  # Fail closed even if cloud environment variables are missing.
            if method=='GET' and route=='/api/session': return self.reply(200,{'authenticated':self.authorized()})
            if method=='POST':
                origin=self.headers.get('Origin')
                if (self.headers.get('X-Toy-Admin')!='1' or self.headers.get('Content-Type','').split(';')[0]!='application/json'
                    or (origin and urlsplit(origin).netloc!=self.headers.get('Host'))):
                    return self.reply(403,{'error':'Permintaan tidak diizinkan.'})
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=4096: raise ValueError()
                    body=self.rfile.read(length);data=json.loads(body)
                    if not isinstance(data,dict):raise ValueError()
                except (ValueError,json.JSONDecodeError): return self.reply(400,{'error':'Format permintaan tidak valid.'})
            store=Store()
            if method=='POST' and route=='/api/login':
                # A persistent global bucket also limits attempts spanning serverless instances.
                bucket=store.ref('login_limits',str(int(time.time())//300))
                @firestore.transactional
                def attempt(tx):
                    count=(store.read(bucket,tx) or {}).get('count',0)
                    if count>=10: return False
                    tx.set(bucket,{'count':count+1,'expiresAt':int(time.time())+600});return True
                if not attempt(store.client.transaction()): return self.reply(429,{'error':'Terlalu banyak percobaan. Coba lagi dalam 5 menit.'})
                password=data.get('password')
                if not isinstance(password,str) or not hmac.compare_digest(hashlib.sha256(password.encode()).digest(),hashlib.sha256(os.environ['ADMIN_PASSWORD'].encode()).digest()):
                    return self.reply(401,{'error':'Kata sandi salah.'})
                return self.reply(200,{'ok':True},self.session_cookie(sign_session(),43200))
            public=('/api/leaderboard','/api/collection','/api/typhoon','/healthz')
            if route not in public and not self.authorized():return self.reply(401,{'error':'Silakan masuk kembali.'})
            if method=='POST':
                if route=='/api/logout':return self.reply(200,{'ok':True},self.session_cookie('',0))
                if route.startswith('/api/testing/'):return self.reply(404,{'error':'Mode uji tidak tersedia di deployment online.'})
                allowed=('/api/event','/api/collection','/api/typhoon/rules','/api/typhoon/claim','/api/typhoon/status',
                         '/api/transactions','/api/transactions/batch','/api/transactions/void','/api/transactions/receipt','/api/transactions/classify')
                if route not in allowed:return self.reply(404,{'error':'Endpoint tidak ditemukan.'})
                return self.emit(store.mutate(route,data,lambda db:self.capture(method,db,body)))
            if route=='/healthz':
                store.meta();return self.reply(200,{'ok':True,'storage':'firestore'})
            meta=store.meta();settings=json.loads(meta['settings']['typhoon_rules'])
            start,night,end=typhoon.schedule(settings)
            collection={'deadline':end.isoformat(),'serverNow':typhoon.now().isoformat(),'unified':True,'closed':typhoon.now()>=end}
            dashboard={'configured':True,'eventDate':settings['eventDate'],'phase':typhoon.phase(settings),'phaseLabel':typhoon.phase_label(settings),
              'schedule':typhoon.schedule_data(settings),'counts':meta['counts'],'tickets':[],'serverNow':typhoon.now().isoformat()}
            if route=='/api/leaderboard':
                # Shared CDN caching prevents one Firestore read per spectator per poll.
                value={'customers':meta['leaders'],'collection':collection,'displayVersion':server.DISPLAY_VERSION}
                self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8')
                self.send_header('Cache-Control','public, max-age=0, s-maxage=2');self.send_header('Vercel-CDN-Cache-Control','s-maxage=2')
                payload=json.dumps(value).encode();self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload);return
            if route=='/api/collection':return self.reply(200,collection)
            if route=='/api/typhoon':return self.reply(200,dashboard)
            if route=='/api/event':return self.reply(200,{'rules':settings,'schedule':typhoon.schedule_data(settings),'collection':collection})
            if route=='/api/typhoon/rules':return self.reply(200,{'rules':settings,'schedule':typhoon.schedule_data(settings),'locked':sum(meta['counts'].values())>0})
            if route=='/api/typhoon/member':
                code=query.get('code',[''])[0]
                if not re.fullmatch(r'[A-Za-z0-9-]{1,24}',code):return self.reply(400,{'error':'Member code tidak valid.'})
                return self.reply(200,store.member(code.upper()))
            if route=='/api/receipts/check':
                number=query.get('number',[''])[0]
                if not 1<=len(number.strip())<=80:return self.reply(400,{'error':'Nomor struk tidak valid.'})
                identity=store.read(store.ref('receipt_identity',server.ledger.receipt_key(number))) or {}
                return self.reply(200,{'exists':bool(identity.get('activeId'))})
            if route=='/api/overview':
                dashboard['tickets']=[{'id':t['id'],'memberCode':t['code'],'firstName':t['customer_name'],'slot':t['slot'],'status':t['status'],'createdAt':t['created_at'],'needsReview':t.get('needsReview',False)} for t in meta['tickets']]
                return self.reply(200,{'typhoon':dashboard,'typhoonRules':settings,'typhoonRulesLocked':sum(meta['counts'].values())>0,
                   'topSpender':meta['topSpender'],'memberCount':meta['memberCount'],'receiptCount':meta['receiptCount'],'totalPoints':meta['totalPoints'],'collection':collection})
            if route in ('/api/share','/api/share/qr.svg'):
                db=store.read_database('/api/empty',{})
            elif route in ('/api/transactions','/api/uncategorized','/api/export/transactions.csv','/api/export/members.csv','/api/export/typhoon.csv'):
                db=store.read_database(route,query)
            else:return self.reply(404,{'error':'Endpoint tidak ditemukan.'})
            try:return self.emit(self.capture(method,db))
            finally:db.close()
        except typhoon.RuleError as error:return self.reply(error.status,{'error':str(error)})
        except Exception as error:
            if os.environ.get('FIRESTORE_EMULATOR_HOST') and os.environ.get('JOY_CLOUD_DEBUG')=='1':
                import traceback
                traceback.print_exc()
            # Do not send credential details, stack traces or receipt contents to the browser/log.
            print('Cloud request failed: '+type(error).__name__,flush=True)
            return self.reply(503,{'error':'Penyimpanan online belum tersedia. Periksa konfigurasi Firebase di Vercel, lalu coba lagi dengan ID input yang sama.'})
