from followup import trial, setup
trial(11,'cgroup:test_hugetlb_memcg','Account hugetlb on cgroup v2','Add memory_hugetlb_accounting at mount time in a fresh guest.','A10 explicitly skipped for disabled memory hugetlb accounting. The guest kernel implements this mount flag.',init=setup.replace('cgroup2 none','cgroup2 -o memory_hugetlb_accounting none'))
