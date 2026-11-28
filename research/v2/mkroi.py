import pickle, sys, time
sys.path.insert(0, "research/edge")
import lab as LB
t=time.time()
L=LB.Lab(); d=pickle.load(open("/tmp/lab_cache.pkl","rb"))
d["hrr"]=L.herd("roi_raw"); d["hrc"]=L.herd("roi_clean", d["sc"])
pickle.dump(d, open("/tmp/lab_cache.pkl","wb")); print("done", time.time()-t)
