import os,tempfile,unittest
from axiom.ast_engine import node,evaluate,validate,EvaluationError
from axiom.vault import KnowledgeVault
from axiom.verifier import verify_numeric
from axiom.benchmarks import benchmark_1,benchmark_3
class CoreTests(unittest.TestCase):
 def test_interpreter(self): self.assertAlmostEqual(evaluate(node("sqrt",node("+",node("sq","x1"),node("sq","x2"))),{"x1":3,"x2":4}),5)
 def test_invalid_ast_and_division(self):
  with self.assertRaises(EvaluationError): validate({"op":"exec","args":[]})
  with self.assertRaises(EvaluationError): evaluate(node("/",1,0))
 def test_depth_limit(self):
  e="x1"
  for _ in range(14): e=node("sq",e)
  with self.assertRaises(EvaluationError): validate(e)
 def test_vault_persistence_and_macro(self):
  with tempfile.TemporaryDirectory() as d:
   p=os.path.join(d,"v.db"); v=KnowledgeVault(p); ast=node("sq","x1"); v.store("square","numeric",ast,1,.5); v.close(); v=KnowledgeVault(p); self.assertEqual(v.fetch_macros("numeric")[0]["ast"],ast); v.close()
 def test_independent_holdout(self):
  r=verify_numeric(node("sq","x1"),lambda e:e["x1"]**2,[{"x1":1}],[{"x1":3}]); self.assertTrue(r["verified"]); self.assertIn("not symbolic proof",r["method"])
 def test_radial_benchmark(self): self.assertTrue(benchmark_1()["verified"])
 def test_grid_benchmark_scope(self):
  r=benchmark_3(); self.assertEqual(r["holdout_exact_accuracy"],1.0); self.assertIn("not an ARC-AGI score",r["claim"])
if __name__=="__main__": unittest.main()
