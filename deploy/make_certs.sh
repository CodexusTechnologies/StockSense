#!/bin/sh
# Creates a private certificate authority and one server certificate for the
# broker and the web address. Usage: make_certs.sh <folder> <host> [host ...]
set -e
D=$1; shift
mkdir -p "$D"; cd "$D"
[ -f ca.crt ] && { echo "certificates already exist in $D"; exit 0; }
umask 077
SAN=$(for h in "$@"; do case $h in *[!0-9.]*) printf 'DNS:%s,' "$h";; *) printf 'IP:%s,' "$h";; esac; done | sed 's/,$//')
openssl ecparam -name prime256v1 -genkey -noout -out ca.key
openssl req -x509 -new -key ca.key -sha256 -days 3650 -subj "/O=StockSense/CN=StockSense private CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" -out ca.crt
openssl ecparam -name prime256v1 -genkey -noout -out server.key
openssl req -new -key server.key -subj "/O=StockSense/CN=$1" -out server.csr
printf 'subjectAltName=%s\nbasicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=serverAuth\n' "$SAN" > ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 825 -sha256 -extfile ext -out server.crt
rm -f server.csr ext ca.srl
chmod 644 ca.crt server.crt
echo "certificate for $SAN written to $D"
