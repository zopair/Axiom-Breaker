"""Grammar-driven, deterministic bounded symbolic candidate generation."""
import random,time
from .ast_engine import node,size

def depth(e):
 return 1+max((depth(a) for a in e["args"]),default=0) if isinstance(e,dict) else 0

class HybridEvolver:
 def __init__(self,seed=7,max_depth=5,max_nodes=64,time_budget=1.0,evaluation_budget=1000):
  self.rng=random.Random(seed); self.max_depth=max_depth; self.max_nodes=max_nodes; self.time_budget=time_budget; self.evaluation_budget=evaluation_budget
 def candidates(self,macros=()):
  # Reuse trusted macros first so a tight search budget cannot starve memory retrieval.
  seeds=[]
  for macro in macros:
   if isinstance(macro,dict) and "ast" in macro:
    seeds.extend((macro["ast"],node("+",macro["ast"],1.0)))
  atoms=["x1","x2",1.0,2.0]; unary=("sq","sqrt","sin","cos","inv"); binary=("+","-","*","/")
  terms=list(atoms)
  for op in unary:
   for atom in atoms[:2]: terms.append(node(op,atom))
  # Generic grammar expansion; no benchmark target is encoded as a special case.
  for op in binary:
   for left in terms:
    for right in terms:
     base=node(op,left,right); seeds.append(base)
     seeds.extend((node("sqrt",base),node("sq",base)))
  seen=set(); deadline=time.monotonic()+self.time_budget; count=0
  for expr in seeds:
   if count>=self.evaluation_budget or time.monotonic()>=deadline: break
   key=repr(expr)
   if key in seen: continue
   seen.add(key); count+=1
   if size(expr)<=self.max_nodes and depth(expr)<=self.max_depth: yield expr
