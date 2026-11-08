import copy
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from viraltr_scout.goal_scout import GoalError, GoalStore, production_gate, score, validate_goal
from viraltr_scout.goal_scout.__main__ import main
from viraltr_scout.goal_scout.model import CORE, load_json
from viraltr_scout.goal_scout.storage import Budget, archive_records, inventory, register_licensed_asset, reserve
from viraltr_scout.goal_scout.studio import export_edit_plan
from viraltr_scout.compact import iter_jsonl_gz
from viraltr_scout.studio.production_models import read_edit_plan


@pytest.fixture
def goal():
    g = dict(schema_version=1, id="test-mert-2024", player="Mert Müldür", team="Türkiye", opponent="Gürcistan",
             competition="EURO 2024", season="2024", match_date="2024-06-18", minute="25", score_before="0-0",
             score_after="1-0", final_score="3-1", categories=["volley"], description="Synthetic fixture, not research evidence",
             historical_significance="Test", sources=[], rights={"status":"NOT_CHECKED", "holder":None, "permission_evidence":None, "scope":{}},
             visual_suitability="original_graphics", research_status="verified", production_status="RESEARCH",
             scoring={"aesthetic":28,"historical":20,"hook":18,"story":12,"av":None,
                      "reasons":{k:"Synthetic editorial test" for k in ("aesthetic","historical","hook","story")}},
             updated_at="2026-11-07T20:00:00+03:00", revision=0)
    for publisher, domain in (("Test A", "example.com"), ("Test B", "example.org")):
        g["sources"].append({"url":f"https://{domain}/test", "publisher":publisher,
                             "accessed_at":g["updated_at"], "claims":{k:g[k] for k in CORE}})
    return g


def grant(g):
    g["rights"] = {"status":"PERMISSION_GRANTED", "holder":"Test rights owner", "permission_evidence":"https://example.net/permit",
                   "scope":{"platform":"YouTube/Shorts", "commercial":True, "territories":["TR"],
                            "valid_from":"2020-01-01", "valid_until":"2030-12-31", "editing":True,
                            "audio_cleared":True, "commentary_cleared":True, "attribution":"Test credit"}}
    return g


def test_create_get_search_update_and_no_overwrite(tmp_path, goal):
    s=GoalStore(tmp_path/"goals.db")
    s.put(goal)
    assert s.list("mert")[0]["minute"] == "25"
    assert s.list("%' OR 1=1 --") == []
    with pytest.raises(GoalError, match="Revision"):
        s.put(goal)
    updated=s.get(goal["id"]); updated["description"]="Updated"
    assert s.put(updated,expected_revision=0)["revision"] == 1
    with pytest.raises(GoalError,match="Revision"):
        s.put(updated,expected_revision=0)
    assert s.get(goal["id"])["description"]=="Updated"


def test_duplicate_and_batch_failure_are_atomic(tmp_path, goal):
    s=GoalStore(tmp_path/"g.db")
    second=copy.deepcopy(goal); second["id"]="another-id"
    with pytest.raises(GoalError,match="Duplicate"):
        s.import_goals([goal,second])
    assert s.list()==[]


@pytest.mark.parametrize("field,value",[("match_date","2030-01-01"),("minute",25),("minute","0"),("score_after","3-0"),
                                        ("final_score","0-0"),("revision",True),("categories",["unknown"]),("schema_version",2)])
def test_bad_data_rejected(goal,field,value):
    goal[field]=value
    with pytest.raises(GoalError): validate_goal(goal)


def test_null_unknown_allowed_only_unverified(goal):
    goal["minute"]=None
    with pytest.raises(GoalError): validate_goal(goal)
    goal["research_status"]="unverified"
    assert validate_goal(goal)["minute"] is None
    with pytest.raises(GoalError,match="Verified"):
        production_gate(goal,"original_graphics")


@pytest.mark.parametrize("mutation",["publisher","domain","claim"])
def test_false_corroboration_rejected(goal,mutation):
    if mutation=="publisher": goal["sources"][1]["publisher"]="Test A"
    if mutation=="domain": goal["sources"][1]["url"]="https://example.com/other"
    if mutation=="claim": goal["sources"][1]["claims"]["minute"]="23"
    with pytest.raises(GoalError,match="independent"): validate_goal(goal)


def test_score_complete_incomplete_limits_and_reason(goal):
    assert score(goal["scoring"])=={"total":None,"known_points":78,"assessed_maximum":90,"complete":False}
    goal["scoring"]["av"]=8; goal["scoring"]["reasons"]["av"]="Local reviewed asset"
    assert score(goal["scoring"])["total"]==86
    goal["scoring"]["av"]=float("nan")
    with pytest.raises(GoalError): score(goal["scoring"])


@pytest.mark.parametrize("status",["NOT_CHECKED","RIGHTS_HOLDER_IDENTIFIED","PERMISSION_REQUESTED","REVIEW_REQUIRED","REJECTED","PERMISSION_GRANTED"])
def test_footage_denied_without_scope_and_original_route_separate(goal,status):
    goal["rights"]["status"]=status
    with pytest.raises(GoalError,match="Footage blocked"): production_gate(goal,"licensed_footage")
    assert production_gate(goal,"original_graphics")["external_footage"] is False


@pytest.mark.parametrize("field,value",[("commercial",False),("editing",False),("audio_cleared",False),("commentary_cleared",False),
                                      ("territories",["GB"]),("valid_until","2020-01-01"),("attribution","")])
def test_permission_scope_failures(goal,field,value):
    grant(goal)["rights"]["scope"][field]=value
    with pytest.raises(GoalError): production_gate(goal,"licensed_footage",on_date="2026-11-07")


def test_asset_permission_and_content_dedup(tmp_path,goal):
    s=GoalStore(tmp_path/"g.db"); s.put(goal)
    f=tmp_path/"local.txt"; f.write_bytes(b"synthetic asset")
    with pytest.raises(GoalError): register_licensed_asset(s,goal["id"],f,"https://example.com/source")
    updated=grant(s.get(goal["id"])); s.put(updated,expected_revision=0)
    register_licensed_asset(s,goal["id"],f,"https://example.com/source")
    with pytest.raises(GoalError,match="Duplicate"): register_licensed_asset(s,goal["id"],f,"https://example.com/other")


def test_backup_restore_preserves_prior_revision_and_unrelated_db(tmp_path,goal):
    s=GoalStore(tmp_path/"g.db"); s.put(goal)
    snapshot=tmp_path/"backup.db"; assert s.snapshot(snapshot)["bytes"]>0
    updated=s.get(goal["id"]); updated["description"]="later"
    s.put(updated,expected_revision=0)
    restored=GoalStore.restore(snapshot,tmp_path/"restored.db")
    assert restored.get(goal["id"])["revision"]==0
    assert s.get(goal["id"])["revision"]==1
    with pytest.raises(FileExistsError): s.snapshot(snapshot)
    foreign=tmp_path/"foreign.db"
    with sqlite3.connect(foreign) as d: d.execute("CREATE TABLE scout(id)")
    before=foreign.read_bytes()
    with pytest.raises(GoalError,match="unrelated"): GoalStore(foreign)
    assert foreign.read_bytes()==before


def test_quota_measured_free_margin_and_dry_run(tmp_path,monkeypatch):
    root=tmp_path/"storage"
    monkeypatch.setattr("viraltr_scout.goal_scout.storage.shutil.disk_usage",lambda p:SimpleNamespace(total=1000,free=500))
    with reserve(root,"temp",20,Budget(cache_bytes=100,temp_bytes=50)) as folder:
        (folder/"keep.txt").write_bytes(b"a"*20)
    with pytest.raises(GoalError,match="quota"): 
        with reserve(root,"temp",31,Budget(cache_bytes=100,temp_bytes=50)): pass
    with pytest.raises(GoalError,match="margin"):
        with reserve(root,"cache",400,Budget(cache_bytes=1000,temp_bytes=50)): pass
    report=inventory(root)
    assert report["usage"]["temp"]==20 and not report["deletion_performed"]
    assert Path(report["cleanup_dry_run"][0]["path"]).exists()


def test_archive_and_export_roundtrip_csv_injection(tmp_path,goal):
    s=GoalStore(tmp_path/"g.db"); s.put(goal)
    archive_records(tmp_path/"goals.jsonl.gz",s.list())
    assert list(iter_jsonl_gz(tmp_path/"goals.jsonl.gz"))[0]["id"]==goal["id"]
    s.export(tmp_path/"goals.json")
    assert load_json((tmp_path/"goals.json").read_text(encoding="utf-8"))[0]["id"]==goal["id"]
    with pytest.raises(FileExistsError): s.export(tmp_path/"goals.json")
    g=s.get(goal["id"]); g["player"]="=BAD()"; g["research_status"]="unverified"; s.put(g,expected_revision=0)
    s.export(tmp_path/"goals.csv","csv")
    assert "'=BAD()" in (tmp_path/"goals.csv").read_text(encoding="utf-8-sig")


def test_studio_handoff_roundtrip_never_executes(tmp_path,goal):
    content={"title":"Test", "narration":"Test", "description":"Test", "thumbnail_text":"Test", "duration_seconds":30,
             "storyboard":[{"start":0,"end":30,"screen_text":"Original test"}]}
    target=tmp_path/"plan.json"
    export_edit_plan(goal,content,target)
    plan=read_edit_plan(target)
    assert plan.target_duration_seconds==30 and "Temsili" in plan.attribution_text
    with pytest.raises(FileExistsError): export_edit_plan(goal,content,target)
    with pytest.raises(GoalError): export_edit_plan(goal,content,tmp_path/"blocked.json",route="licensed_footage")
    assert not (tmp_path/"blocked.json").exists()


@pytest.mark.parametrize("bad",['{"id":1,"id":2}','{"x":NaN}','{"x":Infinity}'])
def test_strict_json(bad):
    with pytest.raises(GoalError): load_json(bad)


def test_cli_import_get_and_invalid_exit(tmp_path,goal,capsys):
    f=tmp_path/"input.json"; f.write_text(json.dumps([goal]),encoding="utf-8")
    args=["--db",str(tmp_path/"g.db")]
    assert main(args+["import",str(f)])==0
    capsys.readouterr()
    assert main(args+["get",goal["id"]])==0
    assert json.loads(capsys.readouterr().out)["minute"]=="25"
    with pytest.raises(SystemExit) as exc: main(args+["import",str(f)])
    assert exc.value.code==2


@pytest.mark.parametrize("field,value",[("categories",[{}]),("research_status",[]),("visual_suitability",{}),("production_status",[])])
def test_malformed_container_values_are_validation_errors(goal,field,value):
    goal[field]=value
    with pytest.raises(GoalError): validate_goal(goal)


def test_output_validation_uses_actual_probe_metadata(tmp_path,monkeypatch):
    from viraltr_scout.goal_scout.render import probe_output
    output=tmp_path/"synthetic.mp4"; output.write_bytes(b"synthetic output, not real media")
    data={"streams":[{"codec_type":"video","width":1080,"height":1920,"codec_name":"h264","pix_fmt":"yuv420p"},
                     {"codec_type":"audio","codec_name":"aac"}],"format":{"duration":"38"}}
    monkeypatch.setattr("viraltr_scout.goal_scout.render.subprocess.run",lambda *a,**kw:SimpleNamespace(stdout=json.dumps(data)))
    assert probe_output(output,Path("ffprobe"))["height"]==1920
    data["streams"][0]["width"]=1920
    with pytest.raises(GoalError): probe_output(output,Path("ffprobe"))


def test_speech_uses_available_pwsh_and_keeps_narration_as_data(tmp_path,monkeypatch):
    import wave
    from viraltr_scout.goal_scout.render import synthesize_windows
    monkeypatch.setattr("shutil.which",lambda name:"local-pwsh" if name=="pwsh" else None)
    calls=[]
    def run(args,**kwargs):
        calls.append(args)
        assert "literal $() narration" not in args[-1]
        assert "Microsoft Tolga" in args[-1]
        with wave.open(kwargs["env"]["VIRALTR_SPEECH_WAVE"],"wb") as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(8000);f.writeframes(b"\0\0"*8000)
    monkeypatch.setattr("viraltr_scout.goal_scout.render.subprocess.run",run)
    path,duration=synthesize_windows("literal $() narration",tmp_path)
    assert calls[0][0]=="local-pwsh" and path.exists() and duration==1


def _v3_content():
    starts=[0,4,8,13,17,21,25,28]; ends=starts[1:]+[33]
    return {"duration_seconds":33,"storyboard":[{"start":s,"end":e,"screen_text":f"Sahne {i}","narration":"metin"}
                                                for i,(s,e) in enumerate(zip(starts,ends))]}


def test_v3_storyboard_accepts_reviewed_shape_and_lyra_pilot():
    from viraltr_scout.goal_scout.render import check_v3_storyboard
    check_v3_storyboard(_v3_content())
    pilot=Path(__file__).resolve().parents[1]/"research"/"goal_scout"/"pilot.json"
    if pilot.exists():
        check_v3_storyboard(load_json(pilot.read_text(encoding="utf-8")))


@pytest.mark.parametrize("change",["emoji","arrow","dingbat","selector","beats","duration","no_narration","blank_narration"])
def test_v3_storyboard_rejects_unrenderable_or_unexpected_input(change):
    from viraltr_scout.goal_scout.render import check_v3_storyboard
    c=_v3_content()
    if change=="emoji": c["storyboard"][-1]["screen_text"]+=" \U0001F447"
    elif change=="arrow": c["storyboard"][0]["narration"]+=" ↓"
    elif change=="dingbat": c["storyboard"][0]["screen_text"]+=" ✔"
    elif change=="selector": c["storyboard"][0]["screen_text"]+="️"
    elif change=="beats": c["storyboard"][2]["start"]=9
    elif change=="duration": c["duration_seconds"]=30
    elif change=="no_narration": del c["storyboard"][1]["narration"]
    else: c["storyboard"][1]["narration"]="  "
    with pytest.raises(GoalError): check_v3_storyboard(c)


def _v4_content():
    starts=[0,4,8,12,16,20,24,27]; ends=starts[1:]+[32]
    return {"duration_seconds":32,"storyboard":[{"start":s,"end":e,"screen_text":f"Sahne {i}","narration":"metin"}
                                                for i,(s,e) in enumerate(zip(starts,ends))]}


def test_v4_storyboard_accepts_shape_and_lyra_v4_pilot():
    from viraltr_scout.goal_scout.render import check_v4_storyboard
    check_v4_storyboard(_v4_content())
    pilot=Path(__file__).resolve().parents[1]/"research"/"goal_scout"/"pilot-v4.json"
    if pilot.exists():
        check_v4_storyboard(load_json(pilot.read_text(encoding="utf-8")))


@pytest.mark.parametrize("make",[_v3_content,_v4_content])
def test_v3_v4_reject_inconsistent_beat_end(make):
    from viraltr_scout.goal_scout.render import check_v3_storyboard, check_v4_storyboard
    c=make(); c["storyboard"][3]["end"]=c["storyboard"][3]["end"]-0.5
    check=check_v3_storyboard if c["duration_seconds"]==33 else check_v4_storyboard
    with pytest.raises(GoalError,match="end"): check(c)


def test_v4_rejects_ball_movement_cut_by_scene_change(monkeypatch):
    from viraltr_scout.goal_scout import render
    monkeypatch.setattr(render,"V4_BALL",((7.0,9.0,(150,920),(500,868)),))   # crosses the 8 s scene change
    with pytest.raises(GoalError,match="cut"): render.check_v4_storyboard(_v4_content())
    monkeypatch.setattr(render,"V4_BALL",((4.5,5.0,(1,1),(2,2)),(5.5,6.0,(3,3),(4,4))))  # teleport
    with pytest.raises(GoalError,match="continuous"): render.check_v4_storyboard(_v4_content())


def test_v4_ball_expression_matches_python_path_and_ends_in_net():
    from viraltr_scout.goal_scout.render import V4_BALL, V4_GOAL_AT, V4_NET, ball_expression, ball_position
    def if_(c,a,b): return a if c else b
    def lt(a,b): return a<b
    for axis in (0,1):
        code=ball_expression(V4_BALL,axis).replace("if(","if_(")
        for k in range(0,341):
            t=k/10
            assert abs(eval(code,{"if_":if_,"lt":lt,"t":t})+24-ball_position(V4_BALL,t)[axis])<1e-3
    assert ball_position(V4_BALL,V4_GOAL_AT)==V4_NET and ball_position(V4_BALL,30)==V4_NET
    assert ball_position(V4_BALL,0)==V4_BALL[0][2]


def test_v4_templates_are_selected_per_goal_and_valid(goal):
    from viraltr_scout.goal_scout.render import (HAMIT_V4, ball_position, check_v4_storyboard, mert_v4_spec,
                                                 v4_spec_for)
    assert v4_spec_for(goal)["net"]==mert_v4_spec()["net"]
    hamit=dict(goal,player="Hamit Altıntop",match_date="2010-09-03",minute="26")
    spec=v4_spec_for(hamit); assert spec is HAMIT_V4
    starts=list(spec["beats"]); ends=starts[1:]+[spec["duration"]]
    content={"duration_seconds":spec["duration"],"storyboard":[{"start":s,"end":e,"screen_text":"x","narration":"y"}
                                                               for s,e in zip(starts,ends)]}
    check_v4_storyboard(content,spec)
    assert ball_position(spec["ball"],spec["goal_at"])==spec["net"]
    pilot=Path(__file__).resolve().parents[1]/"research"/"goal_scout"/"pilot-hamit.json"
    if pilot.exists():
        check_v4_storyboard(load_json(pilot.read_text(encoding="utf-8")),spec)
    with pytest.raises(GoalError,match="template"): v4_spec_for(dict(goal,player="Bilinmeyen Oyuncu"))


@pytest.mark.parametrize("text,expected",[("Hamit... vole! Gol, gol, gol!","Hamit... vole!"),
                                          ("Vuruyor... GOL!","Vuruyor..."),
                                          ("Golcü koşuyor","Golcü koşuyor"),
                                          ("Gol!","Gol!")])
def test_goal_scene_caption_stops_before_goal_call(text,expected):
    from viraltr_scout.goal_scout.render import caption_before_goal_call
    assert caption_before_goal_call(text)==expected


def test_all_v4_templates_hold_goal_call_until_ball_reaches_net(goal):
    from viraltr_scout.goal_scout.render import V4_SPECS
    assert all(factory().get("hold_goal_caption") for factory in V4_SPECS.values())


def _cards_content():
    starts=[0,3,7,12,17,21,24]; ends=starts[1:]+[29]
    return {"duration_seconds":29,"card_label":"ÖZGÜN GRAFİK • Kaynak","storyboard":[
        {"start":s,"end":e,"screen_text":f"Kart {i}","score":"LYON 2-1 LILLE","narration":"metin"} for i,(s,e) in enumerate(zip(starts,ends))]}


def test_cards_storyboard_accepts_shape_and_burak_kit():
    from viraltr_scout.goal_scout.render import check_cards_storyboard
    check_cards_storyboard(_cards_content())
    kit=Path(__file__).resolve().parents[1]/"research"/"goal_scout"/"remix-burak.json"
    if kit.exists():
        check_cards_storyboard(load_json(kit.read_text(encoding="utf-8")))


@pytest.mark.parametrize("change",["gap","late_start","no_score","long_score","no_label","emoji","zero_length"])
def test_cards_storyboard_rejects_bad_input(change):
    from viraltr_scout.goal_scout.render import check_cards_storyboard
    c=_cards_content()
    if change=="gap": c["storyboard"][2]["end"]=11
    elif change=="late_start": c["storyboard"][0]["start"]=1
    elif change=="no_score": del c["storyboard"][1]["score"]
    elif change=="long_score": c["storyboard"][1]["score"]="X"*30
    elif change=="no_label": c["card_label"]=" "
    elif change=="zero_length":
        c["storyboard"][1]["end"]=3; c["storyboard"][2]["start"]=3
    else: c["storyboard"][0]["screen_text"]+=" \U0001F525"
    with pytest.raises(GoalError): check_cards_storyboard(c)


def test_render_cards_refuses_content_for_another_goal(goal,tmp_path):
    from viraltr_scout.goal_scout.render import render_cards
    c=_cards_content(); c["goal_id"]="some-other-goal"
    with pytest.raises(GoalError,match="different goal"):
        render_cards(dict(goal,research_status="verified"),c,managed_root=tmp_path,output=tmp_path/"x.mp4",
                     ffmpeg=Path("ffmpeg"),ffprobe=Path("ffprobe"),run_name="t1")


def test_v4_rejects_goal_reached_outside_goal_scene():
    from viraltr_scout.goal_scout.render import HAMIT_V4, check_v4_storyboard
    spec=dict(HAMIT_V4,goal_at=12.0)
    starts=list(spec["beats"]); ends=starts[1:]+[spec["duration"]]
    content={"duration_seconds":spec["duration"],"storyboard":[{"start":s,"end":e,"screen_text":"x","narration":"y"}
                                                               for s,e in zip(starts,ends)]}
    with pytest.raises(GoalError): check_v4_storyboard(content,spec)


def test_v3_storyboard_allows_math_signs_present_in_font():
    from viraltr_scout.goal_scout.render import check_v3_storyboard
    c=_v3_content(); c["storyboard"][0]["screen_text"]+=" ≈ 20 m ≥ −"
    check_v3_storyboard(c)


def test_v3_scoreline_follows_goal_beat(goal):
    from viraltr_scout.goal_scout.render import v3_scoreline
    assert [v3_scoreline(goal,i) for i in (0,3,4,5,6,7)]==[
        "TÜR 0-0 GÜR","TÜR 0-0 GÜR","TÜR 1-0 GÜR","TÜR 1-0 GÜR","MS  TÜR 3-1 GÜR","MS  TÜR 3-1 GÜR"]


def test_storage_lock_is_exclusive_and_released(tmp_path):
    from viraltr_scout.goal_scout.locking import StorageBusy, file_lock
    lock = tmp_path/"sub"/".storage.lock"
    with file_lock(lock, timeout=1):
        with pytest.raises(StorageBusy):
            with file_lock(lock, timeout=0.05):
                pass
    with file_lock(lock, timeout=0.05):
        pass
    assert lock.stat().st_size == 1


def test_goal_scout_does_not_depend_on_agent_coordination():
    import ast
    root = Path(__file__).resolve().parents[1]/"src"/"viraltr_scout"/"goal_scout"
    for source in root.glob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert "coordination" not in (node.module or ""), source.name


def test_master_audio_chain_limits_after_loudnorm_with_oversampling():
    from viraltr_scout.goal_scout.render import LIMITER_DBFS, TRUE_PEAK_CEILING_DBTP, master_audio_chain
    chain=master_audio_chain(lra=11,duration=32)
    assert chain.index("loudnorm=")<chain.index("alimiter=")
    assert "aresample=192000,alimiter=" in chain and ",aresample=48000," in chain
    assert "level=disabled" in chain and chain.endswith("apad,atrim=0:32")
    # GOAL-013: band-limited before the limiter so AAC's own low-pass cannot re-create overshoot.
    assert chain.index("loudnorm=")<chain.index("lowpass=f=15000")<chain.index("alimiter=")
    assert LIMITER_DBFS<TRUE_PEAK_CEILING_DBTP<=-1.0


def _ffmpeg_binary():
    import os, shutil
    candidate=os.environ.get("VIRALTR_FFMPEG") or shutil.which("ffmpeg")
    return candidate if candidate and Path(candidate).exists() else None


# Inputs measured to make one-pass loudnorm overshoot after AAC (tone bursts: +0.3 dBTP without limiter),
# plus pink-noise bursts like the synthetic crowd (AAC re-raises noise peaks).
HOT_SOURCES=[r"aevalsrc=exprs='if(lt(mod(t\,1.5)\,0.05)\,0.95*sin(2*PI*1000*t)\,0.02*sin(2*PI*300*t))':s=48000:d=6",
             r"anoisesrc=d=6:c=pink:r=48000:a=0.05:seed=3,volume='if(lt(mod(t\,2)\,0.08)\,25\,1)':eval=frame"]


@pytest.mark.skipif(_ffmpeg_binary() is None, reason="ffmpeg not available")
@pytest.mark.parametrize("source",HOT_SOURCES)
def test_master_audio_chain_keeps_aac_true_peak_under_ceiling(tmp_path,source):
    import re, subprocess
    from viraltr_scout.goal_scout.render import TRUE_PEAK_CEILING_DBTP, master_audio_chain
    ffmpeg=_ffmpeg_binary(); out=tmp_path/"loud.m4a"
    subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-f","lavfi","-i",source,
                    "-af",master_audio_chain(lra=11,duration=6),"-c:a","aac","-b:a","128k","-ar","48000",str(out)],
                   check=True,capture_output=True,timeout=120)
    log=subprocess.run([ffmpeg,"-hide_banner","-nostats","-i",str(out),"-af","ebur128=peak=true","-f","null","-"],
                       capture_output=True,text=True,timeout=120).stderr
    peak=float(re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS",log.split("True peak:")[-1])[0])
    assert peak<=TRUE_PEAK_CEILING_DBTP
