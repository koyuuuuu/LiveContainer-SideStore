import unittest

from scripts.check_logging import check


class LogTests(unittest.TestCase):
    def test_no_auth_secrets(self):
        for name in ("idmsToken", "sanitizedAppleID", "rawStr", "code", "password", "payload"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(r'debugLog("[SideSign] user input: \(' + name + ')")')

    def test_no_headers(self):
        with self.assertRaises(ValueError):
            check(r'verboseLog("[SideSign] headers: \(allHeaders)")')

    def test_status_is_allowed(self):
        check(r'debugLog("[SideSign] error \(errorCode)")')
