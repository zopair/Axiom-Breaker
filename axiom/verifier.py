"""Independent finite-sample numeric and exact boolean checks."""
import math
from .ast_engine import evaluate,EvaluationError
def verify_numeric(ast,target,train,holdout,abs_tol=1e-6,rel_tol=1e-6):
 def score(samples):
  errs=[]
  for env in samples:
   try: got=float(evaluate(ast,env)); expected=float(target(env))
   except (EvaluationError,ValueError,TypeError,OverflowError): return False,float("inf")
   if not math.isfinite(got) or not math.isfinite(expected): return False,float("inf")
   errs.append(abs(got-expected))
   if not math.isclose(got,expected,abs_tol=abs_tol,rel_tol=rel_tol): return False,max(errs)
  return True,max(errs,default=0.0)
 a,x=score(train); b,y=score(holdout)
 return {"verified":a and b,"train_pass":a,"holdout_pass":b,"max_train_error":x,"max_holdout_error":y,"method":"finite-sample numerical agreement; not symbolic proof","samples_train":len(train),"samples_holdout":len(holdout)}
def verify_exact_bool(ast,target,samples):
 for env in samples:
  try:
   if evaluate(ast,env)!=target(env): return {"verified":False,"method":"exact finite-sample boolean comparison"}
  except EvaluationError: return {"verified":False,"method":"exact finite-sample boolean comparison"}
 return {"verified":True,"method":"exact finite-sample boolean comparison","samples":len(samples)}
