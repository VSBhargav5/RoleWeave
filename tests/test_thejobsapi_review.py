import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from network_io import request_bytes
from roleweave import read_review
from thejobsapi_review import HOST, main, search


JOB = {"country": "US", "title": "Engineer", "organization": "Example",
       "url": "https://example.org/jobs/1", "description_text": "  Python\nrequired. "}


class JobsApiReviewTests(unittest.TestCase):
    @patch("thejobsapi_review.request_bytes")
    @patch("getpass.getpass")
    def test_sample_import(self, prompt, request):
        request.return_value = json.dumps({"jobs": [None, dict(JOB, url="file:///tmp"), JOB]}).encode()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "review.json"
            with patch("sys.argv", ["review", "C++", str(path), "--market", "relocation"]), \
                    patch("builtins.input", side_effect=["y", "1"]):
                main()
            prompt.assert_not_called()
            request.assert_called_once_with(HOST, "/v1/demo/jobs?title=C%2B%2B&limit=10", key=None)
            self.assertEqual(json.loads(path.read_text()), {
                "posting": JOB["description_text"], "market": "relocation", "facts": [], "requirements": []})
            read_review(path)

    @patch("thejobsapi_review.request_bytes")
    @patch("getpass.getpass", return_value="test-secret")
    def test_account_requires_confirmation_and_rejects_echo(self, prompt, request):
        with patch("builtins.input", return_value=""):
            self.assertIsNone(search("Engineer", True))
        prompt.assert_not_called()
        request.assert_not_called()
        request.return_value = json.dumps({"jobs": [dict(JOB, title="test%2Dsecret")]}).encode()
        with patch("builtins.input", return_value="y"), self.assertRaisesRegex(ValueError, "echoed"):
            search("Engineer", True)
        request.assert_called_once_with(
            HOST, "/v1/jobs?title=Engineer&limit=10&country=US&description=text", key="test-secret")

    @patch("http.client.HTTPSConnection")
    def test_demo_cannot_receive_credentials(self, connection):
        with self.assertRaises(ValueError):
            request_bytes(HOST, "/v1/demo/jobs?title=Engineer", key="test-secret")
        with self.assertRaises(ValueError):
            request_bytes(HOST, "/v1/jobs")
        connection.assert_not_called()
