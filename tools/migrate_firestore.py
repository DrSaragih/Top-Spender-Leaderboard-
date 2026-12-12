"""Validate/copy an existing event to an EMPTY Firestore namespace. Source SQLite is read-only."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
import typhoon
import ledger
from cloud_store import Store,import_rows,profile,rank_key,rule_signature,rows,TABLE_KEYS,AUDITS


def prepare(path):
    source=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    source.backup(db);source.close()
    server.initialize_connection(db);typhoon.ensure_default_rules(db);server.unify_event(db)
    if ledger.conflict_count(db):raise SystemExit('Ada nomor struk aktif ganda. Batalkan duplikat pada admin lokal sebelum migrasi.')
    db.commit()
    return db


def migrate(db,store):
    existing=store.read(store.root)
    if existing and (existing.get('revision',0)>0 or existing.get('migrationState','ready')!='ready'):
        raise SystemExit('Namespace Firebase sudah berisi data. Migrasi dibatalkan untuk mencegah penimpaan.')
    settings={r['key']:r['value'] for r in db.execute('SELECT * FROM settings')}
    fingerprint=hashlib.sha256(json.dumps(rows(db,'purchases'),sort_keys=True).encode()).hexdigest()
    @__import__('google.cloud.firestore',fromlist=['transactional']).transactional
    def reserve(tx):
        current=store.read(store.root,tx)
        if current and (current.get('revision',0)>0 or current.get('migrationState','ready')!='ready'):raise RuntimeError('Target is not empty')
        tx.set(store.root,{'migrationState':'loading','migrationFingerprint':fingerprint})
    reserve(store.client.transaction())
    pending=[]
    def enqueue(ref,data):
        pending.append((ref,data))
        if len(pending)>=300:flush()
    def flush():
        if not pending:return
        batch=store.client.batch()
        for ref,data in pending:batch.set(ref,data)
        batch.commit();pending.clear()
    names={r['code']:r['name'] for r in db.execute('SELECT * FROM customers')}
    standings={r['memberCode']:dict(r) for r in server.standings(db)}
    refs={r['purchase_id']:r['ticket_id'] for r in db.execute('SELECT * FROM typhoon_receipts')}
    identities={}
    for code,name in names.items():
        states,summary=profile(db,code)
        enqueue(store.ref('customers',code),{'code':code,'name':name,'standing':summary,'profiles':states,'rulesSignature':rule_signature(settings),'rankKey':rank_key(summary,code)})
    for purchase in rows(db,'purchases'):
        stamp=datetime.fromisoformat(purchase['created_at'].replace('Z','+00:00')).timestamp()
        doc={**purchase,'customer_name':names[purchase['code']],'historyKey':f'{10**20-int(stamp*1000000):021d}:'+purchase['id']}
        doc['activeHistoryKey']=('1' if purchase.get('voided_at') else '0')+':'+doc['historyKey']
        if purchase['id'] in refs:doc['used_ticket_id']=refs[purchase['id']]
        enqueue(store.ref('purchases',purchase['id']),doc)
        number=purchase.get('receipt_key')
        if number:
            identity=identities.setdefault(number,{'key':number,'activeId':None})
            if not purchase.get('voided_at'):identity['activeId']=purchase['id']
            if purchase['id'] in refs:identity.update(consumedId=purchase['id'],consumedTicketId=refs[purchase['id']])
    for number,identity in identities.items():enqueue(store.ref('receipt_identity',number),identity)
    tickets=[];counts={'queued':0,'playing':0,'completed':0}
    for sequence,ticket in enumerate(rows(db,'typhoon_tickets')):
        doc={**ticket,'customer_name':names[ticket['code']],'needsReview':typhoon.ticket_needs_review(db,ticket['id']),'sequence':sequence,
             'queueKey':{'playing':'0','queued':'1','completed':'2'}[ticket['status']]+':'+ticket['created_at']+f':{sequence:014d}:'+ticket['id']}
        enqueue(store.ref('typhoon_tickets',ticket['id']),doc)
        if ticket['campaign_id']==typhoon.campaign_id(db):tickets.append(doc);counts[ticket['status']]+=1
    for table in ('purchase_batches','typhoon_receipts'):
        for doc in rows(db,table):enqueue(store.ref(table,doc[TABLE_KEYS[table]]),doc)
    for table in AUDITS:
        for doc in rows(db,table):enqueue(store.ref(table,str(doc['id'])),doc)
    flush()
    ranked=[r for r in server.standings(db) if r['eligibleCount']][:15]
    store.root.set({'migrationState':'ready','migrationFingerprint':fingerprint,'settings':settings,'revision':len(tickets)+1,
       'leaders':[{k:r[k] for k in ('firstName','memberCode','points')} for r in ranked],'topSpender':[dict(r) for r in ranked],
       'memberCount':len(standings),'receiptCount':sum(r['count'] for r in standings.values()),'totalPoints':sum(r['points'] for r in standings.values()),
       'tickets':sorted(tickets,key=lambda t:t['queueKey'])[:130],'counts':counts})


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--database',required=True);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    db=prepare(args.database)
    try:
        print(json.dumps({'members':db.execute('SELECT COUNT(*) FROM customers').fetchone()[0],'transactions':db.execute('SELECT COUNT(*) FROM purchases').fetchone()[0],
              'tickets':db.execute('SELECT COUNT(*) FROM typhoon_tickets').fetchone()[0],'mode':'apply' if args.apply else 'validate only'}))
        if args.apply:migrate(db,Store());print('Migrasi selesai. Gunakan admin online sebagai sumber input acara.')
    finally:db.close()
