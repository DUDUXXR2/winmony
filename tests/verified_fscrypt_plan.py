"""Enable original filesystem encryption config only for a verified v1-capable new snapshot.

No service ready flags, OEM identity, permissions or encryption security levels are altered.
The original init setparam command may still reject the configuration; report actual result.
"""
import hashlib,json,re
from pathlib import Path
PARAM="fscrypt.policy.config"
EXPECTED="1:aes-256-cts:aes-256-xts"
CFG="system/system/etc/init/storage_daemon.cfg"
GUEST_CFG="/tmp/hmroot/system/etc/init/storage_daemon.cfg"

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def derive_policy(fstab):
    rows=[line.split() for line in fstab.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    matches=[row for row in rows if len(row)==5 and row[1]=="/data" and row[0].endswith("/by-name/userdata")]
    if len(matches)!=1:raise RuntimeError("Expected unique original userdata fstab row")
    values=[v[8:] for v in matches[0][3].split(",") if v.startswith("fscrypt=")]
    if values!=[EXPECTED]:raise RuntimeError("Unverified or different original encryption configuration")
    return values[0]

def verified_config(lab,receipt,rel,source):
    receipt=receipt.resolve(strict=True)
    if not receipt.is_relative_to(lab.resolve()) or receipt.name!="receipt.json":raise RuntimeError("Expected local original config receipt")
    r=json.loads(receipt.read_text(encoding="utf-8"))
    if r.get("source_sha256")!=source:raise RuntimeError("Firmware receipt mismatch")
    f=(receipt.parent/"configs"/rel).resolve(strict=True)
    if not f.is_relative_to(receipt.parent/"configs") or sha(f)!=r["files"].get(rel):raise RuntimeError("Original config SHA mismatch")
    return f

def original_config_with_policy(raw,policy,early=False):
    """Install the verified parameter in an original init job without changing service settings."""
    if policy!=EXPECTED:raise RuntimeError("Unverified encryption policy")
    obj=json.loads(raw)
    jobs=[j for j in obj["jobs"] if j["name"]=="post-fs"]
    if len(jobs)!=1 or jobs[0]["cmds"].count("start storage_daemon")!=1:raise RuntimeError("Original storage startup sequence changed")
    command="setparam "+PARAM+" "+policy
    needle='"start storage_daemon",'
    if raw.count(needle)!=1 or PARAM in raw:raise RuntimeError("Unsafe or ambiguous config insertion")
    expected=json.loads(raw)
    if early:
        # Prior post-fs test observed actual initial key setup before the parameter
        # existed, although it was present later. Use the earlier native init phase.
        if any(j["name"]=="pre-init" for j in expected["jobs"]):raise RuntimeError("Original pre-init job changed")
        expected["jobs"].insert(0,{"name":"pre-init","cmds":[command]})
        updated=json.dumps(expected,indent=4)+"\n"
    else:
        replacement='"'+command+'",\n                '+needle
        updated=raw.replace(needle,replacement,1)
        job=next(j for j in expected["jobs"] if j["name"]=="post-fs")
        job["cmds"].insert(job["cmds"].index("start storage_daemon"),command)
    if json.loads(updated)!=expected:raise RuntimeError("Original service settings modified")
    return updated

def prepare_verified_fscrypt(lab,firmware_receipt,storage_receipt,test_log,disk,source,output,early=False):
    # Verify the actual fresh v1-tested disk, not a pre-existing data volume.
    log=test_log.resolve(strict=True)
    if not log.is_relative_to(lab.parent) or not log.name.endswith(".log"):raise RuntimeError("Unexpected test log")
    text=log.read_text(encoding="utf-8",errors="replace")
    if not all(re.search(r"(?m)^"+re.escape(k)+r"\s*$",text) for k in ("WINMONY_HOST_NEW_QCOW2_ALL_ZERO_VERIFIED","WINMONY_FSCRYPT_V1_POLICY_VERIFIED","WINMONY_FSCRYPT_V1_LOCKED_READ_DENIED","WINMONY_FSCRYPT_V1_RESTORED_READ_VERIFIED","WINMONY_FSCRYPT_V1_PASS","WINMONY_FSCRYPT_TEST_PASS","WINMONY_ISOLATED_FSCRYPT_PASS="+str(disk))):
        raise RuntimeError("Actual successful isolated v1 and v2 receipt required")
    receipt_tokens=re.findall(r"(?m)^RECEIPT ([a-f0-9]{12}) rc=0\s*$",text)
    if len(set(receipt_tokens))<2:raise RuntimeError("Matching unique guest receipts missing")
    serial=lab/"fscrypt-probe"/("fscrypt-"+disk.stem.rsplit("-",1)[-1]+".serial.log")
    if not serial.is_file():raise RuntimeError("Actual guest serial log missing")
    serial_text=serial.read_text(encoding="utf-8",errors="replace")
    if "WINMONY_FSCRYPT_V1_PASS" not in serial_text or not re.search(r"(?m)^WINMONY_DONE_"+receipt_tokens[-1]+r"=0\s*$",serial_text):raise RuntimeError("Guest serial receipt mismatch")
    # Require fresh disk exact digest recorded at successful controller exit.
    rec=log.with_suffix(".receipt.json")
    evidence=json.loads(rec.read_text(encoding="utf-8"))
    if evidence.get("disk_sha256")!=sha(disk) or evidence.get("log_sha256")!=sha(log) or evidence.get("disk")!=str(disk) or evidence.get("process_exit")!=0:raise RuntimeError("Tested disk or success evidence changed")
    fstab=verified_config(lab,firmware_receipt,"vendor/etc/fstab.KirinX90",source)
    policy=derive_policy(fstab.read_text(encoding="utf-8"))
    original=verified_config(lab,storage_receipt,CFG,source)
    raw=original.read_text(encoding="utf-8")
    updated=original_config_with_policy(raw,policy,early)
    suffix="-pre-init" if early else ""
    path=output/("storage-daemon-original-fscrypt-"+sha(original)[:12]+suffix+".cfg")
    content=updated.encode("utf-8")
    if path.exists() and path.read_bytes()!=content:raise RuntimeError("Existing candidate differs")
    if not path.exists():path.write_bytes(content)
    return path,sha(original),sha(path)

def verified_fscrypt_plan(lines,candidate):
    path,original_sha,new_sha=candidate
    matches=[i for i,line in enumerate(lines) if line.startswith("env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot")]
    if len(matches)!=1:raise RuntimeError("Expected exact original init boundary")
    i=matches[0]
    lines=list(lines)
    lines.insert(i, "test \"$(sha256sum "+GUEST_CFG+" | awk '{print $1}')\" = "+original_sha+" && test \"$(sha256sum /mnt/"+path.name+" | awk '{print $1}')\" = "+new_sha+" && cp /mnt/"+path.name+" "+GUEST_CFG+" && echo WINMONY_VERIFIED_ORIGINAL_ENCRYPTION_CONFIGURATION_INSTALLED")
    return lines
