import unittest
from unittest.mock import Mock, patch

from app.services.ml_lab_image_storage import (
    ImageValidationError,
    fetch_and_process_image_url,
)


class ImageUrlFetchTests(unittest.TestCase):
    @patch("app.services.ml_lab_image_storage.process_and_store_image")
    @patch("app.services.ml_lab_image_storage.urllib3.HTTPSConnectionPool")
    @patch("app.services.ml_lab_image_storage.socket.getaddrinfo")
    def test_fetch_connects_to_validated_ip_and_preserves_tls_hostname(
        self, getaddrinfo, pool_factory, process_image
    ):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ]
        response = Mock()
        response.status = 200
        response.headers = {
            "Content-Type": "image/jpeg",
            "Content-Length": "4",
        }
        response.stream.return_value = [b"data"]
        pool = pool_factory.return_value
        pool.urlopen.return_value = response
        process_image.return_value = {"width": 224}

        result, filename = fetch_and_process_image_url(
            "https://images.example.com/catalog/phone.jpg?size=large",
            101,
            22,
        )

        self.assertEqual(result, {"width": 224})
        self.assertEqual(filename, "phone.jpg")
        pool_factory.assert_called_once()
        kwargs = pool_factory.call_args.kwargs
        self.assertEqual(kwargs["host"], "93.184.216.34")
        self.assertEqual(kwargs["server_hostname"], "images.example.com")
        self.assertEqual(kwargs["assert_hostname"], "images.example.com")
        self.assertEqual(kwargs["cert_reqs"], "CERT_REQUIRED")
        pool.urlopen.assert_called_once()
        self.assertEqual(pool.urlopen.call_args.args[:2], ("GET", "/catalog/phone.jpg?size=large"))
        self.assertEqual(pool.urlopen.call_args.kwargs["headers"]["Host"], "images.example.com")
        response.release_conn.assert_called_once()
        pool.close.assert_called_once()

    @patch("app.services.ml_lab_image_storage.time.monotonic", side_effect=[0] + [21] * 10)
    @patch("app.services.ml_lab_image_storage.urllib3.HTTPSConnectionPool")
    @patch("app.services.ml_lab_image_storage.socket.getaddrinfo")
    def test_total_download_deadline_rejects_slow_trickling_response(
        self, getaddrinfo, pool_factory, monotonic
    ):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ]
        response = Mock()
        response.status = 200
        response.headers = {"Content-Type": "image/jpeg"}
        response.stream.return_value = [b"first chunk"]
        pool = pool_factory.return_value
        pool.urlopen.return_value = response

        with self.assertRaisesRegex(ImageValidationError, "took too long"):
            fetch_and_process_image_url(
                "https://images.example.com/slow.jpg", 101, 22
            )

        response.release_conn.assert_called_once()
        pool.close.assert_called_once()

    @patch("app.services.ml_lab_image_storage.socket.getaddrinfo")
    def test_private_dns_destination_is_rejected(self, getaddrinfo):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("127.0.0.1", 443))
        ]
        with self.assertRaises(ImageValidationError):
            fetch_and_process_image_url("https://images.example.com/photo.jpg", 101, 22)

    def test_malformed_port_is_a_validation_error(self):
        with self.assertRaises(ImageValidationError):
            fetch_and_process_image_url("https://images.example.com:bad/photo.jpg", 101, 22)


if __name__ == "__main__":
    unittest.main()
