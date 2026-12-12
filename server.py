"""Toy Factory single-instance server. Python 3.12+; QR generation uses the pinned qrcode package."""
from datetime import datetime, timezone, timedelta, time as wall_time
import csv
import argparse
import io
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
import typhoon
import ledger
from contextvars import ContextVar

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get('DATABASE_PATH', ROOT / '.data' / 'leaderboard.sqlite3'))
DISPLAY_FILES = ('index.html', 'leaderboard.js', 'leaderboard.css', 'christmas.css', 'presentation.css', 'festival.css', 'frame.css', 'motion.js', 'scroll.js', 'assets/joy-factory-medallion.svg', 'assets/leaderboard-qr.svg', 'assets/luxury-frame-wide.png', 'assets/luxury-frame-portrait.png', 'assets/luxury-toy-cluster.png', 'assets/toy-factory-gate.svg', 'assets/toy-factory-finial.svg',
                 'assets/joy-crown.svg', 'assets/joy-sparkle.svg', 'assets/joy-clockwork.svg',
                 'assets/joy-workshop.svg', 'assets/joy-left-factory.png',
                 'assets/bears/bear-wave.png', 'assets/bears/bear-jump.png', 'assets/bears/bear-dance.png',
                 'assets/bears/bear-candy.png', 'assets/bears/bear-gift.png', 'assets/bears/bear-cozy.png',
                 'assets/joy-bauble.svg', 'assets/fonts/GreatVibes-Regular.ttf')
DISPLAY_VERSION = hashlib.sha256(b''.join((ROOT / name).read_bytes() for name in DISPLAY_FILES)).hexdigest()[:16]
CATEGORIES = {'non_jewel': ('Non-jewel · F&B/Fashion', 50_000),
              'jewel': ('Jewel · Perhiasan/Jam mewah/Elektronik', 500_000), 'fnb': ('F&B', 50_000), 'fashion': ('Fashion', 50_000),
              'electronics': ('Elektronik', 500_000), 'jewelry': ('Perhiasan', 500_000),
              'luxury': ('Luxury', 500_000)}
MIN_RECEIPT = 300_000
JEWEL_CATEGORIES = ('jewel', 'jewelry', 'electronics', 'luxury')
TEST_MODE = False
TEST_CLOCK_BASE = None
TEST_CLOCK_STARTED = 0.0
MAX_TOTAL = 999_999_999  # Whole rupiah; keeps signage totals readable.
SESSIONS = {}
ATTEMPTS = {}
LOCK = threading.Lock()
REQUEST_DB = ContextVar('request_database', default=None)
PASSWORD_HASH = b''
SALT = secrets.token_bytes(32)


def connect():
    projected = REQUEST_DB.get()
    if projected is not None:
        return projected
    if os.environ.get('VERCEL'):
        raise RuntimeError('Cloud requests require Firestore; local SQLite is disabled on Vercel.')
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute('PRAGMA journal_mode=WAL')
        initialize_connection(db)


def initialize_connection(db):
    """Create the shared domain schema, including in-memory cloud transaction projections."""
    db.executescript('''
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS customers(code TEXT PRIMARY KEY, name TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS purchases(
        id TEXT PRIMARY KEY, code TEXT NOT NULL REFERENCES customers(code),
        amount INTEGER NOT NULL CHECK(amount>0), created_at TEXT NOT NULL
        DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
    ''')
    columns = {row['name'] for row in db.execute('PRAGMA table_info(purchases)')}
    if 'category' not in columns:
        db.execute('ALTER TABLE purchases ADD COLUMN category TEXT')
    typhoon.initialize(db)
    if 'batch_id' not in {row['name'] for row in db.execute('PRAGMA table_info(purchases)')}:
        db.execute('ALTER TABLE purchases ADD COLUMN batch_id TEXT')
    db.execute('CREATE TABLE IF NOT EXISTS purchase_batches(id TEXT PRIMARY KEY, signature TEXT NOT NULL)')

def receipt_points(amount, category):
    if category not in CATEGORIES:
        return None
    if amount < MIN_RECEIPT:
        return 0
    return amount // CATEGORIES[category][1]


def standings(db):
    return db.execute("""SELECT c.name AS firstName,c.code AS memberCode,COUNT(*) AS count,
      SUM(amount) AS total,COUNT(category) AS categorizedCount,
      SUM(CASE WHEN category IN ('non_jewel','fnb','fashion') THEN amount ELSE 0 END) AS standardTotal,
      SUM(CASE WHEN category IN ('jewel','electronics','jewelry','luxury') THEN amount ELSE 0 END) AS premiumTotal,
      SUM(CASE WHEN category IN ('jewel','electronics','jewelry','luxury') THEN 1 ELSE 0 END) AS jewelCount,
      SUM(CASE WHEN category IN ('non_jewel','fnb','fashion') THEN 1 ELSE 0 END) AS nonJewelCount,
      SUM(CASE WHEN amount>=300000 AND category IN ('jewel','electronics','jewelry','luxury') THEN amount/500000 ELSE 0 END) AS jewelPoints,
      SUM(CASE WHEN amount>=300000 AND category IN ('non_jewel','fnb','fashion') THEN amount/50000 ELSE 0 END) AS nonJewelPoints,
      SUM(CASE WHEN category IS NULL THEN 1 ELSE 0 END) AS pendingCount,
      SUM(CASE WHEN amount>=300000 AND category IS NOT NULL THEN 1 ELSE 0 END) AS eligibleCount,
      SUM(CASE WHEN amount<300000 THEN 1 ELSE 0 END) AS belowMinimumCount,
      SUM(CASE WHEN amount>=300000 AND category IN ('non_jewel','fnb','fashion') THEN amount/50000
               WHEN amount>=300000 AND category IN ('jewel','electronics','jewelry','luxury') THEN amount/500000 ELSE 0 END) AS points
      FROM purchases p JOIN customers c ON p.code=c.code WHERE p.voided_at IS NULL GROUP BY c.code
      ORDER BY (SUM(CASE WHEN amount>=300000 AND category IS NOT NULL THEN 1 ELSE 0 END)>0) DESC,
               points DESC,c.code ASC""").fetchall()


def parse_purchase(data, *, auto_time=False):
    name, code, amount, key = (data.get(k) for k in ('firstName', 'memberCode', 'amount', 'id'))
    if not isinstance(name, str) or not 1 <= len(name) <= 40 or not all(c.isalpha() or c in "'-" for c in name) or not any(c.isalpha() for c in name):
        raise typhoon.RuleError('Isi nama depan saja (maksimal 40 huruf, tanpa spasi).')
    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,24}', code):
        raise typhoon.RuleError('Member code: 1–24 huruf, angka, atau tanda hubung.')
    if type(amount) is not int or not 1 <= amount <= MAX_TOTAL:
        raise typhoon.RuleError('Nominal harus rupiah bulat positif, maksimal Rp999.999.999.')
    if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9-]{16,64}', key):
        raise typhoon.RuleError('ID transaksi tidak valid. Muat ulang halaman admin.')
    category = data.get('category')
    if not isinstance(category, str) or category not in CATEGORIES:
        raise typhoon.RuleError('Pilih Jewel atau Non-jewel.')
    metadata_input = dict(data)
    if auto_time and not metadata_input.get('purchasedAt'):
        metadata_input['purchasedAt'] = typhoon.now().isoformat()
    metadata = typhoon.receipt_metadata(metadata_input, required=auto_time)
    return name, code.upper(), amount, key, category, metadata


def save_purchase(db, purchase, batch_id=None):
    name, code, amount, key, category, metadata = purchase
    previous = db.execute('SELECT * FROM purchases WHERE id=?', (key,)).fetchone()
    customer = db.execute('SELECT name FROM customers WHERE code=?', (code,)).fetchone()
    if previous:
        if previous['code'] != code or previous['amount'] != amount or previous['category'] != category or not customer or customer['name'] != name:
            raise typhoon.RuleError('ID transaksi sudah dipakai untuk data berbeda.', 409)
        columns = ('merchant','receipt_number','purchased_at','receipt_day','merchant_key','receipt_key')
        if tuple(previous[column] for column in columns) != metadata:
            raise typhoon.RuleError('ID transaksi sudah dipakai untuk identitas struk berbeda.', 409)
        return True
    if amount < MIN_RECEIPT:
        raise typhoon.RuleError('Minimum nominal satu struk adalah Rp300.000.')
    if collection_state(db)['closed']:
        raise typhoon.RuleError('Pengumpulan struk sudah ditutup. Perpanjang batas waktu sebelum menambah transaksi.', 423)
    if typhoon.rules(db) and metadata[0] is None:
        raise typhoon.RuleError('Lengkapi tenant dan nomor struk asli agar kedua program terhubung.')
    if metadata[5] is not None and ledger.duplicate(db, metadata[5]):
        raise typhoon.RuleError(f'Nomor struk {metadata[1]} sudah tercatat. Nomor yang sama tidak dapat dipakai lagi, termasuk tenant, tanggal, atau member berbeda.', 409)
    if customer and customer['name'] != name:
        raise typhoon.RuleError(f'Member code ini sudah terdaftar atas nama {customer["name"]}. Gunakan nama yang sama.', 409)
    total = db.execute('SELECT COALESCE(SUM(amount),0) FROM purchases WHERE code=? AND voided_at IS NULL', (code,)).fetchone()[0]
    if total + amount > MAX_TOTAL:
        raise typhoon.RuleError('Total member melebihi batas Rp999.999.999.')
    db.execute('INSERT OR IGNORE INTO customers(code,name) VALUES(?,?)', (code, name))
    db.execute('INSERT INTO purchases(id,code,amount,category,merchant,receipt_number,purchased_at,receipt_day,merchant_key,receipt_key,batch_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
               (key, code, amount, category, *metadata, batch_id))
    return False


def save_batch(db, data):
    key, rows = data.get('id'), data.get('receipts')
    if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9-]{16,60}', key):
        raise typhoon.RuleError('ID input tidak valid.')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 3 or any(not isinstance(row, dict) for row in rows):
        raise typhoon.RuleError('Satu input harus berisi 1–3 struk.')
    code = data.get('memberCode')
    if not isinstance(code, str):
        raise typhoon.RuleError('Member code tidak valid.')
    intent = {'firstName': data.get('firstName'), 'memberCode': code.upper(), 'receipts': rows}
    signature = hashlib.sha256(json.dumps(intent, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    previous = db.execute('SELECT signature FROM purchase_batches WHERE id=?', (key,)).fetchone()
    if previous and previous['signature'] != signature:
        raise typhoon.RuleError('ID input sudah digunakan untuk data yang berbeda.', 409)
    if not previous:
        batch_time = typhoon.now().isoformat()
        for index, row in enumerate(rows):
            try:
                if row.get('category') not in ('jewel', 'non_jewel'):
                    raise typhoon.RuleError('Pilih Jewel atau Non-jewel.')
                purchase = parse_purchase({**row, 'purchasedAt': row.get('purchasedAt') or batch_time,
                                           'firstName': intent['firstName'], 'memberCode': intent['memberCode'],
                                           'id': f'{key}-{index+1}'}, auto_time=True)
                save_purchase(db, purchase, batch_id=key)
            except typhoon.RuleError as error:
                raise typhoon.RuleError(f'Struk {index+1}: {error}', error.status) from error
        db.execute('INSERT INTO purchase_batches(id,signature) VALUES(?,?)', (key, signature))
    member = next((row for row in standings(db) if row['memberCode'] == code.upper()), None)
    purchases = db.execute('SELECT id,amount,category,voided_at FROM purchases WHERE batch_id=? ORDER BY rowid', (key,)).fetchall()
    points = member['points'] if member else 0
    return {'ok': True, 'duplicate': bool(previous), 'savedCount': len(purchases), 'memberPoints': points,
            'cancelledCount': sum(bool(row['voided_at']) for row in purchases),
            'transactionPoints': sum(receipt_points(row['amount'], row['category']) for row in purchases if not row['voided_at']),
            'typhoon': {**typhoon.member(db, code.upper()), 'memberPoints': points, 'receiptCount': member['count'] if member else 0}}


def void_purchase(db, data):
    key, reason = data.get('id'), data.get('reason')
    if not isinstance(key,str) or not 1 <= len(key) <= 64:
        raise typhoon.RuleError('ID transaksi tidak valid.')
    if not isinstance(reason,str) or not 3 <= len(reason.strip()) <= 300 or any(ord(c)<32 for c in reason):
        raise typhoon.RuleError('Isi alasan pembatalan, 3–300 karakter.')
    row = db.execute('SELECT * FROM purchases WHERE id=?',(key,)).fetchone()
    if not row:
        raise typhoon.RuleError('Transaksi tidak ditemukan.',404)
    if not row['voided_at']:
        stamp = typhoon.now().isoformat()
        db.execute('UPDATE purchases SET voided_at=?,void_reason=? WHERE id=?',(stamp,reason.strip(),key))
        db.execute("INSERT INTO transaction_audit(purchase_id,action,reason,created_at) VALUES(?,'void',?,?)",(key,reason.strip(),stamp))
        db.execute("INSERT INTO typhoon_audit(ticket_id,action,created_at) SELECT ticket_id,'receipt_voided',? FROM typhoon_receipts WHERE purchase_id=?",(stamp,key))
    member = next((item for item in standings(db) if item['memberCode']==row['code']),None)
    tickets = [item['ticket_id'] for item in db.execute('SELECT ticket_id FROM typhoon_receipts WHERE purchase_id=?',(key,))]
    return {'ok':True,'duplicate':bool(row['voided_at']),'memberCode':row['code'],
            'memberPoints':member['points'] if member else 0,'affectedTicketIds':tickets}


def collection_state(db):
    row = db.execute("SELECT value FROM settings WHERE key='collection_deadline'").fetchone()
    settings = typhoon.rules(db)
    unified = db.execute("SELECT 1 FROM settings WHERE key='unified_event_v1'").fetchone()
    deadline = typhoon.schedule(settings)[2].isoformat() if settings and (unified or not row) else row['value'] if row else None
    now = typhoon.now() if TEST_MODE else datetime.now(timezone.utc)
    return {'deadline': deadline, 'serverNow': now.isoformat(), 'unified': bool(unified),
            'closed': bool(deadline and datetime.fromisoformat(deadline) <= now)}


def unify_event(db):
    if db.execute("SELECT 1 FROM settings WHERE key='unified_event_v1'").fetchone():
        return
    settings = typhoon.rules(db) or dict(typhoon.DEFAULT_RULES)
    start,night,end = typhoon.schedule(settings)
    legacy = db.execute("SELECT value FROM settings WHERE key='collection_deadline'").fetchone()
    if legacy:
        previous_end = datetime.fromisoformat(legacy['value'])
        if previous_end > start:
            end = previous_end
    configure_event(db, {'startsAt':start.isoformat(),'endsAt':end.isoformat()})


def configure_event(db, data):
    current = typhoon.rules(db) or dict(typhoon.DEFAULT_RULES)
    try:
        start = datetime.fromisoformat(data.get('startsAt',''))
        end = datetime.fromisoformat(data.get('endsAt',''))
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError()
        day = start.astimezone(typhoon.WIB).date()
    except (ValueError,TypeError,OverflowError):
        raise typhoon.RuleError('Pilih waktu mulai dan selesai acara dengan zona waktu WIB.')
    result = typhoon.configure(db, {**current,'eventDate':day.isoformat(), 'startsAt':start.isoformat(),
      'nightStartsAt':datetime.combine(day,wall_time(22),typhoon.WIB).isoformat(),'endsAt':end.isoformat()})
    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('unified_event_v1','1')")
    db.execute("DELETE FROM settings WHERE key='collection_deadline'")
    return {'rules':result,'schedule':typhoon.schedule_data(result),'collection':collection_state(db)}


def seed_demo(db):
    if not TEST_MODE:
        raise typhoon.RuleError('Data dummy hanya tersedia dalam mode uji coba.',404)
    names = ['Nadia','Bima','Clara','Dewi','Eka','Fajar','Gita','Hana','Intan','Joko',
      'Kirana','Laras','Maya','Nanda','Oscar','Putri','Raka','Salsa','Tania','Umar',
      'Vina','Wulan','Yudha','Zara','Alya','Bagas','Citra','Damar','Elsa','Farhan']
    created = 0
    for i,name in enumerate(names):
        category = 'jewel' if i%3==1 else 'non_jewel'
        result = save_batch(db,{'id':f'demo-top-spender-{i+1:03d}-v1','firstName':name,'memberCode':f'DEMO-{i+1:03d}',
          'receipts':[{'category':category,'amount':(650-i*17)*CATEGORIES[category][1],
            'merchant':'Demo Toy Factory','receiptNumber':f'DEMO-RECEIPT-{i+1:03d}'}]})
        created += not result['duplicate']
    return {'ok':True,'createdCount':created,'demoCount':30}


def public_url():
    raw = os.environ.get('PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL', '')
    try:
        if len(raw) > 512:
            return None
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        parsed.port  # Validate a configured port, if any.
    except ValueError:
        return None
    if (parsed.scheme != 'https' or not hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in ('', '/')
            or parsed.hostname in ('localhost', '127.0.0.1')):
        return None
    return raw.rstrip('/') + '/'


def csv_cell(value):
    # Spreadsheet programs must not execute customer identifiers as formulas.
    if isinstance(value, str) and (value.lstrip().startswith(('=', '+', '-', '@'))
                                 or value.startswith(('\t', '\r', '\n'))
                                 or (value.isdigit() and value.startswith('0'))):
        return "'" + value
    return value


def set_test_session(phase=None, server_now=None):
    global TEST_CLOCK_BASE, TEST_CLOCK_STARTED
    if not TEST_MODE:
        raise typhoon.RuleError('Pengaturan jam simulasi hanya tersedia dalam mode uji coba.', 404)
    if server_now is not None:
        try:
            if phase is not None or not isinstance(server_now,str) or len(server_now)>40:
                raise ValueError()
            stamp = datetime.fromisoformat(server_now)
            if stamp.tzinfo is None or not 2000 <= stamp.year <= 2100:
                raise ValueError()
            stamp = stamp.astimezone(typhoon.WIB)
        except (ValueError,OverflowError):
            raise typhoon.RuleError('Tanggal dan jam simulasi harus valid dan menyertakan zona waktu.')
    else:
        if phase not in ('day','night'):
            raise typhoon.RuleError('Pilih sesi pertama, sesi malam, atau atur jam simulasi.')
        with connect() as db:
            settings = typhoon.rules(db) or typhoon.DEFAULT_RULES
        start,night,end = typhoon.schedule(settings)
        stamp = max(start,night-timedelta(hours=2)) if phase=='day' else night+min(timedelta(hours=1),(end-night)/2)
    with LOCK:
        TEST_CLOCK_BASE = stamp
        TEST_CLOCK_STARTED = time.monotonic()


def test_clock_now():
    with LOCK:
        return TEST_CLOCK_BASE + timedelta(seconds=min(max(0,time.monotonic()-TEST_CLOCK_STARTED),3599))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Never log passwords, bodies or cookies.

    def reply(self, status, value, cookie=None):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def download_csv(self, kind):
        if not self.authorized():
            return self.reply(401, {'error': 'Silakan masuk kembali.'})
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        with connect() as db:
            if kind == 'typhoon':
                writer.writerow(['ID Tiket', 'Tanggal Acara', 'Sesi', 'Status', 'Nama Depan', 'Member Code',
                                 'Total IDR', 'Dibuat UTC', 'Diperbarui UTC', 'ID Struk', 'Tenant', 'Nomor Struk', 'Waktu Belanja UTC', 'Nominal Struk IDR', 'Status Transaksi', 'Tiket Perlu Pemeriksaan'])
                rows = db.execute('''SELECT t.*,c.name,p.id AS purchase_id,p.merchant,p.receipt_number,p.purchased_at,p.amount,p.voided_at
                  FROM typhoon_tickets t JOIN customers c ON c.code=t.code
                  JOIN typhoon_receipts tr ON tr.ticket_id=t.id JOIN purchases p ON p.id=tr.purchase_id
                  ORDER BY t.created_at,t.id,p.id''')
                for row in rows:
                    writer.writerow([csv_cell(row[key]) for key in ('id','event_date','slot','status','name','code','total',
                      'created_at','updated_at','purchase_id','merchant','receipt_number','purchased_at','amount')]
                      + ['Dibatalkan' if row['voided_at'] else 'Aktif', 'Ya' if typhoon.ticket_needs_review(db,row['id']) else 'Tidak'])
            elif kind == 'transactions':
                writer.writerow(['ID Transaksi', 'Waktu UTC', 'Waktu WIB', 'Nama Depan', 'Member Code', 'Nominal IDR', 'Jenis Belanja', 'Kategori', 'Tarif IDR per Poin', 'Poin Struk', 'Status Poin', 'Tenant', 'Nomor Struk', 'Waktu Belanja UTC', 'ID Tiket Typhoon', 'ID Input', 'Status Transaksi', 'Dibatalkan UTC', 'Alasan Pembatalan', 'Poin Sebelum Pembatalan'])
                rows = db.execute("SELECT p.*,c.name,c.code,tr.ticket_id FROM purchases p "
                                  "LEFT JOIN typhoon_receipts tr ON tr.purchase_id=p.id "
                                  "JOIN customers c ON p.code=c.code ORDER BY p.rowid ASC")
                for row in rows:
                    wib = datetime.fromisoformat(row['created_at'].replace('Z', '+00:00')).astimezone(
                        timezone(timedelta(hours=7))).isoformat()
                    writer.writerow([csv_cell(v) for v in (row['id'], row['created_at'], wib, row['name'], row['code'], row['amount'],
                        'Jewel' if row['category'] in JEWEL_CATEGORIES else 'Non-jewel' if row['category'] in CATEGORIES else 'Belum dikategorikan',
                        CATEGORIES[row['category']][0] if row['category'] in CATEGORIES else 'Belum dikategorikan',
                        CATEGORIES[row['category']][1] if row['category'] in CATEGORIES else '',
                        0 if row['voided_at'] else receipt_points(row['amount'], row['category']) if row['category'] in CATEGORIES else '',
                        'Dibatalkan' if row['voided_at'] else 'Belum dikategorikan' if row['category'] not in CATEGORIES else
                        'Di bawah minimum Rp300000' if row['amount'] < MIN_RECEIPT else 'Memenuhi minimum',
                        row['merchant'] or '', row['receipt_number'] or '', row['purchased_at'] or '', row['ticket_id'] or '', row['batch_id'] or '',
                        'Dibatalkan' if row['voided_at'] else 'Aktif', row['voided_at'] or '', row['void_reason'] or '',
                        receipt_points(row['amount'],row['category']) if row['voided_at'] and row['category'] in CATEGORIES else '')])
            else:
                writer.writerow(['Peringkat', 'Nama Depan', 'Member Code', 'Jumlah Transaksi', 'Total IDR',
                                 'Total Poin', 'Belanja Kelompok 50000', 'Belanja Kelompok 500000',
                                 'Struk Memenuhi Minimum', 'Struk di Bawah Minimum', 'Transaksi Belum Dikategorikan', 'Jumlah Struk Jewel', 'Jumlah Struk Non-jewel', 'Poin Jewel', 'Poin Non-jewel'])
                rank = 0
                for row in standings(db):
                    if row['eligibleCount']:
                        rank += 1
                    writer.writerow([csv_cell(v) for v in (rank if row['eligibleCount'] else '', row['firstName'],
                        row['memberCode'], row['count'], row['total'], row['points'], row['standardTotal'],
                        row['premiumTotal'], row['eligibleCount'], row['belowMinimumCount'],
                        row['pendingCount'], row['jewelCount'], row['nonJewelCount'], row['jewelPoints'], row['nonJewelPoints'])])
        body = output.getvalue().encode('utf-8-sig')
        self.send_response(200)
        self.send_header('Content-Type', 'text/csv; charset=utf-8')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
        self.send_header('Content-Disposition', f'attachment; filename="toy-factory-{kind}-{stamp}.csv"')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def token(self):
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get('Cookie', ''))
            return jar['toy_admin'].value if 'toy_admin' in jar else ''
        except cookies.CookieError:
            return ''

    def authorized(self):
        with LOCK:
            now = time.time()
            for token in list(SESSIONS):
                if SESSIONS[token] <= now:
                    del SESSIONS[token]
            return SESSIONS.get(self.token(), 0) > now

    def session_cookie(self, token, age):
        secure = '; Secure' if os.environ.get('COOKIE_SECURE') == '1' else ''
        return f'toy_admin={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}'

    def do_GET(self):
        route = urlsplit(self.path).path
        if route in ('/typhoon','/typhoon.html'):
            self.send_response(302);self.send_header('Location','/');self.send_header('Content-Length','0');self.end_headers();return
        if route == '/healthz':
            with connect() as db:
                db.execute('SELECT 1 FROM settings LIMIT 1').fetchall()
            return self.reply(200, {'ok': True})
        if route in ('/api/export/transactions.csv', '/api/export/members.csv', '/api/export/typhoon.csv'):
            return self.download_csv(route.rsplit('/', 1)[1].removesuffix('.csv'))
        if route in ('/api/typhoon', '/api/typhoon/rules', '/api/typhoon/member', '/api/overview', '/api/event'):
            if route != '/api/typhoon' and not self.authorized():
                return self.reply(401, {'error': 'Silakan masuk kembali.'})
            with connect() as db:
                if route == '/api/typhoon':
                    result = typhoon.dashboard(db)
                elif route == '/api/event':
                    settings=typhoon.rules(db)
                    result={'rules':settings,'schedule':typhoon.schedule_data(settings),'collection':collection_state(db)}
                elif route == '/api/typhoon/rules':
                    result = {'rules': typhoon.rules(db), 'schedule': typhoon.schedule_data(typhoon.rules(db)), 'locked': typhoon.rules_locked(db)}
                elif route == '/api/typhoon/member':
                    code = parse_qs(urlsplit(self.path).query).get('code', [''])[0]
                    if not re.fullmatch(r'[A-Za-z0-9-]{1,24}', code):
                        return self.reply(400, {'error': 'Member code tidak valid.'})
                    db.execute('BEGIN')
                    result = typhoon.member(db, code.upper())
                    standing = next((row for row in standings(db) if row['memberCode'] == code.upper()), None)
                    result.update(memberPoints=standing['points'] if standing else 0,
                                  receiptCount=standing['count'] if standing else 0)
                else:
                    rows = standings(db)
                    result = {'typhoon': typhoon.dashboard(db, private=True),
                              'typhoonRules': typhoon.rules(db), 'typhoonRulesLocked': typhoon.rules_locked(db),
                              'topSpender': [dict(row) for row in rows[:15] if row['eligibleCount']],
                              'memberCount': len(rows),
                              'receiptCount': db.execute('SELECT COUNT(*) FROM purchases WHERE voided_at IS NULL').fetchone()[0],
                              'totalPoints': sum(row['points'] for row in rows), 'collection': collection_state(db)}
            return self.reply(200, result)
        if route in ('/api/share', '/api/share/qr.svg'):
            if not self.authorized():
                return self.reply(401, {'error': 'Silakan masuk kembali.'})
            url = public_url()
            if route == '/api/share':
                return self.reply(200, {'publicUrl': url, 'screenUrl': url + '?display=screen' if url else None})
            if not url:
                return self.reply(409, {'error': 'Alamat HTTPS publik belum dikonfigurasi di hosting.'})
            import qrcode
            import qrcode.image.svg
            qr = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=4)
            body = qr.to_string()
            self.send_response(200)
            self.send_header('Content-Type', 'image/svg+xml')
            self.send_header('Content-Disposition', 'inline; filename="toy-factory-qr.svg"')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if route == '/api/leaderboard':
            with connect() as db:
                rows = [row for row in standings(db) if row['eligibleCount'] > 0][:15]
                collection = collection_state(db)
            customers = [{'firstName': row['firstName'], 'memberCode': row['memberCode'],
                          'points': row['points']} for row in rows]
            return self.reply(200, {'customers': customers, 'collection': collection, 'displayVersion': DISPLAY_VERSION})
        if route == '/api/collection':
            with connect() as db:
                state = collection_state(db)
            return self.reply(200, state)
        if route == '/api/session':
            return self.reply(200, {'authenticated': self.authorized()})
        if route == '/api/uncategorized':
            if not self.authorized():
                return self.reply(401, {'error': 'Silakan masuk kembali.'})
            with connect() as db:
                count = db.execute('SELECT COUNT(*) FROM purchases WHERE category IS NULL AND voided_at IS NULL').fetchone()[0]
                rows = db.execute('''SELECT p.id,c.name AS firstName,c.code AS memberCode,p.amount,
                  p.created_at AS createdAt FROM purchases p JOIN customers c ON c.code=p.code
                  WHERE p.category IS NULL AND p.voided_at IS NULL ORDER BY p.rowid ASC LIMIT 100''').fetchall()
            return self.reply(200, {'count': count, 'transactions': [dict(row) for row in rows]})
        if route == '/api/receipts/check':
            if not self.authorized():
                return self.reply(401, {'error':'Silakan masuk kembali.'})
            number = parse_qs(urlsplit(self.path).query).get('number',[''])[0]
            if not 1 <= len(number.strip()) <= 80:
                return self.reply(400, {'error':'Nomor struk tidak valid.'})
            with connect() as db:
                row = ledger.duplicate(db,ledger.receipt_key(number))
            return self.reply(200,{'exists':bool(row),'memberCode':row['code'] if row else None})
        if route == '/api/transactions':
            if not self.authorized():
                return self.reply(401, {'error': 'Silakan masuk kembali.'})
            with connect() as db:
                query = parse_qs(urlsplit(self.path).query)
                search = query.get('q',[''])[0][:80]
                where = '1=1' if query.get('includeVoided')==['1'] else 'p.voided_at IS NULL'
                params = []
                if search:
                    where += " AND (instr(lower(COALESCE(p.receipt_number,'')),lower(?))>0 OR instr(lower(c.code),lower(?))>0 OR instr(lower(c.name),lower(?))>0)"
                    params = [search]*3
                rows = db.execute('''SELECT p.id, c.name AS firstName, c.code AS memberCode,
                  amount, category, merchant, receipt_number AS receiptNumber, purchased_at AS purchasedAt,
                  created_at AS createdAt,voided_at AS voidedAt,void_reason AS voidReason,
                  EXISTS(SELECT 1 FROM typhoon_receipts tr WHERE tr.purchase_id=p.id) AS usedTyphoon,
                  (SELECT COUNT(*) FROM purchases other WHERE other.receipt_key=p.receipt_key AND other.voided_at IS NULL)>1 AS duplicateNumber
                  FROM purchases p JOIN customers c ON c.code=p.code WHERE '''+where+'''
                  ORDER BY p.rowid DESC LIMIT 100''',params).fetchall()
                conflicts = ledger.conflict_count(db)
            return self.reply(200, {'duplicateReceiptCount':conflicts,'transactions': [{**dict(row), 'points': 0 if row['voidedAt'] else receipt_points(row['amount'], row['category'])} for row in rows]})
        # Explicit allowlist prevents exposing SQLite, source, or credentials.
        files = {'/': 'index.html', '/index.html': 'index.html', '/admin': 'admin.html',
                 '/admin.html': 'admin.html', '/admin.js': 'admin.js', '/leaderboard.js': 'leaderboard.js',
                 '/leaderboard.css': 'leaderboard.css', '/admin.css': 'admin.css', '/motion.js': 'motion.js',
                 '/christmas.css': 'christmas.css', '/presentation.css': 'presentation.css'}
        files.update({'/festival.css':'festival.css','/frame.css':'frame.css','/scroll.js':'scroll.js','/programs.js':'programs.js'})
        if route.startswith('/assets/') and route.removeprefix('/assets/') in {
            'teddy-bear.svg', 'rocking-horse.svg', 'toy-blocks.svg',
            'joy-robot.svg', 'joy-train.svg', 'joy-gift.svg', 'joy-moon.svg',
            'joy-crown.svg', 'joy-sparkle.svg', 'joy-factory-parade.png', 'toy-factory-gate.svg', 'toy-factory-finial.svg',
            'luxury-frame-wide.png','luxury-frame-portrait.png','luxury-toy-cluster.png','joy-factory-medallion.svg','leaderboard-qr.svg',
            'joy-bear.svg', 'joy-tree.svg', 'joy-bauble.svg', 'joy-snowglobe.svg',
            'joy-clockwork.svg', 'joy-workshop.svg', 'joy-bear-factory.png', 'joy-left-factory.png',
            'joy-plush-bear.png', 'joy-crystal-globe.png', 'joy-couture-gifts.png',
            'fonts/BerkshireSwash-Regular.ttf', 'fonts/GreatVibes-Regular.ttf', 'bears/bear-wave.png', 'bears/bear-jump.png',
            'bears/bear-dance.png', 'bears/bear-candy.png', 'bears/bear-gift.png',
            'bears/bear-cozy.png', 'bears/festive-ornaments.png'}:
            files[route] = route.lstrip('/')
        if route not in files:
            return self.reply(404, {'error': 'Halaman tidak ditemukan.'})
        file = ROOT / files[route]
        body = file.read_bytes()
        if file.suffix == '.html':
            body = body.replace(b'__DISPLAY_VERSION__', DISPLAY_VERSION.encode())
            if TEST_MODE:
                controls = ('<button type="button" id="test-session-day">Uji sesi pertama</button> '
                            '<button type="button" id="test-session-night">Uji sesi malam</button> '
                            '<label for="test-clock-input">Jam simulasi WIB</label><input id="test-clock-input" type="datetime-local"> '
                            '<button type="button" id="set-test-clock">Atur jam</button> '
                            '<output id="test-clock-now"></output> <button type="button" id="seed-demo">Isi 30 peserta dummy</button>') if files[route] == 'admin.html' else ''
                position = 'relative' if files[route] == 'admin.html' else 'fixed;bottom:0;left:0;right:0'
                banner = (f'<div id="test-mode-banner" role="status" style="padding:12px 18px;background:#fff0bd;color:#5c4100;font:12px Arial;position:{position};z-index:99">'
                          '<b>MODE UJI COBA</b> · Data terpisah dari acara asli · Simulasi waktu acara '
                          + controls + '</div>')
                body = re.sub(rb'<body([^>]*)>',lambda match: b'<body data-test-mode="true"'+match.group(1)+b'>'+banner.encode(),body,count=1)
        mime = {'html': 'text/html', 'js': 'text/javascript', 'svg': 'image/svg+xml', 'css': 'text/css', 'png': 'image/png', 'ttf': 'font/ttf'}[file.suffix[1:]]
        self.send_response(200)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store, max-age=0')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        # JSON + custom header prevents cross-site form submissions; no CORS enabled.
        origin = self.headers.get('Origin')
        if (self.headers.get('X-Toy-Admin') != '1' or
            self.headers.get('Content-Type', '').split(';')[0] != 'application/json' or
            (origin and urlsplit(origin).netloc != self.headers.get('Host'))):
            return self.reply(403, {'error': 'Permintaan tidak diizinkan.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 4096:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, json.JSONDecodeError):
            return self.reply(400, {'error': 'Format permintaan tidak valid.'})
        route = urlsplit(self.path).path
        if route == '/api/login':
            address = self.client_address[0]
            with LOCK:
                now = time.time()
                for key in list(ATTEMPTS):
                    ATTEMPTS[key] = [t for t in ATTEMPTS[key] if now-t < 300]
                    if not ATTEMPTS[key]:
                        del ATTEMPTS[key]
                attempts = ATTEMPTS.setdefault(address, [])
                if len(attempts) >= 10:
                    return self.reply(429, {'error': 'Terlalu banyak percobaan. Coba lagi dalam 5 menit.'})
                attempts.append(now)
            password = data.get('password', '')
            valid = isinstance(password, str) and len(password) <= 1024
            digest = hashlib.scrypt(password.encode() if valid else b'', salt=SALT, n=16384, r=8, p=1)
            if not valid or not hmac.compare_digest(digest, PASSWORD_HASH):
                return self.reply(401, {'error': 'Kata sandi salah.'})
            token = secrets.token_urlsafe(32)
            with LOCK:
                ATTEMPTS.pop(address, None)
                SESSIONS[token] = time.time() + 43200
            return self.reply(200, {'ok': True}, self.session_cookie(token, 43200))
        if not self.authorized():
            return self.reply(401, {'error': 'Silakan masuk kembali.'})
        if route == '/api/logout':
            with LOCK:
                SESSIONS.pop(self.token(), None)
            return self.reply(200, {'ok': True}, self.session_cookie('', 0))
        if route in ('/api/event','/api/testing/seed'):
            try:
                with connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    result = configure_event(db,data) if route=='/api/event' else seed_demo(db)
            except typhoon.RuleError as error:
                return self.reply(error.status,{'error':str(error)})
            except sqlite3.IntegrityError:
                return self.reply(409,{'error':'Kode atau struk dummy berbenturan dengan data uji yang sudah ada.'})
            return self.reply(200,result)
        if route == '/api/testing/session':
            try:
                set_test_session(data.get('phase'), data.get('serverNow'))
            except typhoon.RuleError as error:
                return self.reply(error.status, {'error': str(error)})
            return self.reply(200, {'serverNow': typhoon.now().isoformat()})
        if route in ('/api/typhoon/rules', '/api/typhoon/claim', '/api/typhoon/status', '/api/transactions/receipt', '/api/transactions/void'):
            try:
                with connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    if route == '/api/typhoon/rules':
                        result = {'rules': typhoon.configure(db, data)}
                    elif route == '/api/typhoon/claim':
                        result = typhoon.claim(db, data)
                    elif route == '/api/typhoon/status':
                        result = typhoon.change_status(db, data)
                    elif route == '/api/transactions/void':
                        result = void_purchase(db,data)
                    else:
                        if not isinstance(data.get('id'), str):
                            raise typhoon.RuleError('ID struk tidak valid.')
                        typhoon.attach_receipt(db, data)
                        result = {'ok': True}
            except typhoon.RuleError as error:
                return self.reply(error.status, {'error': str(error)})
            except sqlite3.IntegrityError:
                return self.reply(409, {'error': 'Struk atau kuota member sudah digunakan. Muat ulang data.'})
            return self.reply(200, result)
        if route == '/api/collection':
            deadline = data.get('deadline')
            if 'deadline' not in data:
                return self.reply(400, {'error': 'Batas waktu wajib dikirim; null untuk menonaktifkan timer.'})
            if deadline is not None:
                try:
                    if not isinstance(deadline, str) or len(deadline) > 40:
                        raise ValueError()
                    parsed = datetime.fromisoformat(deadline)
                    if parsed.tzinfo is None or not 2000 <= parsed.year <= 2100:
                        raise ValueError()
                    deadline = parsed.astimezone(timezone.utc).isoformat()
                except (ValueError, OverflowError):
                    return self.reply(400, {'error': 'Tanggal batas waktu tidak valid atau zona waktu belum ditentukan.'})
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute("SELECT 1 FROM settings WHERE key='unified_event_v1'").fetchone():
                    if deadline is None:
                        return self.reply(400,{'error':'Jadwal utama memerlukan waktu selesai. Atur satu jadwal pada Pengaturan acara.'})
                    start=typhoon.schedule(typhoon.rules(db))[0]
                    try:
                        configure_event(db,{'startsAt':start.isoformat(),'endsAt':deadline})
                    except typhoon.RuleError as error:
                        return self.reply(error.status,{'error':str(error)})
                    state=collection_state(db)
                elif deadline is None:
                    db.execute("DELETE FROM settings WHERE key='collection_deadline'")
                else:
                    db.execute("INSERT INTO settings(key,value) VALUES('collection_deadline',?) "
                               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (deadline,))
                state = collection_state(db)
            return self.reply(200, state)
        if route == '/api/transactions/classify':
            key, category = data.get('id'), data.get('category')
            if not isinstance(key, str) or not isinstance(category, str) or category not in CATEGORIES:
                return self.reply(400, {'error': 'ID transaksi atau kategori tidak valid.'})
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                existing = db.execute('SELECT category,voided_at FROM purchases WHERE id=?', (key,)).fetchone()
                if not existing:
                    return self.reply(404, {'error': 'Transaksi tidak ditemukan.'})
                if existing['voided_at']:
                    return self.reply(409, {'error':'Transaksi sudah dibatalkan.'})
                if existing['category'] is not None and existing['category'] != category:
                    return self.reply(409, {'error': 'Kategori transaksi ini sudah ditetapkan.'})
                db.execute('UPDATE purchases SET category=? WHERE id=? AND category IS NULL', (category, key))
            return self.reply(200, {'ok': True})
        if route not in ('/api/transactions', '/api/transactions/batch'):
            return self.reply(404, {'error': 'Endpoint tidak ditemukan.'})
        try:
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                if route == '/api/transactions/batch':
                    result = save_batch(db, data)
                else:
                    purchase = parse_purchase(data)
                    duplicate = save_purchase(db, purchase)
                    member = next((row for row in standings(db) if row['memberCode'] == purchase[1]),None)
                    cancelled = db.execute('SELECT voided_at FROM purchases WHERE id=?',(purchase[3],)).fetchone()[0] is not None
                    result = {'ok': True, 'duplicate': duplicate, 'cancelledCount':int(cancelled), 'memberPoints': member['points'] if member else 0,
                              'transactionPoints': 0 if cancelled else receipt_points(purchase[2], purchase[4]), 'eligible': not cancelled and purchase[2] >= MIN_RECEIPT}
        except typhoon.RuleError as error:
            return self.reply(error.status, {'error': str(error)})
        except sqlite3.IntegrityError:
            return self.reply(409, {'error': 'Identitas struk sudah digunakan. Tidak ada struk dari input ini yang ditambahkan.'})
        return self.reply(200 if result['duplicate'] or route.endswith('/batch') else 201, result)



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Top Spender dan Typhoon')
    parser.add_argument('--uji-coba', action='store_true', help='Database uji terpisah dan simulasi tanggal 12 Desember')
    parser.add_argument('--test-database', help='Lokasi database uji khusus; hanya untuk --uji-coba')
    parser.add_argument('--port', type=int)
    args = parser.parse_args()
    if args.test_database and not args.uji_coba:
        raise SystemExit('--test-database hanya tersedia bersama --uji-coba.')
    if args.uji_coba:
        test_db = Path(args.test_database) if args.test_database else ROOT / '.data' / 'uji-coba.sqlite3'
        if test_db.resolve() in (DB.resolve(), (ROOT / '.data' / 'leaderboard.sqlite3').resolve()):
            raise SystemExit('Database uji harus berbeda dari database acara asli.')
        DB = test_db
        TEST_MODE = True
    password = os.environ.get('ADMIN_PASSWORD')
    if not password and not __import__('sys').stdin.isatty():
        raise SystemExit('Tetapkan ADMIN_PASSWORD di environment hosting (minimal 12 karakter).')
    if not password:
        password = getpass.getpass('Buat kata sandi admin (minimal 12 karakter): ')
    if len(password) < 12 or len(password) > 1024:
        raise SystemExit('ADMIN_PASSWORD harus berisi 12–1024 karakter.')
    PASSWORD_HASH = hashlib.scrypt(password.encode(), salt=SALT, n=16384, r=8, p=1)
    del password
    initialize()
    with connect() as db:
        typhoon.ensure_default_rules(db)
        unify_event(db)
    if TEST_MODE:
        set_test_session('day')
        typhoon.now = test_clock_now
    port = args.port if args.port is not None else 18581 if TEST_MODE else int(os.environ.get('PORT', '8000'))
    server = ThreadingHTTPServer((os.environ.get('HOST', '0.0.0.0'), port), Handler)
    print(f'Toy Factory server started on port {port}. Admin route: /admin', flush=True)
    server.serve_forever()
