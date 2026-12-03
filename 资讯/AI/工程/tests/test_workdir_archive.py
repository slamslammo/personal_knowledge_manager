"""归档 MANIFEST 的跨周隔离：旧飞书 docx 收据不得串到别周。

背景：feishu.json 是早期 docx 同步的结果文件，被 CLEAN_PRESERVE 保留、clean 不清。
周报改为年度表索引 + bot 通知后已不再写它，若不校验 week/test，归档会把上一期的
document_id 当成本期交付结果（2026-12-03 W48 归档发现的口径污染）。
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

CORE = pathlib.Path(__file__).resolve().parents[1] / "core"
sys.path.insert(0, str(CORE))
import paths  # noqa: E402
import workdir  # noqa: E402

WEEK = "2026-W48"


class ArchiveRunEntry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = pathlib.Path(tmp.name)
        patcher = mock.patch.object(workdir, "WORK_DIR", self.work)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.write(paths.FILES["coord"], {
            "run_id": "run-w48", "week": WEEK, "test": False, "mode": "normal",
            "platform": "workbuddy", "published_commit": "a" * 40,
        })
        self.write(paths.FILES["deployment"], {"mode": "production", "test": False})
        self.write(paths.FILES["week"], {"week": WEEK, "mode": "normal"})
        self.write(paths.FILES["feishu_notify_receipt"], {
            "week": WEEK, "status": "api_accepted", "message_id": "om_w48",
        })

    def write(self, name, obj):
        (self.work / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def test_stale_receipt_from_another_week_is_not_inherited(self):
        self.write(paths.FILES["feishu"], {
            "week": "2026-W46", "test": True, "action": "created",
            "document_id": "doc-old", "title": "[测试] AI 周报 · 2026-W46",
        })
        entry = workdir._run_entry(WEEK)
        self.assertIsNone(entry["feishu_action"])
        self.assertIsNone(entry["feishu_document_id"])

    def test_same_week_test_receipt_is_not_inherited(self):
        self.write(paths.FILES["feishu"], {
            "week": WEEK, "test": True, "action": "created", "document_id": "doc-test",
        })
        entry = workdir._run_entry(WEEK)
        self.assertIsNone(entry["feishu_action"])
        self.assertIsNone(entry["feishu_document_id"])

    def test_matching_production_receipt_is_recorded(self):
        self.write(paths.FILES["feishu"], {
            "week": WEEK, "test": False, "action": "updated", "document_id": "doc-w48",
        })
        entry = workdir._run_entry(WEEK)
        self.assertEqual(entry["feishu_action"], "updated")
        self.assertEqual(entry["feishu_document_id"], "doc-w48")

    def test_missing_receipt_leaves_fields_null(self):
        entry = workdir._run_entry(WEEK)
        self.assertIsNone(entry["feishu_action"])
        self.assertIsNone(entry["feishu_document_id"])

    def test_notify_and_git_fields_are_unaffected(self):
        """feishu 校验只影响两个 docx 字段，通知与 Git 元数据照常记录。"""
        self.write(paths.FILES["feishu"], {
            "week": "2026-W46", "test": True, "action": "created", "document_id": "doc-old",
        })
        entry = workdir._run_entry(WEEK)
        self.assertEqual(entry["notify_message_id"], "om_w48")
        self.assertEqual(entry["git_sha"], "a" * 40)
        self.assertEqual(entry["run_id"], "run-w48")
        self.assertEqual(entry["deployment_mode"], "production")


if __name__ == "__main__":
    unittest.main()
