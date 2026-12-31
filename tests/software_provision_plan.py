"""Fresh, isolated software instance only, preserving existing virtual keys."""
PROVISION_COMPLETE = r"""if [ -e data/.winmony-software-chip ] || [ -e data/.winmony-software-chip.new ]; then echo WINMONY_EXISTING_SOFTWARE_CHIP_NOT_REPLACED; exit 21; fi
if find data/service/el1/public/huks_service data/data/huks_service -type f 2>/dev/null | grep -q .; then echo WINMONY_OLD_KEYSTORE_PRESENT_DO_NOT_REPLACE; exit 21; fi
mkdir -p /tmp/winiso
if ! grep -q ' /tmp/winiso ' /proc/mounts; then mount -t iso9660 -o ro /dev/sr0 /tmp/winiso; fi
apk add --no-network --repository /tmp/winiso/apks openssl
sh /mnt/provision_droidmony_software_instance.sh /tmp/hmroot/data/.winmony-software-chip"""

RESTORE_COMPLETE = r"""test -d data/.winmony-software-chip
 test ! -L data/.winmony-software-chip
 test ! -e data/.winmony-software-chip.new
 test -f data/.winmony-software-chip/provenance
 grep -Fxq 'Winmony software attestation (not a Huawei device); isolated local test only, no real device attestation' data/.winmony-software-chip/provenance
 for d in huks user_auth pin_auth; do test -d "data/.winmony-software-chip/$d"; test ! -L "data/.winmony-software-chip/$d"; done
 for f in root token root.der ca.der device.der device.key anon_root.der anon_ca.der anon_dev.der anon_ca.key anon_dev.key; do test -s "data/.winmony-software-chip/huks/$f"; test ! -L "data/.winmony-software-chip/huks/$f"; done
 test -f data/.winmony-software-chip/user_auth/token
 test ! -L data/.winmony-software-chip/user_auth/token
 echo WINMONY_EXISTING_COMPLETE_SOFTWARE_INSTANCE_PRESERVED"""


def complete_provision_plan(lines, restore=False):
    result=list(lines)
    matches=[i for i,line in enumerate(result) if line.startswith("if [ ! -d data/.winmony-software-chip ];")]
    if len(matches)!=1:raise RuntimeError("Expected one baseline provisioning step")
    result[matches[0]]=RESTORE_COMPLETE if restore else PROVISION_COMPLETE
    return result
