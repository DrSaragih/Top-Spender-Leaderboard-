"""Typhoon eligibility and ticket ledger; all mutations share the receipt database."""
from datetime import date, datetime, time, timedelta, timezone
import json
import re
import unicodedata

WIB = timezone(timedelta(hours=7))
THRESHOLD = 1_500_000
DEFAULT_RULES = {'eventDate': '2026-12-12', 'nightReceiptAfter22': True,
                 'allowSmallReceipts': True, 'lateFirstGetsTwo': False}


class RuleError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


def initialize(db):
    columns = {row['name'] for row in db.execute('PRAGMA table_info(purchases)')}
    for column in ('merchant', 'receipt_number', 'purchased_at', 'receipt_day', 'merchant_key', 'receipt_key'):
        if column not in columns:
            db.execute(f'ALTER TABLE purchases ADD COLUMN {column} TEXT')
    db.executescript('''
      CREATE UNIQUE INDEX IF NOT EXISTS unique_physical_receipt
        ON purchases(merchant_key,receipt_key,receipt_day) WHERE merchant_key IS NOT NULL;
      CREATE TABLE IF NOT EXISTS typhoon_tickets(
        id TEXT PRIMARY KEY, code TEXT NOT NULL REFERENCES customers(code),
        event_date TEXT NOT NULL, slot TEXT NOT NULL CHECK(slot IN ('day','night')),
        status TEXT NOT NULL CHECK(status IN ('queued','playing','completed')),
        total INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        UNIQUE(code,event_date,slot));
      CREATE TABLE IF NOT EXISTS typhoon_receipts(
        purchase_id TEXT PRIMARY KEY REFERENCES purchases(id),
        ticket_id TEXT NOT NULL REFERENCES typhoon_tickets(id));
      CREATE TABLE IF NOT EXISTS typhoon_audit(
        id INTEGER PRIMARY KEY, ticket_id TEXT NOT NULL REFERENCES typhoon_tickets(id),
        action TEXT NOT NULL, created_at TEXT NOT NULL);
    ''')


def rules(db):
    row = db.execute("SELECT value FROM settings WHERE key='typhoon_rules'").fetchone()
    return json.loads(row['value']) if row else None


def ensure_default_rules(db):
    # Confirmed by the organizer; preserve any rules already saved in this database.
    db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('typhoon_rules',?)", (json.dumps(DEFAULT_RULES),))


def configure(db, data):
    try:
        event_date = date.fromisoformat(data.get('eventDate', ''))
        if not 2000 <= event_date.year <= 2100:
            raise ValueError()
    except (ValueError, TypeError):
        raise RuleError('Tanggal acara Typhoon tidak valid.')
    keys = ('nightReceiptAfter22', 'allowSmallReceipts', 'lateFirstGetsTwo')
    if any(type(data.get(key)) is not bool for key in keys):
        raise RuleError('Pilih ketiga ketentuan Typhoon sebelum mengaktifkan acara.')
    settings = {'eventDate': event_date.isoformat(), **{key: data[key] for key in keys}}
    if db.execute('SELECT 1 FROM typhoon_tickets LIMIT 1').fetchone() and settings != rules(db):
        raise RuleError('Aturan dikunci karena tiket sudah diterbitkan. Riwayat dan kuota harus tetap konsisten.', 409)
    db.execute("INSERT INTO settings(key,value) VALUES('typhoon_rules',?) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(settings),))
    return settings


def phase(settings, at=None):
    if not settings:
        return 'unconfigured'
    local = (at or now()).astimezone(WIB)
    day = local.date().isoformat()
    if day < settings['eventDate']:
        return 'before'
    if day > settings['eventDate']:
        return 'closed'
    return 'night' if local.hour >= 22 else 'day'


def receipt_metadata(data, required=False):
    keys = ('merchant', 'receiptNumber', 'purchasedAt')
    if not any(key in data for key in keys):
        if required:
            raise RuleError('Lengkapi tenant, nomor struk asli, dan waktu belanja WIB.')
        return (None,) * 6
    merchant, number, stamp = (data.get(key) for key in keys)
    if (not isinstance(merchant, str) or not 1 <= len(merchant.strip()) <= 80
            or not isinstance(number, str) or not 1 <= len(number.strip()) <= 80
            or any(unicodedata.category(c).startswith('C') for c in merchant + number)):
        raise RuleError('Tenant dan nomor struk asli wajib diisi, maksimal 80 karakter.')
    try:
        if not isinstance(stamp, str) or len(stamp) > 40:
            raise ValueError()
        purchased = datetime.fromisoformat(stamp)
        if purchased.tzinfo is None or purchased > now() or purchased.year < 2000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise RuleError('Waktu belanja wajib memiliki zona waktu dan tidak boleh di masa depan.')
    def canonical(value):
        return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value)).casefold()
    return (merchant.strip(), number.strip(), purchased.astimezone(timezone.utc).isoformat(),
            purchased.astimezone(WIB).date().isoformat(), canonical(merchant), canonical(number))


def attach_receipt(db, data):
    metadata = receipt_metadata(data, required=True)
    row = db.execute('SELECT * FROM purchases WHERE id=?', (data.get('id'),)).fetchone()
    if not row:
        raise RuleError('Struk tidak ditemukan.', 404)
    if row['merchant_key'] is not None:
        if tuple(row[key] for key in ('merchant_key', 'receipt_key', 'receipt_day', 'purchased_at')) != (metadata[4], metadata[5], metadata[3], metadata[2]):
            raise RuleError('Identitas struk yang sudah diverifikasi tidak dapat diganti.', 409)
        return
    db.execute('UPDATE purchases SET merchant=?,receipt_number=?,purchased_at=?,receipt_day=?,merchant_key=?,receipt_key=? WHERE id=?',
               (*metadata, row['id']))


def eligible_receipts(db, code, settings, at=None):
    if not settings:
        return []
    at = at or now()
    rows = db.execute('''SELECT p.* FROM purchases p LEFT JOIN typhoon_receipts tr ON tr.purchase_id=p.id
      WHERE p.code=? AND tr.purchase_id IS NULL AND p.receipt_day=? AND p.category IS NOT NULL
      AND p.merchant_key IS NOT NULL ORDER BY p.purchased_at,p.id''', (code, settings['eventDate'])).fetchall()
    cutoff = datetime.combine(date.fromisoformat(settings['eventDate']), time(22), WIB)
    return [row for row in rows if (settings['allowSmallReceipts'] or row['amount'] >= 500_000)
            and datetime.fromisoformat(row['purchased_at']) <= at
            and not (phase(settings, at) == 'night' and settings['nightReceiptAfter22']
                     and datetime.fromisoformat(row['purchased_at']) < cutoff)]


def available_slot(db, code, settings, at=None):
    current = phase(settings, at)
    used = {row['slot'] for row in db.execute('SELECT slot FROM typhoon_tickets WHERE code=? AND event_date=?',
                                            (code, settings['eventDate']))} if settings else set()
    slots = ['day'] if current == 'day' else (['day', 'night'] if settings['lateFirstGetsTwo'] else ['night']) if current == 'night' else []
    return next((slot for slot in slots if slot not in used), None)


def member(db, code):
    at = now()
    customer = db.execute('SELECT name FROM customers WHERE code=?', (code,)).fetchone()
    settings = rules(db)
    receipts = eligible_receipts(db, code, settings, at)
    # Largest three give an exact eligibility answer without merging more than three receipts.
    best = sorted(receipts, key=lambda row: (-row['amount'], row['purchased_at'], row['id']))[:3]
    total = sum(row['amount'] for row in best)
    suggested, subtotal = [], 0
    for row in best:
        suggested.append(row['id'])
        subtotal += row['amount']
        if subtotal >= THRESHOLD:
            break
    slot = available_slot(db, code, settings, at)
    tickets = db.execute('SELECT id,slot,status,total,created_at AS createdAt FROM typhoon_tickets WHERE code=? AND event_date=? ORDER BY created_at,rowid',
                         (code, settings['eventDate'] if settings else '')).fetchall()
    return {'memberCode': code, 'firstName': customer['name'] if customer else None,
            'configured': settings is not None, 'phase': phase(settings, at), 'availableSlot': slot,
            'eligible': bool(slot and total >= THRESHOLD), 'bestTotal': total,
            'suggestedReceiptIds': suggested, 'tickets': [dict(row) for row in tickets],
            'receipts': [{'id': row['id'], 'amount': row['amount'], 'merchant': row['merchant'],
                          'receiptNumber': row['receipt_number'], 'purchasedAt': row['purchased_at']} for row in receipts],
            'unverifiedReceipts': [dict(row) for row in db.execute('SELECT id,amount,created_at AS createdAt FROM purchases WHERE code=? AND merchant_key IS NULL', (code,))]}


def claim(db, data):
    at = now()
    key, code, selected = data.get('id'), data.get('memberCode'), data.get('receiptIds')
    if (not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9-]{16,64}', key)
            or not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,24}', code)
            or not isinstance(selected, list) or not 1 <= len(selected) <= 3
            or any(not isinstance(value, str) or len(value) > 64 for value in selected)
            or len(set(selected)) != len(selected)):
        raise RuleError('Pilih member dan 1–3 struk berbeda yang telah diverifikasi.')
    code = code.upper()
    previous = db.execute('SELECT * FROM typhoon_tickets WHERE id=?', (key,)).fetchone()
    if previous:
        previous_receipts = {row[0] for row in db.execute('SELECT purchase_id FROM typhoon_receipts WHERE ticket_id=?', (key,))}
        if previous['code'] != code or previous_receipts != set(selected):
            raise RuleError('ID tiket sudah dipakai untuk permintaan berbeda.', 409)
        return {'ok': True, 'duplicate': True, 'ticketId': key}
    settings = rules(db)
    if not settings or phase(settings, at) not in ('day', 'night'):
        raise RuleError('Sesi Typhoon belum dibuka atau sudah berakhir.', 423)
    slot = available_slot(db, code, settings, at)
    if slot is None:
        raise RuleError('Member sudah menggunakan kuota Typhoon pada sesi ini.', 409)
    receipts = {row['id']: row for row in eligible_receipts(db, code, settings, at)}
    if any(key not in receipts for key in selected):
        raise RuleError('Struk tidak memenuhi sesi ini, sudah dipakai, belum diverifikasi, atau milik member lain.', 409)
    total = sum(receipts[key]['amount'] for key in selected)
    if total < THRESHOLD:
        raise RuleError('Total 1–3 struk yang dipilih belum mencapai Rp1.500.000.')
    stamp = at.isoformat()
    db.execute("INSERT INTO typhoon_tickets VALUES(?,?,?,?,'queued',?,?,?)",
               (key, code, settings['eventDate'], slot, total, stamp, stamp))
    db.executemany('INSERT INTO typhoon_receipts VALUES(?,?)', [(receipt, key) for receipt in selected])
    db.execute("INSERT INTO typhoon_audit(ticket_id,action,created_at) VALUES(?,'queued',?)", (key, stamp))
    return {'ok': True, 'duplicate': False, 'ticketId': key}


def change_status(db, data):
    key, target = data.get('id'), data.get('status')
    if not isinstance(key, str) or target not in ('playing', 'completed'):
        raise RuleError('Status tiket tidak valid.')
    ticket = db.execute('SELECT * FROM typhoon_tickets WHERE id=?', (key,)).fetchone()
    if not ticket:
        raise RuleError('Tiket tidak ditemukan.', 404)
    if ticket['status'] == target:
        return {'ok': True}
    if (ticket['status'], target) not in (('queued', 'playing'), ('playing', 'completed')):
        raise RuleError('Urutan tiket: menunggu → bermain → selesai. Tiket selesai tidak dapat dipakai lagi.', 409)
    stamp = now().isoformat()
    db.execute('UPDATE typhoon_tickets SET status=?,updated_at=? WHERE id=?', (target, stamp, key))
    db.execute('INSERT INTO typhoon_audit(ticket_id,action,created_at) VALUES(?,?,?)', (key, target, stamp))
    return {'ok': True}


def dashboard(db, private=False):
    settings = rules(db)
    event_date = settings['eventDate'] if settings else ''
    counts = {status: 0 for status in ('queued', 'playing', 'completed')}
    for row in db.execute('SELECT status,COUNT(*) AS count FROM typhoon_tickets WHERE event_date=? GROUP BY status', (event_date,)):
        counts[row['status']] = row['count']
    sql = '''SELECT t.id,t.code AS memberCode,c.name AS firstName,t.slot,t.status,t.created_at AS createdAt
      FROM typhoon_tickets t JOIN customers c ON c.code=t.code WHERE event_date=?
      ORDER BY CASE t.status WHEN 'playing' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,t.created_at,t.rowid'''
    rows = db.execute(sql + ('' if private else ' LIMIT 20'), (event_date,)).fetchall()
    tickets = [dict(row) for row in rows]
    if not private:
        tickets = [{key: row[key] for key in ('memberCode', 'firstName', 'slot', 'status')} for row in tickets]
    return {'configured': settings is not None, 'eventDate': event_date or None,
            'phase': phase(settings), 'counts': counts, 'tickets': tickets, 'serverNow': now().isoformat()}
