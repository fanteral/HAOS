from pathlib import Path
import subprocess,tempfile,hashlib,os
b=Path('/work1/projects/operating-system/buildroot-external/board/rockchip/rk3528_r69max')
s=(b/'rootfs-overlay/usr/libexec/r69-openssh-prepare').read_text()
with tempfile.TemporaryDirectory() as t:
 p=Path(t);(p/'rootssh').mkdir();(p/'rootssh/authorized_keys').write_text('test-key\n')
 validator=p/'validate';validator.write_text('#!/bin/sh\nexit 0\n');validator.chmod(0o755)
 script=s.replace('/mnt/overlay/etc/ssh',str(p/'hostkeys')).replace('/root/.ssh',str(p/'rootssh')).replace('/run/sshd',str(p/'runsshd')).replace('/usr/sbin/sshd',str(validator))
 for i in range(2):
  subprocess.run(['sh','-c',script],check=True)
  key=p/'hostkeys/ssh_host_ed25519_key'
  digest=hashlib.sha256(key.read_bytes()).hexdigest()
  if i==0:first=digest
  else:assert digest==first,'host key changed on second start'
  assert key.stat().st_mode&0o777==0o600
  assert (p/'hostkeys').stat().st_mode&0o777==0o700
  assert (p/'rootssh/authorized_keys').stat().st_mode&0o777==0o600
  assert not list((p/'hostkeys').glob('.keygen.*'))
 print('PASS generate host key, private modes, cleanup, stable key on restart')
 # An existing regular OpenSSH executable must survive Dropbear cleanup.
 target=p/'target';(target/'usr/bin').mkdir(parents=True);(target/'usr/sbin').mkdir()
 (target/'usr/bin/ssh').symlink_to('../sbin/dropbear')
 (target/'usr/bin/scp').write_text('openssh')
 (target/'usr/sbin/dropbear').write_text('old')
 subprocess.run(['sh',str(b/'post-build.sh'),str(target)],check=True)
 assert not (target/'usr/bin/ssh').is_symlink()
 assert (target/'usr/bin/scp').read_text()=='openssh'
 assert not (target/'usr/sbin/dropbear').exists()
 print('PASS remove stale Dropbear aliases and retain regular OpenSSH files')
