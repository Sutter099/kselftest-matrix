from followup import trial
trial(14,'mm:ksft_pagemap.sh','Expose Svrsw60t59b for pagemap','Add the two software-reserved PTE bits to the A10 CPU in a cold guest.','A10 skipped during userfaultfd initialization. Check whether advertising the RISC-V extension suffices for the requested write-protect features.',cpu='rv64,v=on,ssnpm=on,svrsw60t59b=on')
