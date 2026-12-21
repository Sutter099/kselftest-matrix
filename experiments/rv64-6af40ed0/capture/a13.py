from followup import trial
trial(13,'net:gre_ipv6_lladdr.sh','Recheck the GRE timeout without neighbouring jobs','Run only the GRE address test in a cold guest with no other shards. Keep all test scenarios and the 25 s budget.','A10 printed successful checks before timing out. Check whether the timeout persists without the other network tests or concurrent VMs.')
