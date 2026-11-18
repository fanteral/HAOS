from pathlib import Path
import tempfile,subprocess,crypt
repo=Path('/work1/projects/operating-system')
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/'Makefile'
 p.write_text('include '+str(repo/'buildroot-external/configs/rk3528_r69max_defconfig')+'\nall:\n\t@printf \'%s\' \'$(subst ",,$(BR2_TARGET_GENERIC_ROOT_PASSWD))\'\n')
 h=subprocess.check_output(['make','--no-print-directory','-s','-f',str(p)],text=True)
 assert h.startswith('$6$') and crypt.crypt('1234',h)==h
 print('PASS Make dollar escaping and factory root password hash')
