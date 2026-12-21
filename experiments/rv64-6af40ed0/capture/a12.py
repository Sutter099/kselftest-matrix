from followup import trial
trial(12,'cgroup:test_freezer','Check freezer in an isolated guest','Cold boot A10 without the preceding core, CPU and cpuset programs. Retain the 25 s entry budget.','A06 passed but A10 failed test_cgfreezer_ptrace. Check if the same failure is visible in isolation; a repeat cannot establish the cause.')
