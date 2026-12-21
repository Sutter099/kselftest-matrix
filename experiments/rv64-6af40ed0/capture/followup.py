from guest import setup
from rounds import run

def trial(n,scope,title,what,why,init=setup,cpu='rv64,v=on,ssnpm=on'):
    run(n,'A10',scope,title,what,why,cpu=cpu,setup=init,overlay='env8')
