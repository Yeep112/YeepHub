import sys, os, time, tkinter as tk, subprocess, collections, pickle
here=os.path.dirname(os.path.abspath(__file__)); os.environ["YEEPHUB_TEST_HIDDEN"]="0"
code,tag=sys.argv[1],sys.argv[2]; sys.path.insert(0,code); os.chdir(code)
import tests
from yeephub import demo, gui
from tests.helpers import until
hub,d=demo.make(owner_mode=True)
root=tk.Tk(); root.geometry("1100x760+0+0"); win=gui.HubWindow(root,hub)
def idle(): until(root,lambda: not win._even_job and not any(c.unfilled for c in win.cards.values()) and not win.resizing,settle=6)
idle(); time.sleep(1.6); idle(); root.attributes("-topmost",tag=="top"); root.lift(); root.focus_force(); idle()
N=collections.Counter(); o=gui.Card._refresh
def r(s,v): N['card']+=1; return o(s,v)
gui.Card._refresh=r
from PIL import Image
def run(name,fn,secs=1.2):
    f=os.path.join(here,"c.pkl"); p=subprocess.Popen([sys.executable,os.path.join(here,"cap.py"),f,str(secs+.4)],stdout=subprocess.PIPE,text=True); p.stdout.readline(); 
    t0=time.time()
    while time.time()-t0<.15: root.update(); time.sleep(.002)
    N.clear(); c0=time.process_time(); t0=time.time(); best=0; fn()
    while time.time()-t0<secs:
        t=time.perf_counter(); n=root.tk.dooneevent(2); best=max(best,time.perf_counter()-t)
        if not n: time.sleep(.001)
    cpu=(time.process_time()-c0)*1000; p.wait(); F=[x for x in pickle.load(open(f,"rb")) if x[0]>t0]
    print(f"{tag:4} {name:18} frames {len(F):3} last change {1000*(F[-1][0]-t0) if F else 0:5.0f} ms | cpu {cpu:4.0f} longest {best*1000:4.0f} | {dict(N)}",flush=True)
    if name in ("cards max","cards restore","cards ci"):
        SH.append((tag+" "+name,[(round(1000*(x[0]-t0)),x[2],x[3]) for x in F[:12]]))
SH=[]
os.makedirs(os.path.join(here,"out"),exist_ok=True)
for mode in ("normal","compact","list"):
    win.set_view_mode(mode); idle(); m={"normal":"cards"}.get(mode,mode)
    run(m+" max",lambda:root.geometry("1900x1000+0+0")); run(m+" restore",lambda:root.geometry("1100x760+0+0"))
    ov=hub.view
    def view(app,*a,**kw):
        v=ov(app,*a,**kw)
        if v.get('pending'): v=dict(v,pending=dict(v['pending'],ci_state="running",ci_text="還在跑（1/9）"))
        return v
    hub.view=view; run(m+" ci",win.refresh_cards); hub.view=ov; win.refresh_cards(); idle()
    def drag(a,b,st):
        for i,w in enumerate(range(a,b,st)): root.after(16*i,lambda w=w:root.geometry(f"{w}x760"))
    run(m+" drag",lambda:drag(1100,900,-5),1.6); root.geometry("1100x760"); idle(); time.sleep(.6); idle()
win.set_view_mode("normal"); idle()
run("to compact",lambda:win.set_view_mode("compact")); run("to cards",lambda:win.set_view_mode("normal"))
import base64, io
from PIL import ImageDraw
W,H=380,214
im=Image.new("RGB",(W*6,sum(H*(1+(len(f)-1)//6) for _n,f in SH if f)),"white"); y=0; dr=ImageDraw.Draw(im)
for n,f in SH:
    for i,(ms,size,rgb) in enumerate(f):
        im.paste(Image.frombytes("RGB",size,rgb).resize((W,H)),(i%6*W,y+i//6*H)); dr.text((i%6*W+4,y+i//6*H+H-14),f"{n} {ms}ms",fill="red")
    y+=H*(1+(len(f)-1)//6) if f else 0
b=io.BytesIO(); im.save(b,"JPEG",quality=55); t=base64.b64encode(b.getvalue()).decode()
for i in range(0,len(t),4000): print("IMG"+tag+":"+t[i:i+4000])
win.close(); root.destroy(); demo.cleanup(d)
