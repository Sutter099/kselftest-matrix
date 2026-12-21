from guest import setup
from rounds import run
run(10,'A03','full','Isolate drivers/net shards and rerun the full registry','Carry forward A09; extend the five-entry batch limit to drivers/net/*, including bonding. Same kernel, test bundle, guest tools and 25 s entry budget.','A09 shard 13 hit the 215 s guest guard after 14 of 36 verdicts. Repeat all entries, without filling gaps from another attempt.',cpu='rv64,v=on,ssnpm=on',setup=setup,overlay='env8',parent='A09')
