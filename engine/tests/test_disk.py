from voxpop_engine.disk import GB, DiskMonitor, Usage, level_for, read_disk, worst


def fake(free_by_prefix):
    def usage(path):
        for k, v in free_by_prefix.items():
            if path.startswith(k):
                if v is None:
                    raise FileNotFoundError(path)
                return Usage(10**13, 0, int(v * GB))
        raise FileNotFoundError(path)
    return usage


def test_levels():
    assert level_for(60 * GB) == "ok"
    assert level_for(50 * GB) == "ok"
    assert level_for(50 * GB - 1) == "low"
    assert level_for(20 * GB) == "low"
    assert level_for(20 * GB - 1) == "stop"
    assert level_for(5 * GB) == "stop"
    assert level_for(5 * GB - 1) == "floor"
    assert level_for(None) == "ok"
    assert worst("low", "floor", "ok") == "floor"


def test_readings_use_smaller_of_drive_and_ext4():
    u = fake({"/mnt/c": 100, "/home": 30, "/mnt/d": 200})
    r = read_disk("/home/x", "/mnt/d/Lib", "C", usage=u)
    assert (r.wsl_drive_free, r.ext4_free, r.library_free) == (100 * GB, 30 * GB, 200 * GB)
    assert r.working_free == 30 * GB


def test_missing_reading_is_none():
    r = read_disk("/home/x", "/mnt/c/Lib", "c", usage=fake({"/mnt/c": None, "/home": 80}))
    assert r.wsl_drive_free is None and r.working_free == 80 * GB


def test_monitor_levels_admission_and_cache():
    t = [0.0]
    free = {"/mnt/c": 100, "/home": 100}
    mon = DiskMonitor("/home/x", "/mnt/c/Lib", usage=lambda p: fake(free)(p), clock=lambda: t[0])
    assert mon.status().level == "ok"
    free["/mnt/c"] = 10
    assert mon.status().level == "ok"          # cached
    t[0] = 11
    s = mon.status()
    assert s.level == "stop" and not s.admits("generate") and s.admits("nq") and not s.writes_wait
    free["/home"] = 1
    t[0] = 30
    s = mon.status()
    assert s.level == "floor" and s.writes_wait and not s.admits("score")


def test_low_admits_and_estimate():
    mon = DiskMonitor("/h", "/mnt/c/L", usage=fake({"/mnt/c": 40, "/h": 40}), clock=lambda: 0.0)
    s = mon.status()
    assert s.level == "low" and s.admits("generate")
    assert not mon.would_cross_stop(5 * GB) and mon.would_cross_stop(25 * GB)


def test_stop_must_be_below_warn():
    import pytest
    with pytest.raises(ValueError):
        DiskMonitor("/h", "/l", warn_gb=20, stop_gb=20)
