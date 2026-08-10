from app.services.workflow_service import collect_workflow_run_artifacts


def test_collect_workflow_run_artifacts_deduplicates_nested_files_and_end_outputs() -> None:
    steps = [
        {
            "nodeId": "file",
            "title": "生成报告",
            "type": "file",
            "outputs": {
                "id": "file_report",
                "name": "report.pdf",
                "mime_type": "application/pdf",
                "size": 2048,
            },
        },
        {
            "nodeId": "end",
            "title": "结果",
            "type": "end",
            "outputs": {
                "summary": {"status": "ok"},
                "files": [{"fileId": "file_report", "name": "report.pdf"}],
            },
        },
    ]

    artifacts = collect_workflow_run_artifacts(steps)

    assert artifacts["files"] == [
        {
            "id": "file_report",
            "name": "report.pdf",
            "mimeType": "application/pdf",
            "size": 2048,
        }
    ]
    assert artifacts["structuredOutputs"] == {
        "结果": {"summary": {"status": "ok"}, "files": [{"fileId": "file_report", "name": "report.pdf"}]}
    }


def test_collect_workflow_run_artifacts_ignores_non_file_ids() -> None:
    assert collect_workflow_run_artifacts([{"type": "end", "outputs": {"id": "customer_1"}}])["files"] == []
