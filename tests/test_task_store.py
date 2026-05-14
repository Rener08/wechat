from wechat_downloader.storage.task_store import TaskStore


def test_task_store_create_update_get(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")

    store.create_task(
        "task_1",
        {
            "task_id": "task_1",
            "status": "started",
            "started_at": "2026-04-17T10:00:00Z",
            "account_name": "demo",
        },
    )

    store.update_task(
        "task_1",
        {
            "status": "completed",
            "success_count": 3,
            "failed_count": 1,
        },
    )

    task = store.get_task("task_1")
    assert task is not None
    assert task["status"] == "completed"
    assert task["success_count"] == 3
    assert task["failed_count"] == 1


def test_task_store_recent_tasks(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")

    store.create_task(
        "task_1",
        {
            "task_id": "task_1",
            "started_at": "2026-04-17T10:00:00Z",
            "status": "completed",
        },
    )
    store.create_task(
        "task_2",
        {
            "task_id": "task_2",
            "started_at": "2026-04-17T11:00:00Z",
            "status": "running",
        },
    )
    store.create_task(
        "task_3",
        {"task_id": "task_3", "started_at": "2026-04-17T09:00:00Z", "status": "failed"},
    )

    recent = store.list_recent_tasks(limit=2)
    assert len(recent) == 2
    assert recent[0]["task_id"] == "task_2"
    assert recent[1]["task_id"] == "task_1"
