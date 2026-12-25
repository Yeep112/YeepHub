import sys, time, tkinter as tk, collections
sys.path.insert(0,'.')
import tests
from yeephub import demo, gui, gui_cards, gui_base
from tests.helpers import until
hub,d=demo.make(owner_mode=True)
root=tk.Tk(); print('screen',root.winfo_screenwidth(),root.winfo_screenheight()); root.geometry("1100x760+0+0"); win=gui.HubWindow(root,hub)
def idle(): until(root,lambda: not win._even_job and not any(c.unfilled for c in win.cards.values()) and not win.resizing,settle=6)
idle(); time.sleep(1.6); idle()
N=collections.Counter()
o=gui.Card._refresh
def r(s,v): N['card']+=1; return o(s,v)
gui.Card._refresh=r
of=gui.Card.fit
def ff(s): N['fit']+=1; return of(s)
gui.Card.fit=ff
oc=tk.Misc._w if 0 else None
real=root.tk
def pump_max(fn,secs=1.0):
    """跑 fn 再一直處理事件，回傳 (總忙碌ms, 最長一段ms)"""
    N.clear(); c0=time.process_time(); best=0
    t=time.perf_counter(); fn(); best=time.perf_counter()-t
    end=time.time()+secs
    while time.time()<end:
        t=time.perf_counter()
        # one event at a time
        n=root.tk.dooneevent(2) if hasattr(root.tk,'dooneevent') else 0
        dt=time.perf_counter()-t; best=max(best,dt)
        if not n: time.sleep(.002)
    return f"cpu {1000*(time.process_time()-c0):.0f} ms, longest {best*1000:.0f} ms, {dict(N)}"
for mode in ("normal","compact","list"):
    win.set_view_mode(mode); idle()
    print("==",mode)
    print(" refresh same   ",pump_max(win.refresh_cards))
    pend=hub.store
    ov=hub.view
    k=[0]
    def view(app,*a,**kw):
        v=ov(app,*a,**kw)
        if v.get('pending'): v=dict(v,pending=dict(v['pending'],ci_text=f"還在跑（{k[0]}/9）"))
        return v
    hub.view=view; k[0]=1
    print(" ci text changed",pump_max(win.refresh_cards))
    hub.view=ov; pump_max(win.refresh_cards)
    rt=time.time; time.time=lambda:rt()+600
    print(" 10 min tick    ",pump_max(win.refresh_cards))
    time.time=rt; pump_max(win.refresh_cards)
    print(" maximize       ",pump_max(lambda:root.geometry("1900x1000+0+0"),1.5), win._cols)
    print(" restore        ",pump_max(lambda:root.geometry("1100x760+0+0"),1.5), win._cols)
    def drag(a,b,st):
        for i,w in enumerate(range(a,b,st)):
            root.after(16*i,lambda w=w:root.geometry(f"{w}x760"))
    print(" drag 1100-900  ",pump_max(lambda:drag(1100,900,-5),2.0),win._cols)
    print(" drag 900-1100  ",pump_max(lambda:drag(900,1105,5),2.0),win._cols)
n=len(gui._descendants(root)); print('widgets',n)
win.close(); root.destroy(); demo.cleanup(d)
