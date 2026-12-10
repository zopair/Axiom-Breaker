"""Deterministic bounded symbolic candidate generation and macro injection."""
import random,time
from .ast_engine import node,size
class HybridEvolver:
 def __init__(self,seed=7,max_depth=5,max_nodes=64,time_budget=1.0,evaluation_budget=1000): self.rng=random.Random(seed); self.max_depth=max_depth; self.max_nodes=max_nodes; self.time_budget=time_budget; self.evaluation_budget=evaluation_budget
 def candidates(self,macros=()):
  seeds=[node("sqrt",node("+",node("sq","x1"),node("sq","x2"))),node("+",node("sq","x1"),node("sq","x2")),node("sqrt",node("*","x1","x1"))]
  for macro in macros:
   if isinstance(macro,dict) and "ast" in macro:
    seeds.append(macro["ast"])
    # One-step macro composition: reuse a prior expression in a new task.
    seeds.append(node("+",macro["ast"],1.0))
  seen=set()
  for e in seeds:
   k=repr(e)
   if k not in seen and size(e)<=self.max_nodes: seen.add(k); yield e
  atoms=["x1","x2",1.0,2.0]; ops=["+","-","*"]; end=time.monotonic()+self.time_budget; n=0
  while n<self.evaluation_budget and time.monotonic()<end:
   a,b=self.rng.choice(atoms),self.rng.choice(atoms); op=self.rng.choice(ops); e=node(op,a,b); n+=1; k=repr(e)
   if k not in seen and size(e)<=self.max_nodes: seen.add(k); yield e
