"""Rehearse the Vercel adapter locally. Set emulator vars or dedicated development credentials."""
from pathlib import Path
import os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cloud_handler import CloudHandler
from http.server import ThreadingHTTPServer
if __name__=='__main__':
    if not os.environ.get('FIRESTORE_EMULATOR_HOST'):
        raise SystemExit('Rehearsal requires FIRESTORE_EMULATOR_HOST; production Firestore is refused.')
    port=int(os.environ.get('PORT','18680'))
    print(f'Cloud rehearsal on {port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),CloudHandler).serve_forever()
