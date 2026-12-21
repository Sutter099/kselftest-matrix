from rounds import run
run(4,'A03','riscv:pointer_masking','Advertise pointer masking','Enable QEMU ssnpm on the Vector-enabled CPU.','A03 reported Failed to enable pointer masking. CONFIG_RISCV_ISA_SUPM is already enabled; test the missing execution feature.',cpu='rv64,v=on,ssnpm=on')
