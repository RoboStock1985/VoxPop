import sqlite3, sys, hashlib, secrets
sql = open(sys.argv[1], encoding="utf-8").read()
cx = sqlite3.connect(":memory:", isolation_level=None); cx.execute("PRAGMA foreign_keys=ON")
buf = ""; cx.execute("BEGIN")
for line in sql.splitlines(keepends=True):
    if not buf and (not line.strip() or line.strip().startswith("--")): continue
    buf += line
    if sqlite3.complete_statement(buf): cx.execute(buf); buf = ""
cx.execute("COMMIT")
T="2026-12-08T18:15:00.000Z"; rid=lambda p: f"{p}_{secrets.token_hex(8)}"; sha=lambda s: hashlib.sha256(s.encode()).hexdigest()
p,c,b,m1,m2,a=rid("p"),rid("c"),rid("b"),rid("m"),rid("m"),rid("a")
cx.execute("INSERT INTO projects(id,kind,title,folder,created_at,updated_at) VALUES (?,?,?,?,?,?)",(p,"book","The Long Quiet","Projects/the-long-quiet_"+p[2:8],T,T))
cx.execute("INSERT INTO manuscript_revisions(id,project_id,n,reason,created_at) VALUES (?,?,?,?,?)",(m1,p,1,"import",T))
cx.execute("INSERT INTO manuscript_revisions(id,project_id,n,parent_id,reason,created_at) VALUES (?,?,?,?,?,?)",(m2,p,2,m1,"edit",T))
cx.execute("INSERT INTO chapters(id,project_id,position,created_at,updated_at) VALUES (?,?,?,?,?)",(c,p,1.0,T,T))
cx.execute("INSERT INTO blocks(id,chapter_id,position,kind,created_at) VALUES (?,?,?,?,?)",(b,c,1.0,"paragraph",T))
cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)",(b,m1,"Night came in.",sha("Night came in."),T))
cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)",(b,m2,"Night came in off the estuary.",sha("x"),T))
print(cx.execute("select text from blocks where id=?",(b,)).fetchone())
m0=rid("m"); cx.execute("INSERT INTO manuscript_revisions(id,project_id,n,reason,created_at) VALUES (?,?,?,?,?)",(m0,p,3,"edit",T))
try:
    b2=rid("b"); cx.execute("INSERT INTO blocks(id,chapter_id,position,kind,created_at) VALUES (?,?,?,?,?)",(b2,c,2.0,"paragraph",T))
    cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)",(b2,m0,"x",sha("x"),T))
    cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)",(b2,m1,"older",sha("older"),T))
    print("NOT REFUSED older block rev")
except sqlite3.Error as e: print("ok refused older block revision:", e)
# derived take needs a parent; render needs recipe + work item
try:
    cx.execute("INSERT INTO segments(id,chapter_id,position,created_at,updated_at) VALUES (?,?,?,?,?)",(s:=rid("s"),c,1.0,T,T))
    cx.execute("INSERT INTO takes(id,segment_id,text_rev,attempt,source,spoken_text,spoken_sha256,path,audio_sha256,bytes,sample_rate,frames,duration_s,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (rid("t"),s,1,1,"derived","x",sha("x"),"work:a.flac",sha("a"),10,24000,10,0.1,T))
    print("NOT REFUSED derived without parent")
except sqlite3.Error as e: print("ok refused derived take without parent:", str(e)[:60])
try:
    cx.execute("UPDATE segments SET state='removed' WHERE id=?",(s,)); print("NOT REFUSED removed without removed_at")
except sqlite3.Error as e: print("ok refused removed state without removed_at:", str(e)[:60])
print("OK")
