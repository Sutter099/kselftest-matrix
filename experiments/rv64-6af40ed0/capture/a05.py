from rounds import run
run(5,'A03','mm:ksft_soft_dirty.sh','Expose Svrsw60t59b','Add svrsw60t59b to the A04 CPU.','A03 soft-dirty explicitly skipped despite CONFIG_MEM_SOFT_DIRTY=y. Test the extra software-reserved PTE bits; comparison also includes A04 CPU change.',cpu='rv64,v=on,ssnpm=on,svrsw60t59b=on',parent='A04')
