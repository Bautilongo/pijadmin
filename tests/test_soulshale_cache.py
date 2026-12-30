import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Event
from unittest.mock import patch

from util import soulshale


class SoulshaleVersionCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache = patch.object(soulshale, '_versions_cache', None)
        self.cache.start()
        self.addCleanup(self.cache.stop)

    def test_cache_expires_on_next_local_day_and_returns_copies(self):
        with patch.object(soulshale, 'date') as clock, patch.object(
            soulshale, 'get_stables',
            side_effect=[
                {'v0.1.0-beta.1+mc26.4': ''},
                {'v0.1.0-alpha.1+mc26.4.1': ''},
            ],
        ) as releases:
            clock.today.return_value = date(2026, 12, 29)
            versions, channels = soulshale.get_versions()
            versions.clear()
            channels.clear()
            self.assertEqual(soulshale.get_versions(), (['26.4'], {'26.4': 'beta'}))
            self.assertEqual(releases.call_count, 1)

            clock.today.return_value = date(2026, 12, 30)
            self.assertEqual(soulshale.get_versions(), (['26.4.1'], {'26.4.1': 'alpha'}))
            self.assertEqual(releases.call_count, 2)

    def test_failed_refresh_is_retried_and_not_served_as_current(self):
        with patch.object(soulshale, 'date') as clock, patch.object(
            soulshale, 'get_stables',
            side_effect=[{'v0.1.0-beta.1+mc26.4': ''}, RuntimeError('unavailable'),
                         {'v0.1.0-beta.2+mc26.4.1': ''}],
        ) as releases:
            clock.today.return_value = date(2026, 12, 29)
            soulshale.get_versions()
            clock.today.return_value = date(2026, 12, 30)
            with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                soulshale.get_versions()
            self.assertEqual(soulshale.get_versions(), (['26.4.1'], {'26.4.1': 'beta'}))
            self.assertEqual(releases.call_count, 3)

    def test_concurrent_requests_share_fetch(self):
        started = Event()
        finish = Event()

        def fetch():
            started.set()
            if not finish.wait(5):
                raise TimeoutError('test did not release fetch')
            return {'v0.1.0-beta.1+mc26.4': ''}

        with patch.object(soulshale, 'get_stables', side_effect=fetch) as releases:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(soulshale.get_versions)
                self.assertTrue(started.wait(5))
                second = pool.submit(soulshale.get_versions)
                finish.set()
                self.assertEqual(first.result(), second.result())
            self.assertEqual(releases.call_count, 1)


if __name__ == '__main__':
    unittest.main()
