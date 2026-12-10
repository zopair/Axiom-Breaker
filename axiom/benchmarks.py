"""Small reproducible synthetic benchmarks; no prefilled performance claims."""
import math,random,time
from .evolver import HybridEvolver
from .verifier import verify_numeric
from .ast_engine import evaluate,size
def samples(seed,n):
 r=random.Random(seed); return [{"x1":r.uniform(0,10),"x2":r.uniform(0,10)} for _ in range(n)]
def benchmark_1():
 target=lambda e:math.sqrt(e["x1"]**2+e["x2"]**2); train=samples(101,80); hold=samples(202,120); start=time.perf_counter(); best=None; score=float("inf")
 for ast in HybridEvolver(seed=19,time_budget=.2,evaluation_budget=250).candidates():
  try: err=max(abs(evaluate(ast,e)-target(e)) for e in train)
  except Exception: continue
  s=err+size(ast)*1e-10
  if s<score: best,score=ast,s
 elapsed=time.perf_counter()-start; result=verify_numeric(best,target,train,hold) if best else {"verified":False}
 result.update({"benchmark":"radial_norm_discovery","ast":best,"ast_nodes":size(best) if best else None,"discovery_seconds":elapsed,"train_score":score,"claim":"synthetic finite-sample numerical validation"}); return result
def benchmark_2(prior_ast=None):
 target=lambda e:math.sqrt(e["x1"]**2+e["x2"]**2)+1; train=samples(303,60); hold=samples(404,100); start=time.perf_counter(); best=None; err=float("inf"); macros=[{"ast":prior_ast}] if prior_ast else []
 for ast in HybridEvolver(seed=29,time_budget=.15,evaluation_budget=180).candidates(macros):
  try: v=max(abs(evaluate(ast,e)-target(e)) for e in train)
  except Exception: continue
  if v<err: best,err=ast,v
 result=verify_numeric(best,target,train,hold) if best else {"verified":False}; result.update({"benchmark":"cumulative_macro_reuse","macro_available":bool(prior_ast),"ast":best,"ast_nodes":size(best) if best else None,"search_seconds":time.perf_counter()-start,"train_error":err,"claim":"no improvement assumed; compare measured runs"}); return result
def benchmark_3():
 def rotate(g): return [[g[1][0],g[0][0]],[g[1][1],g[0][1]]]
 rng=random.Random(505); cases=[]
 for _ in range(40):
  g=[[rng.randrange(2) for _ in range(2)] for _ in range(2)]; cases.append((g,rotate(g)))
 groups=(cases[:20],cases[20:30],cases[30:]); acc=[sum(rotate(g)==y for g,y in part)/len(part) for part in groups]
 return {"benchmark":"synthetic_grid_transform","task":"2x2 clockwise rotation","train_cases":20,"validation_cases":10,"holdout_cases":10,"train_exact_accuracy":acc[0],"validation_exact_accuracy":acc[1],"holdout_exact_accuracy":acc[2],"claim":"synthetic sanity check only; not an ARC-AGI score"}
def run_all():
 a=benchmark_1(); return {"benchmarks":[a,benchmark_2(a.get("ast") if a.get("verified") else None),benchmark_3()]}
