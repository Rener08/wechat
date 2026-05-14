from wechat_downloader.storage.config_store import ConfigStore


def test_config_store_save_and_load(tmp_path):
    store = ConfigStore(tmp_path / "config.json")

    payload = {
        "last_article_url": "https://example.com/a",
        "only_original": True,
        "min_read_count": 1000,
        "wait_seconds": 2,
        "output_dir": "/tmp/output",
        "downloader_mode": "stub",
        "export_md": True,
        "export_html": False,
        "localize_images": False,
    }

    store.save(payload)
    loaded = store.load()

    assert loaded == payload


def test_config_store_update(tmp_path):
    store = ConfigStore(tmp_path / "config.json")

    store.save(
        {
            "last_article_url": "https://example.com/a",
            "wait_seconds": 1,
        }
    )

    updated = store.update(
        {
            "wait_seconds": 5,
            "export_md": True,
        }
    )

    assert updated["last_article_url"] == "https://example.com/a"
    assert updated["wait_seconds"] == 5
    assert updated["export_md"] is True
