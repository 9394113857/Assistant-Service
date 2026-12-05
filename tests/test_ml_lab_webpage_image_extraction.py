import io
import unittest
from unittest.mock import patch

from app.services.ml_lab_image_storage import (
    ImageValidationError,
    _validated_https_url,
    fetch_and_process_image_url,
)


class WebpageImageExtractionTests(unittest.TestCase):
    @patch("app.services.ml_lab_image_storage.process_and_store_image")
    @patch("app.services.ml_lab_image_storage._fetch_public_https_resource")
    def test_extracts_relative_open_graph_image(self, fetch_resource, process_image):
        page = b'<html><head><meta property="og:image" content="/media/apple.png"></head></html>'
        image = b"valid-image-bytes"
        fetch_resource.side_effect = [
            (page, "text/html", __import__("urllib.parse").parse.urlparse("https://shop.example/products/apple")),
            (image, "image/png", __import__("urllib.parse").parse.urlparse("https://shop.example/media/apple.png")),
        ]
        process_image.return_value = {"width": 224}

        result, filename = fetch_and_process_image_url(
            "https://shop.example/products/apple", 101, 22
        )

        self.assertEqual(result, {"width": 224})
        self.assertEqual(filename, "apple.png")
        self.assertEqual(fetch_resource.call_args_list[1].args[0], "https://shop.example/media/apple.png")
        self.assertEqual(process_image.call_args.args[0].read(), image)

    @patch("app.services.ml_lab_image_storage._fetch_public_https_resource")
    def test_webpage_without_image_returns_actionable_warning(self, fetch_resource):
        fetch_resource.return_value = (
            b"<html><head><title>No image here</title></head></html>",
            "text/html",
            __import__("urllib.parse").parse.urlparse("https://shop.example/page"),
        )
        with self.assertRaisesRegex(ImageValidationError, "No image was detected"):
            fetch_and_process_image_url("https://shop.example/page", 101, 22)

    @patch("app.services.ml_lab_image_storage.socket.getaddrinfo")
    def test_private_extracted_image_host_is_rejected(self, getaddrinfo):
        getaddrinfo.return_value = [(2, 1, 6, "", ("127.0.0.1", 443))]
        with self.assertRaisesRegex(ImageValidationError, "not publicly accessible"):
            _validated_https_url("https://127.0.0.1/private.png")


if __name__ == "__main__":
    unittest.main()
