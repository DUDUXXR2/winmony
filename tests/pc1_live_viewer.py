"""Read-only actual QEMU framebuffer viewer for Winmony PC1.
No synthetic desktop, no guest input, no changes to the guest."""
import json, pathlib, socket, threading, queue, time, tkinter as tk
from PIL import Image, ImageTk
STATE=pathlib.Path(__file__).resolve().parents[1]/'.local-state'
SCREEN=STATE/'pc1-live-frame.ppm'
stop=threading.Event();frames=queue.Queue(maxsize=1)
def send_frame(value):
    try: frames.get_nowait()
    except queue.Empty: pass
    try: frames.put_nowait(value)
    except queue.Full: pass
def qmp_cmd(f,seq,name,args=None):
    msg={'execute':name,'id':seq}
    if args is not None:msg['arguments']=args
    f.write((json.dumps(msg)+'\r\n').encode());f.flush()
    while True:
        b=f.readline()
        if not b:raise ConnectionError('QMP disconnected')
        result=json.loads(b)
        if result.get('id')!=seq:continue
        if result.get('error'):raise RuntimeError('QMP frame unavailable')
        return result.get('return')
def worker():
    while not stop.is_set():
        try:
            s=json.loads((STATE/'live-guest-session.json').read_text(encoding='utf-8'))
            if not s.get('active'):
                send_frame((None,'客体未运行，等待新的实际画面。'));stop.wait(4);continue
            port=int(s['qmp_port'])
            with socket.create_connection(('127.0.0.1',port),timeout=12) as conn:
                conn.settimeout(12)
                with conn.makefile('rwb') as f:
                    greeting=json.loads(f.readline())
                    if 'QMP' not in greeting:raise RuntimeError('Not QMP')
                    qmp_cmd(f,1,'qmp_capabilities')
                    qmp_cmd(f,2,'screendump',{'filename':SCREEN.as_posix()})
            with Image.open(SCREEN) as im:
                img=im.convert('RGB').copy()
            send_frame((img,f'实际客体帧 · {time.strftime("%H:%M:%S")} · {img.width}×{img.height} · 只读预览'))
        except Exception:
            send_frame((None,'等待客体实际帧；当前为后台测试，不是模拟桌面。'))
        stop.wait(4)
root=tk.Tk()
root.title('鸿蒙 PC1 — 真实客体画面')
root.configure(bg='#111111')
root.geometry('980x645')
label=tk.Label(root,bg='#000000',fg='#aaaaaa',text='等待真实鸿蒙客体画面',font=('Microsoft YaHei UI',14))
label.pack(fill='both',expand=True)
bar=tk.Label(root,text='正在连接实际虚拟机…',bg='#151515',fg='#eeeeee',font=('Microsoft YaHei UI',10),anchor='w',padx=10,pady=7)
bar.pack(fill='x')
latest=None
def poll():
    global latest
    try:
        while True:
            im,msg=frames.get_nowait()
            if im is not None:latest=im
            bar.configure(text=msg)
            if im is not None:
                w=max(100,label.winfo_width());h=max(100,label.winfo_height())
                im.thumbnail((w,h),Image.Resampling.LANCZOS)
                photo=ImageTk.PhotoImage(im)
                label.configure(image=photo,text='')
                label.image=photo
    except queue.Empty:pass
    root.after(300,poll)
def close():
    stop.set();root.destroy()
root.protocol('WM_DELETE_WINDOW',close)
threading.Thread(target=worker,daemon=True).start()
root.after(300,poll)
root.mainloop()
