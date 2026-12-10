"""Versioned SQLite knowledge vault with WAL and parameterized SQL."""
import json,sqlite3,time
SCHEMA_VERSION=1
class KnowledgeVault:
 def __init__(self,path="axiom_knowledge.sqlite3"):
  self.db=sqlite3.connect(path,timeout=10); self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA busy_timeout=10000")
  self.db.execute("CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
  self.db.execute("""CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY,name TEXT NOT NULL,domain TEXT NOT NULL,ast_json TEXT NOT NULL,fidelity REAL NOT NULL,compression REAL NOT NULL,usage_count INTEGER NOT NULL DEFAULT 0,domain_limits TEXT NOT NULL,evidence TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL)""")
  self.db.execute("INSERT OR IGNORE INTO metadata VALUES('schema_version',?)",(str(SCHEMA_VERSION),)); ver=int(self.db.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()[0])
  if ver!=SCHEMA_VERSION: raise RuntimeError("Unsupported schema version")
  self.db.commit()
 def store(self,name,domain,ast,fidelity,compression,domain_limits=None,evidence=None,status="verified"):
  c=self.db.execute("INSERT INTO knowledge(name,domain,ast_json,fidelity,compression,domain_limits,evidence,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)",(name,domain,json.dumps(ast,sort_keys=True),float(fidelity),float(compression),json.dumps(domain_limits or {},sort_keys=True),json.dumps(evidence or {},sort_keys=True),status,time.time())); self.db.commit(); return c.lastrowid
 def fetch_macros(self,domain=None,limit=50):
  q="SELECT id,name,ast_json,domain,fidelity,compression FROM knowledge WHERE status='verified'"; args=[]
  if domain is not None: q+=" AND domain=?"; args.append(domain)
  q+=" ORDER BY fidelity DESC,usage_count DESC LIMIT ?"; args.append(int(limit))
  rows=self.db.execute(q,args).fetchall(); out=[{"id":r[0],"name":r[1],"ast":json.loads(r[2]),"domain":r[3],"fidelity":r[4],"compression":r[5]} for r in rows]
  for m in out: self.db.execute("UPDATE knowledge SET usage_count=usage_count+1 WHERE id=?",(m["id"],))
  self.db.commit(); return out
 def close(self): self.db.close()
