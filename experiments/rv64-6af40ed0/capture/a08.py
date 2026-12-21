from guest import setup
from rounds import run
run(8,'A03','net:reuseaddr_conflict','Prepare loopback and guest dependencies','Add iproute2, GNU path tools, matching network modules, devpts and debugfs. Bring up lo; retain cgroup v2 and SSNPM.','The baseline cannot bind 127.0.0.1. Check for a verdict with a configured loopback device.',cpu='rv64,v=on,ssnpm=on',setup=setup,overlay='env8',parent='A06')
