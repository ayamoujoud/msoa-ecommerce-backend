#!/bin/sh
set -e
cd /certs

# 1) Autorite de certification interne (racine de confiance de toute l'equipe)
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.crt -days 365 -subj "/CN=MSOA Internal CA/O=msoa"

# 2) Certificat SERVEUR de Payments (le nom doit correspondre au SAN)
openssl req -newkey rsa:2048 -nodes -keyout payments.key -out payments.csr -subj "/CN=payments-mtls/O=msoa"
printf "subjectAltName=DNS:payments-mtls,DNS:localhost\nextendedKeyUsage=serverAuth\n" > server.ext
openssl x509 -req -in payments.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out payments.crt -days 365 -extfile server.ext

# 3) Certificats CLIENTS signes par la CA (le CN = identite du service)
printf "extendedKeyUsage=clientAuth\n" > client.ext
for s in orders-service shipping-service; do
  openssl req -newkey rsa:2048 -nodes -keyout $s.key -out $s.csr -subj "/CN=$s/O=msoa"
  openssl x509 -req -in $s.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out $s.crt -days 365 -extfile client.ext
done

# 4) Certificat client NON fiable : auto-signe, pas emis par notre CA
openssl req -x509 -newkey rsa:2048 -nodes -keyout rogue.key -out rogue.crt -days 365 -subj "/CN=orders-service/O=pirate"

rm -f *.csr *.ext *.srl
chmod 644 *.key
ls -l
