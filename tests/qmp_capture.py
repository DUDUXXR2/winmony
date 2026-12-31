"""One-shot QMP screenshot with explicit stream lifetime.

A socket.makefile keeps the socket FD open after socket.close() until the file
is closed. QEMU's single QMP monitor won't greet a second client meanwhile.
"""
import json,socket
from pathlib import Path

def capture_qmp_screenshot(port,filename,timeout=15):
    with socket.create_connection(("127.0.0.1",port),timeout=timeout) as conn:
        conn.settimeout(timeout)
        with conn.makefile("rwb") as stream:
            line=stream.readline()
            if not line or "QMP" not in json.loads(line):raise RuntimeError("Missing QMP greeting")
            for seq,command,arguments in ((1,"qmp_capabilities",None),(2,"screendump",{"filename":str(filename).replace("\\","/")})):
                req={"execute":command,"id":seq}
                if arguments: req["arguments"]=arguments
                stream.write((json.dumps(req)+"\r\n").encode());stream.flush()
                while True:
                    line=stream.readline()
                    if not line:raise ConnectionError("QMP closed")
                    reply=json.loads(line)
                    if reply.get("id")==seq:
                        if "error" in reply:raise RuntimeError(str(reply["error"]))
                        break
