from pathlib import Path
import subprocess
import tempfile
import sys

root = Path(sys.argv[1] if len(sys.argv)>1 else '.lab9-tls').resolve()
root.mkdir(exist_ok=False)

def ssl(*args):
    subprocess.run(['openssl', *args], check=True, stderr=subprocess.PIPE)

# Dedicated CA for this pair only. Never distribute the signing key.
with tempfile.TemporaryDirectory() as tmp:
    ca = Path(tmp)/'ca.key'
    cert = Path(tmp)/'ca.crt'
    ssl('req','-x509','-newkey','rsa:2048','-nodes','-days','30','-subj','/CN=Lab9',
        '-addext','basicConstraints=critical,CA:TRUE','-keyout',ca,'-out',cert)
    for name,usage in [('inventory','serverAuth'),('orders','clientAuth')]:
        d = root/name
        d.mkdir()
        (d/'ca.crt').write_bytes(cert.read_bytes())
        csr = Path(tmp)/'request'
        ext = Path(tmp)/'extensions'
        ext.write_text(f'basicConstraints=CA:FALSE\nextendedKeyUsage={usage}\nsubjectAltName=DNS:{name}-service,DNS:localhost\n')
        ssl('req','-new','-newkey','rsa:2048','-nodes','-subj',f'/CN={name}-service',
            '-keyout',d/'tls.key','-out',csr)
        ssl('x509','-req','-in',csr,'-CA',cert,'-CAkey',ca,'-CAcreateserial',
            '-days','14','-extfile',ext,'-out',d/'tls.crt')
