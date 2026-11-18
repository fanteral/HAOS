from pathlib import Path
import os,subprocess,tempfile
repo=Path('/work1/projects/operating-system')
s=(repo/'buildroot-external/rootfs-overlay/usr/sbin/haos-config').read_text()
block=s[s.index('SSH_SERVICE=dropbear'):s.index('\n##\n# timesyncd')]
for name,openssh,incoming,existing,expected,action in [
 ('openssh key import',True,'new-key\n','old-key\n','new-key\n','start sshd'),
 ('openssh network only preserves',True,None,'old-key\n','old-key\n','start sshd'),
 ('openssh empty revokes keys only',True,'','old-key\n','','start sshd'),
 ('dropbear import unchanged',False,'new-key\n','old-key\n','new-key\n','start dropbear'),
 ('dropbear missing revokes unchanged',False,None,'old-key\n',None,'stop dropbear')]:
 with tempfile.TemporaryDirectory() as t:
  p=Path(t);(p/'config').mkdir();(p/'ssh').mkdir()
  auth=p/'ssh/authorized_keys';auth.write_text(existing)
  if incoming is not None:(p/'config/authorized_keys').write_text(incoming)
  if openssh:(p/'sshd').write_text('#!/bin/sh\n');(p/'sshd').chmod(0o755)
  script=block.replace('/usr/sbin/sshd',str(p/'sshd')).replace('/root/.ssh',str(p/'ssh'))
  shell='systemctl() { printf "%s %s\\n" "$1" "$2" >> "$LOG"; }\n'+script
  r=subprocess.run(['sh','-c',shell],env={**os.environ,'CONFIG_DIR':str(p/'config'),'LOG':str(p/'log')},capture_output=True,text=True)
  assert r.returncode==0,(name,r.stderr)
  assert (auth.read_text() if auth.exists() else None)==expected,name
  assert (p/'log').read_text().strip()==action,(name,(p/'log').read_text())
  print('PASS',name)
