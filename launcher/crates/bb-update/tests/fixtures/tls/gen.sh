#!/usr/bin/env bash
# Regenerates the TLS pinning fixtures for bb-update's `tlspin` tests (feedCaPin, LAUNCHER.md §2.8/§5).
# Test-only throwaway keys (ECDSA P-256), never used anywhere else. Needs OpenSSL >= 3.4 (-not_before/-not_after).
#   root.crt         self-signed CA "BB Test Root"              (like Caddy's "Local Authority - Root")
#   inter.crt        CA "BB Test Intermediate", signed by root  (like Caddy's intermediate)
#   leaf.crt/.key    localhost + 127.0.0.1, signed by root       (Caddy `issuer internal { sign_with_root }`)
#   leaf-inter.crt   localhost + 127.0.0.1, signed by inter      (Caddy's default `tls internal` chain)
#   leaf-expired.crt localhost, signed by root, 2020-2021
#   other-root.crt / other-leaf.crt   an unrelated CA and its localhost leaf
#   selfsigned.crt   self-signed localhost leaf (CA:false)
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1
nb=20260101000000Z; na=20460101000000Z
key() { openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$1" 2>/dev/null; }
cat > ca.ext <<X
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
X
cat > leaf.ext <<X
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost,IP:127.0.0.1
X
ca_self() { # key out cn
  openssl req -new -key "$1" -subj "/CN=$3" -out tmp.csr
  openssl x509 -req -in tmp.csr -signkey "$1" -extfile ca.ext -not_before $nb -not_after $na -out "$2" -set_serial 0x$(openssl rand -hex 8)
}
sign() { # key out cn ext cacert cakey nb na
  openssl req -new -key "$1" -subj "/CN=$3" -out tmp.csr
  openssl x509 -req -in tmp.csr -CA "$5" -CAkey "$6" -extfile "$4" -not_before "$7" -not_after "$8" -out "$2" -set_serial 0x$(openssl rand -hex 8)
}
key root.key; ca_self root.key root.crt "BB Test Root"
key inter.key; sign inter.key inter.crt "BB Test Intermediate" ca.ext root.crt root.key $nb $na
key leaf.key
sign leaf.key leaf.crt "" leaf.ext root.crt root.key $nb $na
sign leaf.key leaf-inter.crt "" leaf.ext inter.crt inter.key $nb $na
sign leaf.key leaf-expired.crt "" leaf.ext root.crt root.key 20200101000000Z 20210101000000Z
key other-root.key; ca_self other-root.key other-root.crt "BB Other Root"
sign leaf.key other-leaf.crt "" leaf.ext other-root.crt other-root.key $nb $na
openssl req -new -key leaf.key -subj "/CN=localhost" -out tmp.csr
openssl x509 -req -in tmp.csr -signkey leaf.key -extfile leaf.ext -not_before $nb -not_after $na -out selfsigned.crt
for f in *.crt; do openssl x509 -in "$f" -outform DER -out "${f%.crt}.der"; done
rm -f tmp.csr ca.ext leaf.ext root.key inter.key other-root.key *.srl *.crt
# leaf.key stays: the in-process TLS server in the tests serves leaf/leaf-inter with it.
openssl pkcs8 -topk8 -nocrypt -in leaf.key -outform DER -out leaf.key.der
rm -f leaf.key
sha256sum *.der > SHA256SUMS
