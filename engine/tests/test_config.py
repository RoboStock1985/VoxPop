"""config: version, ports, roots and every refusal (SPEC §1.6, §1.7.1, §4.3, §9.2).

Every test runs on a temporary HOME: the real paths are computed from $HOME, so nothing
here touches the real app home, library, lease directory or model cache.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from voxpop_engine import config
from voxpop_engine.config import ConfigError, default_paths


@pytest.fixture
def fake_home(tmp_path: Path) -> Path:
    h = tmp_path / "hometmp"
    h.mkdir()
    return h


@pytest.fixture
def env(fake_home: Path) -> dict[str, str]:
    return {"HOME": str(fake_home)}


def refused(code: str, **kw):
    with pytest.raises(ConfigError) as ei:
        default_paths(**kw)
    assert ei.value.code == code
    return ei.value


def test_version_and_ports():
    assert config.VERSION == "0.0.1"
    assert config.DEFAULT_PORT == 8680
    assert config.PORT_FALLBACKS == (8681, 8682, 8683, 8684, 8685)
    for p in (8680, 8685, 8690, 8691, 8693, 8694):
        assert config.check_port(p) == p
    for p in (8686, 8687, 8689, 8695, 8696, 8679, 5173, 0):
        with pytest.raises(ConfigError) as ei:
            config.check_port(p)
        assert ei.value.code == "startup"


def test_wsl_to_win():
    assert config.wsl_to_win("/mnt/c/Users/x/a.wav") == "C:\\Users\\x\\a.wav"
    assert config.wsl_to_win("/mnt/d") == "D:\\"
    assert config.wsl_to_win("/home/x") is None
    assert str(config.win_to_wsl("C:\\Users\\x")) == "/mnt/c/Users/x"


def test_real_mode_defaults(env, fake_home):
    p = default_paths(library_root="C:\\Users\\a\\Music\\VoxPop", env=env)
    assert p.app_home == fake_home / ".local/share/voxpop"
    assert p.install_home == p.app_home
    assert p.models_dir == p.app_home / "models"
    assert p.lease_dir == fake_home / ".local/state/gpu-lease"
    assert p.library_root == Path("/mnt/c/Users/a/Music/VoxPop")
    assert p.library_source == "cli" and not p.fake


def test_real_mode_overrides(env, tmp_path):
    env.update(VOXPOP_HOME=str(tmp_path / "inst"), VOXPOP_MODELS=str(tmp_path / "m"))
    p = default_paths(library_root="/mnt/c/Lib", app_home=tmp_path / "app", env=env)
    assert p.install_home == tmp_path / "inst"
    assert p.app_home == tmp_path / "app"
    assert p.models_dir == tmp_path / "m"
    q = default_paths(library_root="/mnt/c/Lib", env=env)
    assert q.app_home == tmp_path / "inst"
    assert q.models_dir == tmp_path / "m"


def test_tilde_expands_against_home(env, fake_home):
    env["VOXPOP_HOME"] = "~/vp"
    p = default_paths(library_root="/mnt/c/Lib", env=env)
    assert p.app_home == fake_home / "vp"


def test_library_precedence(env):
    env["VOXPOP_LIBRARY"] = "C:/Env"
    kw = dict(stored_library="C:/Setting", default_library="C:/Default", env=env)
    p = default_paths(library_root="C:/Cli", **kw)
    assert (p.library_root, p.library_source) == (Path("/mnt/c/Cli"), "cli")
    p = default_paths(**kw)
    assert (p.library_root, p.library_source) == (Path("/mnt/c/Env"), "env")
    del env["VOXPOP_LIBRARY"]
    p = default_paths(**kw)
    assert (p.library_root, p.library_source) == (Path("/mnt/c/Setting"), "setting")
    p = default_paths(default_library="C:\\Default", env=env)
    assert (p.library_root, p.library_source) == (Path("/mnt/c/Default"), "default")


def test_real_no_library_source_is_refused_without_fallback(env):
    err = refused("library", env=env)
    assert "No library folder is set" in err.message


@pytest.mark.parametrize("bad", ["relative/lib", "lib", "/home/x/lib", "/tmp/lib"])
def test_real_library_must_be_absolute_windows_drive(env, bad):
    refused("library", library_root=bad, env=env)


@pytest.mark.parametrize("bad", [
    "C:/Users/a/OneDrive/Music/VoxPop", "C:\\Users\\a\\onedrive - Corp\\x", "/mnt/c/Users/a/OneDrive/Desktop/L"])
def test_real_library_refuses_onedrive(env, bad):
    refused("library", library_root=bad, env=env)


def test_real_refuses_lease_dir_env(env, tmp_path):
    env["VOXPOP_GPU_LEASE_DIR"] = str(tmp_path / "l")
    refused("startup", library_root="C:/L", env=env)
    env["VOXPOP_GPU_LEASE_DIR"] = ""   # set at all
    refused("startup", library_root="C:/L", env=env)


def test_real_refuses_fake_env_vars(env):
    env["VOXPOP_FAKE_GPU"] = "1"
    refused("startup", library_root="C:/L", env=env)


@pytest.mark.parametrize("which", ["home", "app", "models"])
def test_relative_roots_refused(env, which):
    kw = dict(library_root="C:/L", env=env)
    if which == "home":
        env["VOXPOP_HOME"] = "rel/home"
    elif which == "app":
        kw["app_home"] = "rel/app"
    else:
        env["VOXPOP_MODELS"] = "rel/models"
    refused("startup", **kw)


@pytest.mark.parametrize("which", ["home", "app"])
def test_mnt_roots_refused(env, which):
    kw = dict(library_root="C:/L", env=env)
    if which == "home":
        env["VOXPOP_HOME"] = "/mnt/c/vp"
    else:
        kw["app_home"] = "/mnt/c/vp/app"
    refused("startup", **kw)


def test_model_cache_may_lie_under_mnt(env, tmp_path):
    """The owner keeps models on a Windows drive: named directly, or through a link."""
    env["VOXPOP_MODELS"] = "/mnt/e/AI Models/VoxPop/models"
    assert str(default_paths(library_root="C:/L", env=env).models_dir) == "/mnt/e/AI Models/VoxPop/models"
    link = tmp_path / "models-link"
    link.symlink_to("/mnt/e/AI Models/VoxPop/models")
    env["VOXPOP_MODELS"] = str(link)
    assert default_paths(library_root="C:/L", env=env).models_dir == link


def test_mnt_via_symlink_refused(env, tmp_path):
    link = tmp_path / "link"
    link.symlink_to("/mnt")
    refused("startup", library_root="C:/L", app_home=link / "c" / "vp", env=env)


# ---- fake mode (§4.3, §9.2) ----------------------------------------------

def fake_kw(tmp_path, env, **over):
    kw = dict(fake=True, app_home=tmp_path / "home", library_root=tmp_path / "lib", env=env)
    kw.update(over)
    return kw


def test_fake_mode_resolves_throwaway_roots(env, tmp_path):
    p = default_paths(**fake_kw(tmp_path, env))
    assert p.fake and p.library_source == "cli"
    assert p.app_home == tmp_path / "home"
    assert p.lease_dir == tmp_path / "home" / "tmp" / "fake-gpu-lease"
    assert p.models_dir == tmp_path / "home" / "models"
    assert p.library_root == tmp_path / "lib"


def test_fake_accepts_explicit_lease_and_models(env, tmp_path):
    env["VOXPOP_GPU_LEASE_DIR"] = str(tmp_path / "lease")
    env["VOXPOP_MODELS"] = str(tmp_path / "models")
    p = default_paths(**fake_kw(tmp_path, env))
    assert p.lease_dir == tmp_path / "lease" and p.models_dir == tmp_path / "models"


def test_fake_requires_home(env, tmp_path):
    refused("startup", **fake_kw(tmp_path, env, app_home=None))


def test_fake_requires_library_and_ignores_other_sources(env, tmp_path):
    env["VOXPOP_LIBRARY"] = str(tmp_path / "envlib")
    refused("library", **fake_kw(tmp_path, env, library_root=None,
                                 stored_library=str(tmp_path / "s"),
                                 default_library=str(tmp_path / "d")))


def test_fake_relative_library_refused(env, tmp_path):
    refused("library", **fake_kw(tmp_path, env, library_root="rel/lib"))


@pytest.mark.parametrize("lib", ["C:/Users/david/Music/VoxPop", "/mnt/c/Users/anyone/Music/x/y",
                                 "/mnt/d/Users/bob/Music"])
def test_fake_library_refuses_music_folders(env, tmp_path, lib):
    refused("library", **fake_kw(tmp_path, env, library_root=lib))


@pytest.mark.parametrize("sub", ["", "envs/control", "x"])
def test_fake_refuses_real_app_home(env, fake_home, tmp_path, sub):
    real = fake_home / ".local/share/voxpop"
    refused("startup", **fake_kw(tmp_path, env, app_home=real / sub))


def test_fake_refuses_real_home_via_symlink(env, fake_home, tmp_path):
    real = fake_home / ".local/share/voxpop"
    real.mkdir(parents=True)
    link = tmp_path / "sneaky"
    link.symlink_to(real)
    refused("startup", **fake_kw(tmp_path, env, app_home=link))


def test_fake_refuses_real_model_cache(env, fake_home, tmp_path):
    env["VOXPOP_MODELS"] = str(fake_home / ".local/share/voxpop/models")
    refused("startup", **fake_kw(tmp_path, env))
    env["VOXPOP_MODELS"] = str(fake_home / ".local/share/voxpop/models/hf")
    refused("startup", **fake_kw(tmp_path, env))


def test_fake_refuses_real_lease_dir(env, fake_home, tmp_path):
    real = fake_home / ".local/state/gpu-lease"
    env["VOXPOP_GPU_LEASE_DIR"] = str(real)
    refused("startup", **fake_kw(tmp_path, env))


def test_fake_refuses_lease_with_same_lock_inode(env, fake_home, tmp_path):
    real = fake_home / ".local/state/gpu-lease"
    real.mkdir(parents=True)
    (real / "nvidia0.lock").write_text("")
    other = tmp_path / "other"
    other.mkdir()
    (other / "nvidia0.lock").hardlink_to(real / "nvidia0.lock")
    env["VOXPOP_GPU_LEASE_DIR"] = str(other)
    refused("startup", **fake_kw(tmp_path, env))
    # a different lock file is fine
    (other / "nvidia0.lock").unlink()
    (other / "nvidia0.lock").write_text("")
    assert default_paths(**fake_kw(tmp_path, env)).lease_dir == other


def test_fake_refuses_mnt_and_relative_roots(env, tmp_path):
    refused("startup", **fake_kw(tmp_path, env, app_home="/mnt/c/tmp/h"))
    env["VOXPOP_MODELS"] = "rel"
    refused("startup", **fake_kw(tmp_path, env))
    env["VOXPOP_MODELS"] = str(tmp_path / "m")
    env["VOXPOP_GPU_LEASE_DIR"] = "rel/lease"
    refused("startup", **fake_kw(tmp_path, env))


def test_real_lease_is_computed_from_home_not_real_user(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert default_paths(library_root="C:/L", env={"HOME": str(a)}).lease_dir == a / ".local/state/gpu-lease"
    assert default_paths(library_root="C:/L", env={"HOME": str(b)}).app_home == b / ".local/share/voxpop"
