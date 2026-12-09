"""The PC's own CA: kept while it has time left, made again near its end, and no server certificate outlives it."""
from __future__ import annotations

import datetime
import os
import tempfile
import unittest
from unittest import mock

import local_tls


class LocalTlsTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, {"ALFRED_DATA_DIR": tempfile.mkdtemp()})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_ca_is_kept_until_near_its_end(self) -> None:
        _key, first = local_tls.ensure_ca()
        self.assertEqual(local_tls.ensure_ca()[1].serial_number, first.serial_number)
        self.assertLessEqual(first.not_valid_after_utc - first.not_valid_before_utc,
                             local_tls.CA_LIFETIME + datetime.timedelta(minutes=5))
        late = first.not_valid_after_utc - datetime.timedelta(days=10)
        with mock.patch.object(local_tls, "_now", lambda: late):
            renewed = local_tls.ensure_ca()[1]
        self.assertNotEqual(renewed.serial_number, first.serial_number)

    def test_a_server_certificate_follows_a_renewed_ca(self) -> None:
        cert_path, _key_path = local_tls.ensure_server_certificate("192.168.1.20")
        before = cert_path.read_bytes()
        self.assertEqual(local_tls.ensure_server_certificate("192.168.1.20")[0].read_bytes(), before)
        (local_tls.folder() / "ca.crt").unlink()  # a new CA, as after renewal
        after = local_tls.ensure_server_certificate("192.168.1.20")[0].read_bytes()
        self.assertNotEqual(after, before)
        from cryptography import x509
        server = x509.load_pem_x509_certificate(after)
        ca = local_tls.ensure_ca()[1]
        server.verify_directly_issued_by(ca)
        self.assertLessEqual(server.not_valid_after_utc, ca.not_valid_after_utc)


if __name__ == "__main__":
    unittest.main()
