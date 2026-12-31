"""SPM bootstrap wire-format and permission-table reference model. NOT yet a guest kernel service.

ABI reference: OpenHarmony security_access_token, commit 17d88bfb36bea6c9370ba919ac41a22d16dd66b3,
interfaces/innerkits/token_setproc/src/spm_setproc.c and setproc_common.h (Apache-2.0).
No native token contents are recorded. Unknown, malformed, and unauthorized entries fail closed.
"""
from __future__ import annotations
import struct
from dataclasses import dataclass,replace
ADD=0xC0084110
# AArch64 C layout: update header 8 bytes; fixed entry size 208 bytes.
HEADER=struct.Struct('<BB6x')
ENTRY=struct.Struct('<6IQHHIQIIQQQ32I')
assert HEADER.size==8 and ENTRY.size==208
MAX_BATCH=50; BITMAP_SIZE=256; MAX_NAME=4096; MAX_EXTENDED=65536; MAX_ENTRIES=8192
@dataclass(frozen=True)
class Entry:
    uid:int; token:int; attr:int; index:int; apl:int; distribution:int; id_type:int; owner:int
    name:bytes; bitmap:bytes; extended:bytes
class WireError(ValueError):pass

def parse_update(data:bytes,reader):
    """reader(address,length) copies guest memory safely; never dereference a raw pointer here."""
    if len(data)<HEADER.size:raise WireError('short header')
    count,_=HEADER.unpack_from(data)
    if not 1<=count<=MAX_BATCH or len(data)!=HEADER.size+count*ENTRY.size:raise WireError('invalid batch length')
    result=[];seen=set()
    for n in range(count):
        fields=ENTRY.unpack_from(data,HEADER.size+n*ENTRY.size)
        version,uid,token,attr,index,name_size,name_off,apl,dist,id_type,owner,perm_size,ext_size,perm_off,ext_off,ptr,*reserved=fields
        if version!=1 or token==0 or token in seen or any(reserved):raise WireError('unknown version, invalid token, duplicate token or reserved fields')
        if not 1<=name_size<=MAX_NAME or perm_size!=BITMAP_SIZE or ext_size>MAX_EXTENDED:raise WireError('unsupported buffer lengths')
        total=name_size+perm_size+ext_size
        if (name_off,perm_off,ext_off)!=(0,name_size,name_size+perm_size) or not ptr or ptr+total>2**64-1:raise WireError('bad buffer offsets')
        b=reader(ptr,total)
        if not isinstance(b,bytes) or len(b)!=total:raise WireError('guest memory inaccessible')
        name=b[:name_size];bitmap=b[perm_off:ext_off];extended=b[ext_off:]
        if not name.rstrip(b'\0'):raise WireError('empty name')
        # Extended permissions are retained without granting any extended permission implicitly.
        seen.add(token);result.append(Entry(uid,token,attr,index,apl,dist,id_type,owner,name,bitmap,extended))
    return result

class PermissionTable:
    """Reference semantics for authorized init/service callers, not a substitute for guest isolation."""
    def __init__(self,issuer):self._issuer=issuer;self._entries={}
    def _authorize(self,caller):
        if caller is not self._issuer:raise PermissionError('untrusted permission registry writer')
    def add(self,caller,entries):
        self._authorize(caller);entries=list(entries);ids=[e.token for e in entries]
        if len(ids)!=len(set(ids)) or any(t in self._entries for t in ids):raise FileExistsError('duplicate entry')
        if len(self._entries)+len(entries)>MAX_ENTRIES:raise MemoryError('registry capacity')
        self._entries.update((e.token,e) for e in entries)
    def update(self,caller,entries):
        self._authorize(caller);entries=list(entries);ids=[e.token for e in entries]
        if len(ids)!=len(set(ids)) or any(t not in self._entries for t in ids):raise KeyError('unknown entry')
        self._entries.update((e.token,replace(e,uid=self._entries[e.token].uid)) for e in entries)
    def get(self,caller,token):self._authorize(caller);return self._entries.get(token)
    def remove(self,caller,token):self._authorize(caller);return self._entries.pop(token,None)
    def permits(self,token,operation):
        e=self._entries.get(token)
        if not e or type(operation) is not int or not 0<=operation<2048:return False
        word=struct.unpack_from('<I',e.bitmap,(operation//32)*4)[0]
        return bool(word&(1<<(operation%32)))
    def permits_extended(self,*_):return False # no authenticated extended-policy evaluator implemented yet
