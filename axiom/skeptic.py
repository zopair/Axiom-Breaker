"""Deterministic hypothesis seeds; optional Ollama is suggestion-only."""
import json,urllib.request,urllib.error
class SkepticAgent:
 def __init__(self,ollama_url=None,timeout=2): self.ollama_url=ollama_url; self.timeout=timeout; self.failures={}
 def record_failure(self,key,reason): self.failures[key]=self.failures.get(key,0)+1
 def priority(self,key): return 1/(1+self.failures.get(key,0))
 def propose(self,variables=("x1","x2")): return [{"kind":"symbolic_seed","variables":list(variables),"operators":["+","*","sq","sqrt"]}]
 def ask_ollama(self,prompt):
  if not self.ollama_url: return None
  data=json.dumps({"model":"qwen2.5:0.5b","prompt":prompt,"stream":False,"format":"json"}).encode(); req=urllib.request.Request(self.ollama_url.rstrip("/")+"/api/generate",data=data,headers={"Content-Type":"application/json"})
  try:
   with urllib.request.urlopen(req,timeout=self.timeout) as r: raw=json.loads(r.read().decode())
   obj=json.loads(raw.get("response","")); return obj if isinstance(obj,dict) else None
  except (OSError,ValueError,KeyError,urllib.error.URLError): return None
