from guest import setup
from rounds import run
run(9,'A03','full','Recheck the entire registry with the A08 guest','Use SSNPM, cgroup2, devpts, debugfs, loopback, network modules, iproute2 and userspace utilities. Limit network batches to five entries and allow 26 concurrent guests on an unbounded host. No A05 or A07 overlay.','Measure the combined change against the first closed full baseline. Preserve the per-entry timeout and include every registered entry, even if its executable is missing.',cpu='rv64,v=on,ssnpm=on',setup=setup,overlay='env8',parent='A08')
