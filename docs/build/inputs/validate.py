import sqlite3, sys, hashlib, json
path = sys.argv[1]
sql = open(path, encoding="utf-8").read()
cx = sqlite3.connect(":memory:", isolation_level=None)
cx.execute("PRAGMA foreign_keys=ON")
# split statement by statement, the way the runner will (never executescript)
stmts, buf = [], ""
for line in sql.splitlines(keepends=True):
    if not buf and (line.strip() == "" or line.strip().startswith("--")):
        continue
    buf += line
    if sqlite3.complete_statement(buf):
        stmts.append(buf.strip()); buf = ""
assert buf.strip() == "", "trailing incomplete statement: " + buf[:200]
cx.execute("BEGIN IMMEDIATE")
for s in stmts:
    cx.execute(s)
cx.execute("PRAGMA user_version = 1")
cx.execute("COMMIT")
print("statements:", len(stmts))
print("application_id:", cx.execute("PRAGMA application_id").fetchone()[0])
print("tables:", cx.execute("select count(*) from sqlite_master where type='table'").fetchone()[0])
print("triggers:", cx.execute("select count(*) from sqlite_master where type='trigger'").fetchone()[0])
print("indexes:", cx.execute("select count(*) from sqlite_master where type='index' and sql is not null").fetchone()[0])
print("fk_check:", cx.execute("PRAGMA foreign_key_check").fetchall())
print("integrity:", cx.execute("PRAGMA integrity_check").fetchone()[0])

T = "2026-12-08T18:15:00.000Z"
def rid(p): 
    import secrets; return f"{p}_{secrets.token_hex(8)}"
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def expect_fail(sqlq, args=(), what=""):
    try:
        cx.execute(sqlq, args)
    except sqlite3.Error as e:
        print("  ok refused:", what, "->", str(e)[:70]); return
    raise SystemExit("NOT REFUSED: " + what)

p = rid("p"); c = rid("c"); s = rid("s"); v = rid("v"); w = rid("w"); q = rid("q"); t = rid("t"); a = rid("a")
cx.execute("INSERT INTO projects(id,kind,title,folder,created_at,updated_at) VALUES (?,?,?,?,?,?)", (p,"booth","Booth","Projects/booth_"+p[2:8],T,T))
expect_fail("INSERT INTO projects(id,kind,title,folder,created_at,updated_at) VALUES (?,?,?,?,?,?)", (rid("p"),"booth","Booth2","x",T,T), "second booth project")
cx.execute("INSERT INTO chapters(id,project_id,position,kind,created_at,updated_at) VALUES (?,?,?,?,?,?)", (c,p,1.0,"booth",T,T))
cx.execute("INSERT INTO segments(id,chapter_id,position,created_at,updated_at) VALUES (?,?,?,?,?)", (s,c,1.0,T,T))
cx.execute("INSERT INTO segment_texts(segment_id,text_rev,manuscript_text,spoken_text,spoken_sha256,reason,created_at) VALUES (?,?,?,?,?,?,?)", (s,1,"Hello there, Café.","Hello there, Cafe.",sha("Hello there, Cafe."),"new",T))
print("segment after text:", cx.execute("select text_rev, spoken_text from segments where id=?", (s,)).fetchone())
expect_fail("INSERT INTO segment_texts(segment_id,text_rev,manuscript_text,spoken_text,spoken_sha256,reason,created_at) VALUES (?,?,?,?,?,?,?)", (s,3,"x","x",sha("x"),"edit",T), "non-consecutive text_rev")
expect_fail("UPDATE segment_texts SET spoken_text='y' WHERE segment_id=?", (s,), "update append-only text")
print("fts 'cafe':", cx.execute("select count(*) from segments_fts where segments_fts match ?", ('"cafe"*',)).fetchone()[0])
cx.execute("INSERT INTO voices(id,name,source,folder,created_at,updated_at) VALUES (?,?,?,?,?,?)", (v,"Ada","clone","Voices/ada_"+v[2:8],T,T))
cx.execute("INSERT INTO voice_rights(voice_id,basis,label,self_declared_at,declaration_version,updated_at) VALUES (?,?,?,?,?,?)", (v,"own_voice","voice_replica",T,1,T))
expect_fail("INSERT INTO voice_rights(voice_id,basis,label,updated_at) VALUES (?,?,?,?)", (v,"designed","voice_replica",T), "label/basis mismatch (dup pk too)")
v2 = rid("v")
cx.execute("INSERT INTO voices(id,name,source,bound_engine_key,folder,created_at,updated_at) VALUES (?,?,?,?,?,?,?)", (v2,"Preset","preset","qwen3tts","Voices/preset_"+v2[2:8],T,T))
expect_fail("INSERT INTO voice_engines(voice_id,engine_key,updated_at) VALUES (?,?,?)", (v2,"chatterbox",T), "preset voice on another engine")
cx.execute("INSERT INTO voice_engines(voice_id,engine_key,updated_at) VALUES (?,?,?)", (v2,"qwen3tts",T))
expect_fail("UPDATE voices SET bound_engine_key='zonos3' WHERE id=?", (v2,), "rebind voice")
recipe = json.dumps({"engine_key":"chatterbox","fake":True}, sort_keys=True, separators=(",",":"))
cx.execute("INSERT INTO recipes(id,recipe_json,engine_key,device,precision,fake,created_at) VALUES (?,?,?,?,?,?,?)", (q,recipe,"chatterbox","cpu","fp32",1,T))
cx.execute("INSERT INTO work_items(id,kind,lane,status,origin,reason,seq,segment_id,text_rev,attempt,engine_key,dispatch_n,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (w,"generate","gpu","dispatched","booth","booth",1,s,1,1,"chatterbox",1,T,T))
expect_fail("INSERT INTO work_items(id,kind,lane,status,origin,reason,seq,segment_id,text_rev,attempt,engine_key,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (rid("w"),"generate","gpu","queued","booth","booth",2,s,1,1,"chatterbox",T,T), "duplicate generate attempt")
cols = "id,segment_id,text_rev,attempt,source,recipe_id,work_item_id,req_id,spoken_text,spoken_sha256,path,audio_sha256,bytes,sample_rate,frames,duration_s,created_at"
vals = (t,s,1,1,"render",q,w,w+":1","Hello there, Cafe.",sha("Hello there, Cafe."),"work:takes/x/"+t+".flac",sha("audio"),1000,24000,24000,1.0,T)
cx.execute(f"INSERT INTO takes({cols}) VALUES ({','.join('?'*len(vals))})", vals)
t2 = rid("t")
vals2 = (t2,)+vals[1:10]+("work:takes/x/"+t2+".flac",)+vals[11:]
expect_fail(f"INSERT INTO takes({cols}) VALUES ({','.join('?'*len(vals2))})", vals2, "duplicate take for an attempt")
expect_fail("UPDATE takes SET seed=5 WHERE id=?", (t,), "change take provenance")
expect_fail("DELETE FROM takes WHERE id=?", (t,), "delete take row")
cx.execute("UPDATE takes SET notes='nice', keep=1, keep_reason='owner' WHERE id=?", (t,))
cx.execute("UPDATE segments SET circled_take_id=?, circled_by='owner', circled_at=? WHERE id=?", (t,T,s))
s2 = rid("s")
cx.execute("INSERT INTO segments(id,chapter_id,position,created_at,updated_at) VALUES (?,?,?,?,?)", (s2,c,2.0,T,T))
expect_fail("UPDATE segments SET circled_take_id=?, circled_by='owner', circled_at=? WHERE id=?", (t,T,s2), "circle another segment's take")
j = rid("j"); n = rid("n")
cx.execute("INSERT INTO judges(id,config_json,created_at) VALUES (?,?,?)", (j,"{}",T))
expect_fail("INSERT INTO nq_checks(id,kind,take_id,judge_id,state,expected_sha256,finished_at) VALUES (?,?,?,?,?,?,?)", (n,"take",t,j,"not_run",sha("e"),T), "not_run without a reason")
expect_fail("INSERT INTO nq_checks(id,kind,take_id,judge_id,state,expected_sha256,finished_at) VALUES (?,?,?,?,?,?,?)", (n,"take",t,j,"fail",sha("e"),T), "take check with proof state")
cx.execute("INSERT INTO nq_checks(id,kind,take_id,judge_id,state,score,expected_sha256,finished_at) VALUES (?,?,?,?,?,?,?,?)", (n,"take",t,j,"pass",9.4,sha("e"),T))
cx.execute("UPDATE takes SET nq_state='pass', nq_score=9.4, nq_check_id=? WHERE id=?", (n,t))
expect_fail("UPDATE work_items SET status='done' WHERE id=?", (w,), "done without finished_at")
cx.execute("UPDATE work_items SET status='done', finished_at=? WHERE id=? AND status='dispatched' AND dispatch_n=1", (T,w))
expect_fail("INSERT INTO properties(key,value_json,updated_at) VALUES ('x','{bad',?)", (T,), "invalid JSON")
expect_fail("INSERT INTO perf_stats(engine_key,metric,samples,updated_at) VALUES ('e','rtf','many',?)", (T,), "STRICT type (text into INTEGER)")  
r = rid("r")
cx.execute("INSERT INTO renders(id,project_id,chapter_id,state,chain_json,created_at) VALUES (?,?,?,?,?,?)", (r,p,c,"building","{}",T))
cx.execute("UPDATE renders SET state='current', path='work:masters/x.flac', audio_sha256=?, duration_s=10.0, manifest_sha256=? WHERE id=?", (sha("m"),sha("mf"),r))
expect_fail("UPDATE renders SET path='work:masters/y.flac' WHERE id=?", (r,), "change a finished render")
cx.execute("INSERT INTO render_segments(render_id,position,segment_id,take_id,text_rev,start_s,end_s) VALUES (?,?,?,?,?,?,?)", (r,1,s,t,1,1.0,2.0))
lx = rid("l")
cx.execute("INSERT INTO lexicon_entries(id,engine_key,term,say_as,status,source,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)", (lx,"","Cholmondeley","Chumly","accepted","owner",T,T))
expect_fail("INSERT INTO lexicon_entries(id,engine_key,term,say_as,status,source,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)", (rid("l"),"","Cholmondeley","Chumley","accepted","owner",T,T), "duplicate global lexicon term")
cx.execute("INSERT INTO lexicon_entries(id,project_id,engine_key,term,say_as,status,source,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)", (rid("l"),p,"","Cholmondeley","Chumley","accepted","owner",T,T))
print("fk_check after inserts:", cx.execute("PRAGMA foreign_key_check").fetchall())
print("ALL OK")
