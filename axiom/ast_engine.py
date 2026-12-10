"""Validated bounded interpreter; never executes Python source."""
import math
OPS={"+","-","*","/","sq","sqrt","inv","sin","cos","exp","log","tanh","IF","==",">","<","AND","OR"}
class EvaluationError(ValueError): pass
def node(op,*args): return {"op":op,"args":list(args)}
def validate(e,depth=0,budget=None):
 if budget is None: budget=[256]
 budget[0]-=1
 if budget[0]<0 or depth>12: raise EvaluationError("AST resource limit")
 if isinstance(e,(int,float)) and not isinstance(e,bool):
  if not math.isfinite(float(e)): raise EvaluationError("non-finite constant")
  return
 if isinstance(e,str):
  if e not in {"r","c","val","x","x1","x2"}: raise EvaluationError("unknown variable")
  return
 if not isinstance(e,dict) or set(e)!={"op","args"} or e["op"] not in OPS or not isinstance(e["args"],list): raise EvaluationError("malformed or unsupported node")
 op=e["op"]; arity=3 if op=="IF" else (1 if op in {"sq","sqrt","inv","sin","cos","exp","log","tanh"} else 2)
 if len(e["args"])!=arity: raise EvaluationError("invalid arity")
 for a in e["args"]: validate(a,depth+1,budget)
def evaluate(e,env=None):
 env=env or {}; validate(e)
 def run(x):
  if isinstance(x,(int,float)) and not isinstance(x,bool): return float(x)
  if isinstance(x,str):
   if x not in env: raise EvaluationError("missing variable "+x)
   return env[x]
  op=x["op"]; v=[run(a) for a in x["args"]]
  try:
   if op=="+": z=v[0]+v[1]
   elif op=="-": z=v[0]-v[1]
   elif op=="*": z=v[0]*v[1]
   elif op=="/":
    if abs(v[1])<1e-15: raise EvaluationError("division by zero")
    z=v[0]/v[1]
   elif op=="sq": z=v[0]*v[0]
   elif op=="sqrt":
    if v[0]<0: raise EvaluationError("sqrt domain")
    z=math.sqrt(v[0])
   elif op=="inv":
    if abs(v[0])<1e-15: raise EvaluationError("inverse domain")
    z=1/v[0]
   elif op=="sin": z=math.sin(v[0])
   elif op=="cos": z=math.cos(v[0])
   elif op=="exp": z=math.exp(v[0])
   elif op=="log":
    if v[0]<=0: raise EvaluationError("log domain")
    z=math.log(v[0])
   elif op=="tanh": z=math.tanh(v[0])
   elif op=="IF": z=v[1] if v[0] else v[2]
   elif op=="==": z=v[0]==v[1]
   elif op==">": z=v[0]>v[1]
   elif op=="<": z=v[0]<v[1]
   elif op=="AND": z=bool(v[0]) and bool(v[1])
   elif op=="OR": z=bool(v[0]) or bool(v[1])
   else: raise EvaluationError("unknown op")
  except (OverflowError,ValueError) as ex: raise EvaluationError(str(ex)) from ex
  if isinstance(z,(int,float)) and (not math.isfinite(float(z)) or abs(z)>1e100): raise EvaluationError("numeric limit")
  return z
 return run(e)
def size(e): return 1+sum(size(a) for a in e["args"]) if isinstance(e,dict) else 1
