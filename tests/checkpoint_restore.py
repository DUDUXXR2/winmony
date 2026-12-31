"""Restore only a verified local BMS checkpoint through a disposable overlay."""
import hashlib
import re
from pathlib import Path


def sha256_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def verified_checkpoint(path, temporary, overflow_parents, expected_sha256):
    p=Path(path)
    t=Path(temporary)
    if (not re.fullmatch(r"[0-9a-f]{64}", expected_sha256) or
        not p.is_absolute() or not t.is_absolute() or
        p.resolve(strict=True)!=p or t.resolve(strict=True)!=t or
        not t.is_dir() or t.name!="snapshot-temp" or
        t.parent not in overflow_parents or p.parent!=t or
        "," in str(p) or not p.is_file() or
        not re.fullmatch(r"bms-[0-9]{19}-[0-9]{8}-[0-9]{6}\.qcow2",p.name)):
        raise RuntimeError("Unexpected private checkpoint path or digest")
    if sha256_file(p)!=expected_sha256:
        raise RuntimeError("Verified private checkpoint SHA256 mismatch")
    return p
