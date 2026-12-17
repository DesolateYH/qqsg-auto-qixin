from qqsg_qixin.config import AppConfig, load_config, save_config


def test_defaults():
    cfg = AppConfig()
    assert cfg.mode == "leader"
    assert cfg.selection is None
    assert cfg.yellow_threshold == 0.5
    assert cfg.boxed_match_threshold == 0.6
    assert cfg.qixin_match_threshold == 0.8


def test_invalid_mode_falls_back():
    assert AppConfig(mode="bogus").mode == "leader"


def test_save_load_roundtrip(tmp_path):
    cfg = AppConfig(
        mode="boxed_fixed",
        selection=(10, 20, 37, 40),
        poll_interval_ms=120,
        stop_grace_ms=1800,
        click_cooldown_ms=1200,
    )
    path = tmp_path / "config.json"
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded == cfg


def test_missing_or_corrupt_config_returns_defaults(tmp_path):
    missing = tmp_path / "nope.json"
    assert load_config(missing) == AppConfig()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_config(bad) == AppConfig()
