from pathlib import Path
import subprocess,tempfile
script=(Path(__file__).resolve().parent.parent / 'uboot-ab.ush').read_text()
# Run the actual command flow with mocked U-Boot storage commands; hardware tests separate.
mock=r'''
setenv() { local key=$1; shift; printf -v "$key" '%s' "$*"; }
env() {
 case "$1" in
 import) BOOT_ORDER=$ORDER; BOOT_A_LEFT=$A; BOOT_B_LEFT=$B; return "$IMPORT_FAIL";;
 export) printf 'STORE %s %s %s\n' "$BOOT_ORDER" "$BOOT_A_LEFT" "$BOOT_B_LEFT" >> "$LOG";;
 esac
}
mmc() { if [ "$1" = write ]; then return "$WRITE_FAIL"; fi; }
part() { if [ "$1" = start ]; then r69_env_lba=1310720; else root_uuid="uuid-${2##*:}"; fi; }
cmp.b() { return "${VERIFY_FAIL:-0}"; }
run() { eval "${!1}"; }
setexpr() { local key=$1; shift; printf -v "$key" '%s' "$(($1 $2 $3))"; }
load() { printf 'LOAD %s %s\n' "$2" "$4" >> "$LOG"; [ "${2##*:}" != "$FAIL_PART" ]; }
booti() { printf 'BOOT %s\n' "$bootargs" >> "$LOG"; exit 42; }
devtype=mmc; devnum=0
kernel_addr_r=0x02000000; fdt_addr_r=0x08300000
'''
cases=[
 ('A first',dict(ORDER='A B',A='3',B='3'),42,'rauc.slot=A','STORE A B 2 3'),
 ('B selected',dict(ORDER='B A',A='3',B='3'),42,'rauc.slot=B','STORE B A 3 2'),
 ('A exhausted',dict(ORDER='A B',A='0',B='3'),42,'rauc.slot=B','STORE A B 0 2'),
 ('A load failure falls back',dict(ORDER='A B',A='3',B='3',FAIL_PART='2'),42,'rauc.slot=B','STORE A B 2 2'),
 ('write fails closed',dict(ORDER='A B',A='3',B='3',WRITE_FAIL='1'),0,None,None),
 ('readback mismatch fails closed',dict(ORDER='A B',A='3',B='3',VERIFY_FAIL='1'),0,None,None),
 ('both exhausted',dict(ORDER='A B',A='0',B='0'),0,None,None),
 ('bad counter',dict(ORDER='A B',A='garbage',B='3'),0,None,None),
 ('empty bootstate',dict(ORDER='',A='',B='',IMPORT_FAIL='1'),42,'rauc.slot=A','STORE A B 2 3'),
]
for name,params,expected,boot,store in cases:
 with tempfile.TemporaryDirectory() as d:
  log=Path(d)/'log'; log.touch()
  defaults=dict(IMPORT_FAIL='0',WRITE_FAIL='0',FAIL_PART='none',LOG=str(log)); defaults.update(params)
  import os
  result=subprocess.run(['bash','-c',mock+'\n'+script],env={**os.environ,**defaults},capture_output=True,text=True)
  data=log.read_text()
  assert result.returncode==expected,(name,result.stdout,result.stderr)
  assert (boot in data if boot else 'BOOT ' not in data),(name,data)
  if store: assert store in data,(name,data)
  if name=='both exhausted': assert not data,(name,data)
  print('PASS',name)
