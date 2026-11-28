"""Configuration helpers.

configs/*.json (committed) hold the locked identities (run IDs, seals, file names, SHA-256) with paths RELATIVE to a
small set of machine-specific roots. The roots live in configs/local_paths.json, which is git-ignored; copy
configs/local_paths.example.json and fill it in (or point the MVD_EVAL_LOCAL_PATHS environment variable at a file).
"""
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(REPO, "configs")


def load_config(name):
    with open(os.path.join(CONFIG_DIR, name), encoding="utf-8") as f:
        return json.load(f)


def load_roots(path=None):
    p = path or os.environ.get("MVD_EVAL_LOCAL_PATHS") or os.path.join(CONFIG_DIR, "local_paths.json")
    if not os.path.exists(p):
        raise SystemExit(f"local paths file not found: {p} (copy configs/local_paths.example.json and fill it in)")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def under(roots, key, rel):
    """roots[key] joined with a '/'-separated relative path; None when the root is not configured."""
    base = roots.get(key)
    if base in (None, "") or rel is None:
        return None
    return os.path.join(base, *rel.split("/"))


def d10a_spec(cfg, roots):
    """the locked level-1 spec (REAL_SPEC of d10a_level1_analysis.py) rebuilt from configs/d10a_level1.json."""
    s = dict(cfg["spec"])
    s["pred_files"] = {m: tuple(v) for m, v in s["pred_files"].items()}
    s["frames_files"] = {m: tuple(v) for m, v in s["frames_files"].items()}
    s["win_prefix"] = roots["d10a_win_prefix"]
    return s


def d10a_argv(cfg, roots):
    """level-1 command-line inputs (the locked program's arguments) from the configs."""
    return ["--run-dir", under(roots, "project11_root", "04_RUNS/" + cfg["inference_run"]),
            "--data-root", roots["d10a_data_root"], "--member-list", roots["d10a_member_list"],
            "--config", under(roots, "project11_root", cfg["config"]),
            "--gate-card", under(roots, "project11_root", cfg["gate_card"])]
