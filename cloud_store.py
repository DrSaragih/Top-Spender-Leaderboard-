"""Durable Firestore records, atomic domain operations and inexpensive public projections.

SQLite is an in-memory calculation engine only. Firestore owns every durable record;
no SQLite file, serialized database, or process-global session stores cloud data.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta
import hashlib
import json
import os
import re
import sqlite3
import uuid
import random
import time
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter
from google.oauth2 import service_account
from google.api_core.exceptions import AlreadyExists,Aborted
import server
import typhoon
import ledger

TABLE_KEYS = {'customers':'code','purchases':'id','purchase_batches':'id',
              'typhoon_tickets':'id','typhoon_receipts':'purchase_id'}
AUDITS = ('transaction_audit','typhoon_audit','typhoon_settings_audit')


def key(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def memory_db(settings=None):
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    server.initialize_connection(db)
    if settings is not None:
        db.execute('DELETE FROM settings')
        db.executemany('INSERT INTO settings VALUES(?,?)',settings.items())
    else:
        typhoon.ensure_default_rules(db);server.unify_event(db)
    db.commit()
    return db


@contextmanager
def projected(db):
    token=server.REQUEST_DB.set(db)
    try: yield
    finally: server.REQUEST_DB.reset(token)


def rows(db,table):
    return [dict(row) for row in db.execute('SELECT * FROM '+table)]


def import_rows(db,table,records):
    columns={r['name'] for r in db.execute('PRAGMA table_info('+table+')')}
    for record in records:
        data={k:v for k,v in record.items() if k in columns}
        if not data: continue
        names=list(data)
        db.execute('INSERT OR REPLACE INTO '+table+'('+','.join(names)+') VALUES('+','.join('?' for _ in names)+')',list(data.values()))


def rank_key(summary,code):
    return ('0' if summary and summary['eligibleCount'] else '1')+f':{10**12-(summary or {}).get("points",0):013d}:'+code


def rule_signature(settings):
    return key(json.dumps(settings,sort_keys=True))


def profile(db,code):
    settings=typhoon.rules(db)
    start,night,end=typhoon.schedule(settings)
    summary=next((dict(row) for row in server.standings(db) if row['memberCode']==code),{})
    states={}
    for phase,at in [('day',min(night,end)-timedelta(microseconds=1)),('night',end-timedelta(microseconds=1))]:
        state=typhoon.member(db,code,at=at)
        # Preserve exact eligibility and the best three; bound only the optional selection list.
        chosen={r['id'] for r in sorted(state['receipts'],key=lambda r:-r['amount'])[:100]}
        state['selectionTruncated']=len(state['receipts'])>100
        state['receipts']=[r for r in state['receipts'] if r['id'] in chosen]
        state['unverifiedReceipts']=state['unverifiedReceipts'][:100]
        state.update(memberPoints=summary.get('points',0),receiptCount=summary.get('count',0))
        states[phase]=state
    return states,summary


class Store:
    def __init__(self,client=None,event_id=None):
        event_id=event_id or os.environ.get('FIREBASE_EVENT_ID','midnight-sale-2026-12-12')
        if not re.fullmatch(r'[a-zA-Z0-9-]{1,80}',event_id): raise ValueError('Invalid FIREBASE_EVENT_ID')
        if client is None:
            project=os.environ.get('FIREBASE_PROJECT_ID')
            if not project: raise RuntimeError('FIREBASE_PROJECT_ID is required')
            if os.environ.get('FIRESTORE_EMULATOR_HOST'):
                if os.environ.get('VERCEL'): raise RuntimeError('Emulator is disabled on Vercel')
                client=firestore.Client(project=project)
            else:
                info=json.loads(os.environ.get('FIREBASE_SERVICE_ACCOUNT_JSON','{}'))
                if info.get('project_id')!=project: raise RuntimeError('Firebase credential project does not match')
                credentials=service_account.Credentials.from_service_account_info(info)
                client=firestore.Client(project=project,credentials=credentials)
        self.client=client;self.root=client.collection('toy_events').document(event_id)

    def ref(self,table,identity): return self.root.collection(table).document(key(identity))
    def read(self,ref,tx=None):
        snap=ref.get(transaction=tx)
        return snap.to_dict() if snap.exists else None
    def query(self,table,code=None,tx=None,limit=None,order=None):
        query=self.root.collection(table)
        if code is not None: query=query.where(filter=FieldFilter('code','==',code))
        if order: query=query.order_by(order)
        if limit: query=query.limit(limit)
        return [s.to_dict() for s in query.stream(transaction=tx)]

    def meta(self):
        saved=self.read(self.root)
        if saved:
            if saved.get('migrationState','ready')!='ready': raise RuntimeError('Data migration is in progress')
            return saved
        db=memory_db()
        try:
            return {'settings':{r['key']:r['value'] for r in db.execute('SELECT * FROM settings')},
                    'revision':0,'leaders':[],'topSpender':[],'memberCount':0,'receiptCount':0,'totalPoints':0,
                    'tickets':[],'counts':{'queued':0,'playing':0,'completed':0}}
        finally: db.close()

    def _scope(self,db,meta,route,data,tx):
        code=data.get('memberCode','')
        if not isinstance(code,str): code=''
        code=code.upper()
        target=None
        if route in ('/api/transactions/void','/api/transactions/receipt','/api/transactions/classify'):
            target=self.read(self.ref('purchases',data.get('id','')),tx)
            code=target['code'] if target else ''
        elif route=='/api/typhoon/status':
            target=self.read(self.ref('typhoon_tickets',data.get('id','')),tx)
            code=target['code'] if target else ''
        customer=self.read(self.ref('customers',code),tx) if code else None
        purchases=self.query('purchases',code,tx) if code else []
        tickets=self.query('typhoon_tickets',code,tx) if code else []
        # Request IDs are globally unique, even when a retry supplies another member.
        if route=='/api/transactions':
            previous=self.read(self.ref('purchases',data.get('id','')),tx)
            if previous and all(p['id']!=previous['id'] for p in purchases): purchases.append(previous)
        if route=='/api/typhoon/claim':
            previous=self.read(self.ref('typhoon_tickets',data.get('id','')),tx)
            if previous and all(t['id']!=previous['id'] for t in tickets): tickets.append(previous)
        identities={p['receipt_key'] for p in purchases if p.get('receipt_key')}
        inputs=data.get('receipts',[]) if route.endswith('/batch') else [data]
        if isinstance(inputs,list):
            for item in inputs:
                if isinstance(item,dict) and isinstance(item.get('receiptNumber'),str): identities.add(ledger.receipt_key(item['receiptNumber']))
        identity_docs={number:self.read(self.ref('receipt_identity',number),tx) or {'key':number} for number in identities}
        known={p['id'] for p in purchases}
        for identity in identity_docs.values():
            for field in ('activeId','consumedId'):
                pid=identity.get(field)
                if pid and pid not in known:
                    extra=self.read(self.ref('purchases',pid),tx)
                    if extra: purchases.append(extra);known.add(pid)
        import_rows(db,'customers',[customer] if customer else [])
        # Other members are needed only to enforce global physical receipt identity.
        for p in purchases:
            if p['code']!=code: import_rows(db,'customers',[{'code':p['code'],'name':p.get('customer_name','Member')}])
        import_rows(db,'purchases',purchases)
        import_rows(db,'typhoon_tickets',tickets)
        refs=[{'purchase_id':p['id'],'ticket_id':p['used_ticket_id']} for p in purchases if p.get('used_ticket_id')]
        import_rows(db,'typhoon_receipts',refs)
        batch=self.read(self.ref('purchase_batches',data.get('id','')),tx) if route.endswith('/batch') else None
        if batch: import_rows(db,'purchase_batches',[batch])
        # A schedule change must see existing quota even when no member is selected.
        if not code:
            existing=self.query('typhoon_tickets',tx=tx,limit=1)
            import_rows(db,'typhoon_tickets',existing)
        db.commit()
        return code,customer,purchases,tickets,identity_docs

    def mutate(self,route,data,invoke):
        # Reserve a real root before opening concurrent query transactions. This gives
        # every writer the same first lock, including the very first receipts of an event.
        for attempt in range(5):
            if self.read(self.root): break
            try:
                self.root.create(self.meta())
                break
            except AlreadyExists: break
            except Aborted:
                if attempt==4: raise
                time.sleep(random.uniform(.05,.15)*(attempt+1))
        @firestore.transactional
        def operation(tx):
            meta=self.read(self.root,tx) or self.meta()
            if meta.get('migrationState','ready')!='ready': raise RuntimeError('Data migration is in progress')
            db=memory_db(meta['settings'])
            try:
                code,customer,purchases,tickets,identities=self._scope(db,meta,route,data,tx)
                candidates=self.query('customers',tx=tx,limit=16,order='rankKey')
                queue=self.query('typhoon_tickets',tx=tx,limit=132,order='queueKey')
                before={table:{r[TABLE_KEYS[table]]:r for r in rows(db,table)} for table in TABLE_KEYS}
                response=invoke(db)
                if response[0]>=400: return response
                after={table:{r[TABLE_KEYS[table]]:r for r in rows(db,table)} for table in TABLE_KEYS}
                revision=meta.get('revision',0)+1
                settings={r['key']:r['value'] for r in db.execute('SELECT * FROM settings')}
                states,summary=profile(db,code) if code else ({},{})
                member_doc=None
                if code and code in after['customers']:
                    member_doc={**after['customers'][code],'standing':summary,'profiles':states,
                                'rulesSignature':rule_signature(settings),'rankKey':rank_key(summary,code)}
                changed_tickets={}
                for table,records in after.items():
                    for identity,record in records.items():
                        if record==before[table].get(identity): continue
                        document=dict(record)
                        if table=='customers': continue
                        if table=='purchases':
                            document['customer_name']=after['customers'].get(record['code'],{}).get('name','Member')
                            stamp=datetime.fromisoformat(record['created_at'].replace('Z','+00:00')).timestamp()
                            document['historyKey']=f'{10**20-int(stamp*1000000):021d}:'+record['id']
                            document['activeHistoryKey']=('1' if record.get('voided_at') else '0')+':'+document['historyKey']
                            used=after['typhoon_receipts'].get(identity)
                            if used: document['used_ticket_id']=used['ticket_id']
                        if table=='typhoon_tickets':
                            document.update(customer_name=after['customers'].get(record['code'],{}).get('name','Member'),
                              needsReview=typhoon.ticket_needs_review(db,identity),sequence=revision,
                              queueKey={'playing':'0','queued':'1','completed':'2'}[record['status']]+':'+record['created_at']+f':{revision:014d}:'+identity)
                            changed_tickets[identity]=document
                        tx.set(self.ref(table,identity),document)
                # Claiming a receipt updates its archival row and permanent consumption marker.
                for pid,link in after['typhoon_receipts'].items():
                    if link==before['typhoon_receipts'].get(pid): continue
                    purchase=after['purchases'][pid]
                    tx.update(self.ref('purchases',pid),{'used_ticket_id':link['ticket_id']})
                    number=purchase.get('receipt_key')
                    if number: identities.setdefault(number,{'key':number}).update(consumedId=pid,consumedTicketId=link['ticket_id'])
                for number,identity in identities.items():
                    active=[p for p in after['purchases'].values() if p.get('receipt_key')==number and not p.get('voided_at')]
                    identity['activeId']=active[0]['id'] if active else None
                    tx.set(self.ref('receipt_identity',number),identity)
                # Voiding can invalidate a queued ticket without changing its status/quota.
                for ticket in tickets:
                    tid=ticket['id']
                    review=typhoon.ticket_needs_review(db,tid)
                    if review!=ticket.get('needsReview',False):
                        changed={**ticket,'needsReview':review};changed_tickets[tid]=changed
                        tx.update(self.ref('typhoon_tickets',tid),{'needsReview':review})
                if member_doc: tx.set(self.ref('customers',code),member_doc)
                for table in AUDITS:
                    for audit in rows(db,table): tx.set(self.root.collection(table).document(uuid.uuid4().hex),audit)
                old_summary=(customer or {}).get('standing',{})
                old_active=sum(1 for p in purchases if p['code']==code and not p.get('voided_at'))
                new_active=sum(1 for p in after['purchases'].values() if p['code']==code and not p.get('voided_at'))
                if code:
                    meta['receiptCount']=meta.get('receiptCount',0)+new_active-old_active
                    meta['memberCount']=meta.get('memberCount',0)+int(new_active>0)-int(old_active>0)
                    meta['totalPoints']=meta.get('totalPoints',0)+summary.get('points',0)-old_summary.get('points',0)
                ranked={c['code']:c for c in candidates}
                if member_doc: ranked[code]=member_doc
                leaders=sorted((c for c in ranked.values() if c.get('standing',{}).get('eligibleCount')),key=lambda c:c['rankKey'])[:15]
                meta['topSpender']=[c['standing'] for c in leaders]
                meta['leaders']=[{k:c['standing'][k] for k in ('firstName','memberCode','points')} for c in leaders]
                counts=dict(meta.get('counts',{'queued':0,'playing':0,'completed':0}))
                for tid,ticket in after['typhoon_tickets'].items():
                    old=before['typhoon_tickets'].get(tid)
                    if not old or old['status']!=ticket['status']:
                        if old: counts[old['status']]-=1
                        counts[ticket['status']]+=1
                queued={t['id']:t for t in queue};queued.update(changed_tickets)
                meta['tickets']=sorted(queued.values(),key=lambda t:t['queueKey'])[:130]
                meta.update(settings=settings,counts=counts,revision=revision)
                tx.set(self.root,meta)
                return response
            finally: db.close()
        return operation(self.client.transaction(max_attempts=8))

    def member(self,code):
        meta=self.meta();saved=self.read(self.ref('customers',code))
        if saved and saved.get('rulesSignature')!=rule_signature(meta['settings']):
            self.mutate('/api/profile-refresh',{'memberCode':code},lambda db:(200,[],b''))
            saved=self.read(self.ref('customers',code))
            meta=self.meta()
        settings=json.loads(meta['settings']['typhoon_rules']);phase=typhoon.phase(settings)
        if saved: state=dict(saved['profiles']['night' if phase=='night' else 'day'])
        else:
            db=memory_db(meta['settings'])
            try: state={**typhoon.member(db,code),'memberPoints':0,'receiptCount':0}
            finally: db.close()
        state.update(phase=phase,phaseLabel=typhoon.phase_label(settings))
        if phase not in ('day','night'): state.update(eligible=False,availableSlot=None)
        return state

    def read_database(self,route,query):
        meta=self.meta();db=memory_db(meta['settings'])
        if route.endswith('/members.csv'):
            # The regular CSV formatter uses a projection of all archival purchases.
            purchases=self.query('purchases')
        elif route.endswith('/typhoon.csv'):
            purchases=self.query('purchases');import_rows(db,'typhoon_tickets',self.query('typhoon_tickets'))
        elif '/export/' in route or query.get('q') or route=='/api/uncategorized': purchases=self.query('purchases')
        else: purchases=self.query('purchases',limit=100,order='historyKey' if query.get('includeVoided')==['1'] else 'activeHistoryKey')
        purchases.sort(key=lambda p:(p['created_at'],p['id']))
        names={p['code']:p.get('customer_name','Member') for p in purchases}
        import_rows(db,'customers',[{'code':c,'name':n} for c,n in names.items()])
        import_rows(db,'purchases',purchases)
        import_rows(db,'typhoon_receipts',[{'purchase_id':p['id'],'ticket_id':p['used_ticket_id']} for p in purchases if p.get('used_ticket_id')])
        db.commit();return db
