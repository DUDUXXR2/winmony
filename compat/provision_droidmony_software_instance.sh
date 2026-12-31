#!/bin/sh
# Droidmony Chip.provision-inspired complete provisioning of NEW software-only
# VM keys. All secrets are generated locally in the isolated guest: no reuse,
# no hardware identity, no external service, and no host trust-store changes.
set -eu
[ "$#" = 1 ] && [ "$1" = /tmp/hmroot/data/.winmony-software-chip ] || exit 20
dest=$1
[ ! -e "$dest" ] || { echo WINMONY_EXISTING_SOFTWARE_CHIP_NOT_REPLACED; exit 21; }
[ ! -e "$dest.new" ] || { echo WINMONY_INCOMPLETE_SOFTWARE_CHIP_PRESERVED; exit 22; }
umask 077
tmp=$(mktemp -d /tmp/wm-sw-chip.XXXXXX)
case "$tmp" in /tmp/wm-sw-chip.*) ;; *) exit 23;; esac
trap 'rm -rf -- "$tmp"' EXIT HUP INT TERM
stage="$dest.new"
mkdir -m 0700 "$stage"
mkdir -m 0700 "$stage/huks" "$stage/user_auth" "$stage/pin_auth"
dd if=/dev/urandom of="$stage/huks/root" bs=32 count=1 2>/dev/null
dd if=/dev/urandom of="$stage/huks/token" bs=64 count=1 2>/dev/null
cp "$stage/huks/token" "$stage/user_auth/token"
who='Winmony software attestation (not a Huawei device)'
cat >"$tmp/ca.ext" <<'EOF'
[sw_ca]
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign,digitalSignature
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
mkreq() {
  openssl req -new -key "$1" -subj "/O=$who/CN=$2" -out "$3" >/dev/null 2>&1
}
sign() {
  openssl x509 -req -in "$1" -CA "$2" -CAkey "$3" -CAcreateserial -sha256 -days 7200 -extfile "$tmp/ca.ext" -extensions sw_ca -out "$4" >/dev/null 2>&1
}
for n in rsa_root rsa_ca rsa_device; do
  openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$tmp/$n.pem" >/dev/null 2>&1
done
openssl req -new -x509 -sha256 -days 7300 -key "$tmp/rsa_root.pem" -subj "/O=$who/CN=Winmony RSA Software Root" -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign,digitalSignature' -out "$tmp/rsa_root.crt" >/dev/null 2>&1
mkreq "$tmp/rsa_ca.pem" 'Winmony RSA Software CA' "$tmp/rsa_ca.csr"
sign "$tmp/rsa_ca.csr" "$tmp/rsa_root.crt" "$tmp/rsa_root.pem" "$tmp/rsa_ca.crt"
mkreq "$tmp/rsa_device.pem" 'Winmony RSA Software Device' "$tmp/rsa_device.csr"
sign "$tmp/rsa_device.csr" "$tmp/rsa_ca.crt" "$tmp/rsa_ca.pem" "$tmp/rsa_device.crt"
for pair in "rsa_root:root.der" "rsa_ca:ca.der" "rsa_device:device.der"; do n=${pair%:*}; f=${pair#*:}; openssl x509 -in "$tmp/$n.crt" -outform DER -out "$stage/huks/$f"; done
openssl rsa -in "$tmp/rsa_device.pem" -traditional -outform DER -out "$stage/huks/device.key" >/dev/null 2>&1
openssl verify -CAfile "$tmp/rsa_root.crt" -untrusted "$tmp/rsa_ca.crt" "$tmp/rsa_device.crt" >/dev/null
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:secp384r1 -out "$tmp/ec_root.pem" >/dev/null 2>&1
for n in ec_ca ec_device; do openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out "$tmp/$n.pem" >/dev/null 2>&1; done
openssl req -new -x509 -sha384 -days 7300 -key "$tmp/ec_root.pem" -subj "/O=$who/CN=Winmony ECC Software Root" -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign,digitalSignature' -out "$tmp/ec_root.crt" >/dev/null 2>&1
mkreq "$tmp/ec_ca.pem" 'Winmony ECC Software CA' "$tmp/ec_ca.csr"
sign "$tmp/ec_ca.csr" "$tmp/ec_root.crt" "$tmp/ec_root.pem" "$tmp/ec_ca.crt"
mkreq "$tmp/ec_device.pem" 'Winmony ECC Software Device' "$tmp/ec_device.csr"
sign "$tmp/ec_device.csr" "$tmp/ec_ca.crt" "$tmp/ec_ca.pem" "$tmp/ec_device.crt"
for pair in "ec_root:anon_root.der" "ec_ca:anon_ca.der" "ec_device:anon_dev.der"; do n=${pair%:*}; f=${pair#*:}; openssl x509 -in "$tmp/$n.crt" -outform DER -out "$stage/huks/$f"; done
openssl ec -in "$tmp/ec_ca.pem" -outform DER -out "$stage/huks/anon_ca.key" >/dev/null 2>&1
openssl ec -in "$tmp/ec_device.pem" -outform DER -out "$stage/huks/anon_dev.key" >/dev/null 2>&1
openssl verify -CAfile "$tmp/ec_root.crt" -untrusted "$tmp/ec_ca.crt" "$tmp/ec_device.crt" >/dev/null
test "$(wc -c < "$stage/huks/root")" = 32
test "$(wc -c < "$stage/huks/token")" = 64
cmp -s "$stage/huks/token" "$stage/user_auth/token"
printf '%s\n' "$who; isolated local test only, no real device attestation" > "$stage/provenance"
chmod 0600 "$stage/huks/"* "$stage/user_auth/token"
mv "$stage" "$dest"
echo WINMONY_DROIDMONY_NEW_SOFTWARE_INSTANCE_PROVISIONED
