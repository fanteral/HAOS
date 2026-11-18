from pathlib import Path
import tempfile,subprocess
b=Path('/work1/projects/operating-system/buildroot-external/board/rockchip/rk3528_r69max')
s=(b/'rootfs-overlay/usr/libexec/r69-root-auth-prepare').read_text()
with tempfile.TemporaryDirectory() as t:
 p=Path(t);f=p/'factory';f.mkdir();a=p/'auth'
 (f/'passwd.initial').write_text('root:x:0:0:root:/root:/bin/sh\nsshd:x:75:75:sshd:/var/empty:/bin/false\n')
 (f/'shadow.initial').write_text('root:FACTORY:1:0:99999:7:::\nsshd:*:1:0:99999:7:::\n')
 script=s.replace('/usr/share/r69-openssh',str(f)).replace('/mnt/overlay/etc/haos-auth',str(a))
 subprocess.run(['sh','-c',script],check=True)
 assert (a/'shadow').read_text()==(f/'shadow.initial').read_text()
 (a/'shadow').write_text('root:CUSTOMER_CHANGED:234:0:99999:7:::\nsshd:*:1:0:99999:7:::\n')
 (f/'shadow.initial').write_text('root:NEW_FACTORY:2:0:99999:7:::\nsshd:*:2:0:99999:7:::\nservice:*:2:0:99999:7:::\n')
 (f/'passwd.initial').write_text('root:x:0:0:root:/root:/bin/sh\nsshd:x:76:76:sshd:/var/empty:/bin/false\nservice:x:77:77:svc:/:/bin/false\n')
 subprocess.run(['sh','-c',script],check=True)
 assert (a/'shadow').read_text().startswith('root:CUSTOMER_CHANGED:234:')
 assert 'service:*:' in (a/'shadow').read_text()
 assert 'sshd:x:76:76:' in (a/'passwd').read_text()
 assert (a/'shadow').stat().st_mode&0o777==0o600
 assert (a/'passwd').stat().st_mode&0o777==0o644
 assert a.stat().st_mode&0o777==0o755
 assert not list(a.glob('.prepare.*'))
 print('PASS first seed, root password retention, account refresh and permissions')
 (a/'shadow').write_text('damaged\n')
 result=subprocess.run(['sh','-c',script],capture_output=True)
 assert result.returncode!=0
 assert (a/'shadow').read_text()=='damaged\n'
 print('PASS corrupted root entry fails without resetting customer password')
