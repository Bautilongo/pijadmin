import unittest
from unittest.mock import patch

import app


class ChangeVersionErrorCodeTests(unittest.TestCase):
    def error_code_for(self, exception):
        with patch.object(app, 'stop_server'), patch.object(app.s, 'change_server_version', side_effect=exception):
            response = app.app.test_client().post(
                '/api/servers/change_version', json={'serverName': 'test', 'newVersion': '1.21'}
            )
        return response.get_json()['error']

    def test_provider_failures_get_a_translatable_code(self):
        self.assertEqual(self.error_code_for(Exception('invalid version')), 'invalid_version')
        self.assertEqual(self.error_code_for(Exception('Paper servers unavailable')), 'paper_error')
        self.assertEqual(self.error_code_for(Exception('Mojang servers responded with 418')), 'mojang_error')

    def test_unknown_failure_has_no_code_so_its_detail_is_shown(self):
        self.assertIsNone(self.error_code_for(OSError('disk full')))


if __name__ == '__main__':
    unittest.main()
