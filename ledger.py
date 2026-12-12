"""Receipt identity and reversible transaction cancellations, including legacy data."""
import re
import unicodedata


def receipt_key(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value)).casefold()


def initialize(db):
    columns = {row['name'] for row in db.execute('PRAGMA table_info(purchases)')}
    for column in ('voided_at', 'void_reason'):
        if column not in columns:
            db.execute(f'ALTER TABLE purchases ADD COLUMN {column} TEXT')
    db.execute('DROP INDEX IF EXISTS unique_physical_receipt')
    if not db.execute("SELECT 1 FROM settings WHERE key='receipt_identity_v2'").fetchone():
        # Preserve existing duplicate rows for the organizer to review; never discard receipts.
        for row in db.execute('SELECT id,receipt_number FROM purchases WHERE receipt_number IS NOT NULL').fetchall():
            db.execute('UPDATE purchases SET receipt_key=? WHERE id=?', (receipt_key(row['receipt_number']),row['id']))
        db.execute("INSERT INTO settings(key,value) VALUES('receipt_identity_v2','1')")
    db.executescript('''
      CREATE INDEX IF NOT EXISTS receipt_number_lookup ON purchases(receipt_key);
      CREATE TRIGGER IF NOT EXISTS reject_duplicate_receipt_insert
      BEFORE INSERT ON purchases WHEN NEW.voided_at IS NULL AND NEW.receipt_key IS NOT NULL
      BEGIN
        SELECT RAISE(ABORT,'duplicate_receipt_number') WHERE EXISTS(
          SELECT 1 FROM purchases WHERE receipt_key=NEW.receipt_key AND voided_at IS NULL);
      END;
      CREATE TRIGGER IF NOT EXISTS reject_duplicate_receipt_update
      BEFORE UPDATE OF receipt_key,voided_at ON purchases
      WHEN NEW.voided_at IS NULL AND NEW.receipt_key IS NOT NULL
        AND (OLD.voided_at IS NOT NULL OR OLD.receipt_key IS NOT NEW.receipt_key)
      BEGIN
        SELECT RAISE(ABORT,'duplicate_receipt_number') WHERE EXISTS(
          SELECT 1 FROM purchases WHERE receipt_key=NEW.receipt_key AND voided_at IS NULL AND id<>NEW.id);
      END;
      CREATE TABLE IF NOT EXISTS transaction_audit(
        id INTEGER PRIMARY KEY, purchase_id TEXT NOT NULL, action TEXT NOT NULL,
        reason TEXT NOT NULL, created_at TEXT NOT NULL);
    ''')


def duplicate(db, number_key, excluding=''):
    return db.execute('''SELECT id,code,receipt_number FROM purchases
      WHERE receipt_key=? AND voided_at IS NULL AND id<>? LIMIT 1''', (number_key,excluding)).fetchone()


def conflict_count(db):
    return db.execute('''SELECT COUNT(*) FROM (SELECT receipt_key FROM purchases
      WHERE voided_at IS NULL AND receipt_key IS NOT NULL GROUP BY receipt_key HAVING COUNT(*)>1)''').fetchone()[0]
