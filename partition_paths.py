"""Explicit local partition placement; manifest paths alone are never trusted."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
ALLOWED=frozenset(("system","chip_prod","sys_prod","vendor","anco_hmos","cust","version"))

def configured_overflow(config=None):
    if config is None:
        config=json.loads((ROOT/"local-config.json").read_text(encoding="utf-8"))
    overrides=config.get("pc_partition_overflow",{})
    if not isinstance(overrides,dict) or not set(overrides)<=ALLOWED:
        raise ValueError("Invalid PC partition overflow configuration")
    return overrides

def location(default_root,name,overrides):
    if name not in ALLOWED:raise ValueError("Invalid partition name")
    if name not in overrides:
        return Path(default_root).resolve()/f"{name}.img"
    raw=Path(overrides[name])
    if not raw.is_absolute() or raw.name!=f"{name}.img" or "," in str(raw) or ".." in raw.parts:
        raise ValueError("Invalid explicit partition file path")
    parent=raw.parent.resolve(strict=True)
    if parent!=raw.parent:raise ValueError("Overflow directory redirected")
    if raw.exists() and raw.resolve(strict=True)!=raw:raise ValueError("Overflow file redirected")
    return raw

def verify_image_path(default_root,row,overrides):
    expected=location(default_root,row["name"],overrides)
    actual=Path(row["path"]).resolve(strict=True)
    if actual!=expected or actual.stat().st_size!=row["bytes"] or "," in str(actual):
        raise RuntimeError("Unexpected partition image: "+row["name"])
    return actual
