"""Import intact prefix files from the externally interrupted attempt, not a retry."""
import hashlib,json,sys
from pathlib import Path
for p in sorted(Path('A01/logs').glob('*.txt')):
 b=p.read_bytes();sys.stdout.buffer.write(b);print(json.dumps(dict(file=str(p),size=len(b),sha256=hashlib.sha256(b).hexdigest())),file=sys.stderr)
print('A01 interrupted by operator: worker memory pressure. Raw shards imported in planned order. No replay.',file=sys.stderr)
sys.exit(1)
