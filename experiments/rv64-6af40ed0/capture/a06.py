from rounds import run
run(6,'A03','cgroup','Mount cgroup v2','Mount the unified hierarchy at /sys/fs/cgroup before running the collection.','The baseline exposes cgroup support but no mounted v2 hierarchy. Recheck controller-dependent tests.',setup='mount -t cgroup2 none /sys/fs/cgroup')
