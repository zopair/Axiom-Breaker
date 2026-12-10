"""Run Axiom Breaker's bounded benchmark suite."""
import json
from axiom.benchmarks import run_all
from axiom.vault import KnowledgeVault
def main():
 result=run_all(); first=result["benchmarks"][0]
 if first.get("verified") and first.get("ast"):
  v=KnowledgeVault(); v.store("radial_norm","real_numeric",first["ast"],1.0,1.0/max(1,first.get("ast_nodes") or 1),{"x1":"nonnegative","x2":"nonnegative"},first); v.close()
 print(json.dumps(result,indent=2,sort_keys=True))
if __name__=="__main__": main()
