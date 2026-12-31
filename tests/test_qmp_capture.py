import json,socket,threading,unittest
from qmp_capture import capture_qmp_screenshot

class QmpCaptureLifetimeTests(unittest.TestCase):
    def test_two_sequential_monitor_connections_close_stream(self):
        seen=[];errors=[]
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as server:
            server.bind(("127.0.0.1",0));server.listen(1);server.settimeout(2)
            port=server.getsockname()[1]
            def run():
                try:
                    for _ in range(2):
                        conn,_=server.accept()
                        with conn:
                            conn.settimeout(2)
                            with conn.makefile("rwb") as stream:
                                stream.write(b'{"QMP":{}}\n');stream.flush()
                                for i in range(2):
                                    req=json.loads(stream.readline());seen.append(req["execute"])
                                    stream.write((json.dumps({"id":req["id"],"return":{}})+"\n").encode());stream.flush()
                                self.assertEqual(stream.readline(),b"")
                except Exception as exc:errors.append(exc)
            worker=threading.Thread(target=run,daemon=True);worker.start()
            capture_qmp_screenshot(port,"first.ppm",2)
            capture_qmp_screenshot(port,"second.ppm",2)
            worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors,[])
            self.assertEqual(seen,["qmp_capabilities","screendump"]*2)
