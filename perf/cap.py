import sys, time, hashlib, mss, pickle
out=sys.argv[1]; dur=float(sys.argv[2]); F=[]
with mss.mss() as s:
    m={"left":0,"top":0,"width":1920,"height":1080}
    print("ready",flush=True); end=time.time()+dur; last=None
    while time.time()<end:
        t=time.time(); g=s.grab(m); h=hashlib.md5(g.rgb).hexdigest()
        if h!=last: F.append((t,h,g.size,g.rgb)); last=h
pickle.dump(F,open(out,"wb"))
