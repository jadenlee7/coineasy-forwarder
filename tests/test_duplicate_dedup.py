"""Unit tests for 24h duplicate-forward deduplication without importing Telethon."""

import ast
import asyncio
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from dedup_guard import DEDUP_TTL_SECONDS, DuplicateForwardGuard

SOURCE_PATH = Path(__file__).resolve().parents[1] / "forwarder.py"
TREE = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))


def extracted_forward_if_new(guard, forward_messages_mock, logger):
    """Compile only _forward_if_new from forwarder.py without Telethon/env."""
    node = next(
        n
        for n in TREE.body
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "_forward_if_new"
    )
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {
        "_dedup_guard": guard,
        "_dedup_lock": asyncio.Lock(),
        "_forward_messages": forward_messages_mock,
        "logger": logger,
    }
    exec(compile(module, str(SOURCE_PATH), "exec"), namespace)
    return namespace["_forward_if_new"]


def msg(msg_id: int, text: str = ""):
    return types.SimpleNamespace(id=msg_id, text=text, media=None)


class DuplicateForwardGuardTests(unittest.IsolatedAsyncioTestCase):
    def test_first_post_forwarded_duplicate_msg_id_within_24h_blocked(self):
        guard = DuplicateForwardGuard()
        t0 = 1_700_000_000.0
        post = [msg(101, "Short note")]

        self.assertIsNone(guard.is_duplicate(post, "babylonBTC", now=t0))
        guard.record(post, "babylonBTC", now=t0)

        reason = guard.is_duplicate(post, "BabylonBTC", now=t0 + 60)
        self.assertEqual(reason, "msg:babylonbtc:101")

    def test_repost_same_text_40_min_later_different_id_blocked(self):
        guard = DuplicateForwardGuard()
        t0 = 1_700_000_000.0
        first = [msg(201, "[babylonBTC]\nBabylon 메인넷 대규모 업데이트 공식 안내입니다!")]
        repost = [msg(205, "  Babylon   메인넷 대규모 업데이트 공식 안내입니다...  ")]

        self.assertIsNone(guard.is_duplicate(first, "babylonBTC", now=t0))
        guard.record(first, "babylonBTC", now=t0)

        reason = guard.is_duplicate(repost, "babylonBTC", now=t0 + 40 * 60)
        self.assertIsNotNone(reason)
        self.assertTrue(reason.startswith("src_txt:babylonbtc:"))

    def test_cross_channel_exact_text_40_plus_chars_within_24h_blocked(self):
        guard = DuplicateForwardGuard()
        t0 = 1_700_000_000.0
        long_text = (
            "CoinEasy ecosystem partner announcement: mainnet upgrade goes live "
            "today at 14:00 KST for all community participants."
        )
        from_a = [msg(301, long_text)]
        from_b = [msg(999, long_text.upper() + "!!!")]

        guard.record(from_a, "YellowKorea_ann", now=t0)
        reason = guard.is_duplicate(from_b, "squid_kor_update", now=t0 + 3600)
        self.assertIsNotNone(reason)
        self.assertTrue(reason.startswith("global_txt:"))

    def test_same_text_allowed_again_after_24h(self):
        guard = DuplicateForwardGuard()
        t0 = 1_700_000_000.0
        post = [msg(401, "Babylon 메인넷 업데이트가 공식 채널에 공개되었습니다. 지금 확인하세요.")]

        guard.record(post, "babylonBTC", now=t0)
        self.assertIsNotNone(
            guard.is_duplicate([msg(402, post[0].text)], "babylonBTC", now=t0 + DEDUP_TTL_SECONDS - 1)
        )
        self.assertIsNone(
            guard.is_duplicate([msg(402, post[0].text)], "babylonBTC", now=t0 + DEDUP_TTL_SECONDS + 1)
        )

    def test_short_caption_under_20_non_ws_chars_different_ids_not_blocked(self):
        guard = DuplicateForwardGuard()
        t0 = 1_700_000_000.0
        first = [msg(501, "공지 사항 확인하세요")]  # 9 non-ws chars
        second = [msg(502, "공지 사항 확인하세요")]

        guard.record(first, "madangfunann", now=t0)
        self.assertIsNone(guard.is_duplicate(second, "madangfunann", now=t0 + 120))

    async def test_failed_forward_does_not_record_and_retry_succeeds(self):
        guard = DuplicateForwardGuard()
        fwd = AsyncMock(side_effect=[RuntimeError("transient error"), None])
        logger = Mock()
        forward_if_new = extracted_forward_if_new(guard, fwd, logger)
        post = [msg(601, "Squid Router 한국 공식 업데이트 공지 안내 텍스트입니다.")]

        with self.assertRaises(RuntimeError):
            await forward_if_new(post, "squid_kor_update")

        self.assertIsNone(guard.is_duplicate(post, "squid_kor_update"))

        sent = await forward_if_new(post, "squid_kor_update")
        self.assertTrue(sent)
        self.assertEqual(fwd.await_count, 2)

        skipped = await forward_if_new(post, "squid_kor_update")
        self.assertFalse(skipped)
        self.assertEqual(fwd.await_count, 2)
        logger.info.assert_called_once()

    def test_state_persists_across_reload(self):
        with tempfile.TemporaryDirectory() as td:
            state_file = Path(td) / "dedup_state.json"
            now = time.time()
            first_guard = DuplicateForwardGuard(state_path=state_file)
            post = [msg(701, "OriginTrail 한국 커뮤니티 공식 공지사항 테스트 문구입니다.")]
            first_guard.record(post, "Origintrailkr", now=now)
            self.assertTrue(state_file.is_file())

            reloaded = DuplicateForwardGuard(state_path=state_file)
            reason = reloaded.is_duplicate(
                [msg(702, post[0].text)], "Origintrailkr", now=now + 30
            )
            self.assertIsNotNone(reason)
            self.assertTrue(reason.startswith("src_txt:origintrailkr:"))


if __name__ == "__main__":
    unittest.main()
