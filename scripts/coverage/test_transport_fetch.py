"""UNIT transport fixtures; all HTTP is mocked and sockets are globally prohibited."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
from common import InvalidEvidence
from github_binding import API, REPOSITORY, PIN_MARKER
from transport_fetch import download_archive, fetch
from unit_transport_fixture import StrictUnitGitHub as UnitGitHub, PREFIX, HEAD


class UnitResponse(io.BytesIO):
    status = 200


class UnitOpener:
    def __init__(self, redirect=None, payload=b"UNIT ZIP bytes"):
        self.redirect = redirect
        self.payload = payload
        self.requests = []
        self.responses = []
    def open(self, request, **kwargs):
        self.requests.append(request)
        if self.redirect:
            response = urllib.error.HTTPError(request.full_url, 302, "Found", {"Location": self.redirect}, io.BytesIO())
            self.responses.append(response)
            raise response
        response = UnitResponse(self.payload)
        self.responses.append(response)
        return response


class ArchiveTransportUnitTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve()

    def test_api_redirect_drops_authorization_on_digest_checked_storage_get(self):
        api = UnitOpener("https://unit.blob.core.windows.net/signed?UNIT=1")
        storage = UnitOpener()
        target = self.root / "UNIT.zip"
        sha = hashlib.sha256(storage.payload).hexdigest()
        with patch("transport_fetch.urllib.request.build_opener", side_effect=[api, storage]):
            download_archive(type("Client", (), {"token": "UNIT fake credential"})(), 50, target, sha)
        self.assertEqual(api.requests[0].get_method(), "GET")
        self.assertEqual(api.requests[0].get_header("Authorization"), "Bearer UNIT fake credential")
        self.assertIsNone(storage.requests[0].get_header("Authorization"))
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), sha)

    def test_untrusted_redirect_and_digest_mismatch_rejected(self):
        for location in ("http://unit.blob.core.windows.net/x", "https://evil.invalid/x", "https://u:p@unit.blob.core.windows.net/x"):
            with self.subTest(location=location), patch("transport_fetch.urllib.request.build_opener",
                 return_value=UnitOpener(location)), self.assertRaises(InvalidEvidence):
                download_archive(type("Client", (), {"token": "UNIT"})(), 50, self.root / "bad.zip", "0" * 64)
        with patch("transport_fetch.urllib.request.build_opener", side_effect=[
             UnitOpener("https://unit.blob.core.windows.net/x"), UnitOpener()]), self.assertRaises(InvalidEvidence):
            download_archive(type("Client", (), {"token": "UNIT"})(), 50, self.root / "mismatch.zip", "0" * 64)

    def test_primary_http_response_is_closed_on_success_or_refusal(self):
        for index, location in enumerate(("https://unit.blob.core.windows.net/signed", "https://evil.invalid/x", None)):
            with self.subTest(location=location):
                api, storage = UnitOpener(location), UnitOpener()
                with patch("transport_fetch.urllib.request.build_opener", side_effect=[api, storage]):
                    if index == 0:
                        download_archive(type("Client", (), {"token": "UNIT"})(), 50,
                                         self.root / "closed.zip", hashlib.sha256(storage.payload).hexdigest())
                    else:
                        with self.assertRaises(InvalidEvidence):
                            download_archive(type("Client", (), {"token": "UNIT"})(), 50,
                                             self.root / "refused.zip", "0" * 64)
                self.addCleanup(api.responses[0].close)
                self.assertTrue(api.responses[0].closed)

    def test_mutated_root_comment_during_fetch_refused_and_no_binding_written(self):
        client = UnitGitHub()
        endpoint = PREFIX + "/issues/comments/8"
        original_get = client.get
        downloaded = []
        def unit_download(client, aid, destination, expected, **kwargs):
            downloaded.append(aid)
            destination.write_bytes(b"UNIT only")
            client.data[endpoint]["body"] += " "
        output = self.root / "tmp/coverage-required/transport/unit"
        with patch("transport_fetch.download_archive", side_effect=unit_download), self.assertRaises(InvalidEvidence):
            fetch(client, 8, HEAD, output, self.root)
        self.assertEqual(len(downloaded), 2)
        self.assertFalse((output / "binding.json").exists())

    def test_comment_changed_between_fetch_and_primary_verifier_refused(self):
        client = UnitGitHub()
        endpoint = PREFIX + "/issues/comments/8"
        original_get = client.get
        reads = 0
        def get(path):
            nonlocal reads
            value = original_get(path)
            if path == endpoint:
                reads += 1
                if reads == 2:
                    value["body"] += " "
            return value
        client.get = get
        output = self.root / "tmp/coverage-required/transport/unit"
        with patch("transport_fetch.download_archive") as download, self.assertRaises(InvalidEvidence):
            fetch(client, 8, HEAD, output, self.root)
        download.assert_not_called()
        self.assertFalse(output.exists())

    def test_download_stream_size_limit_is_enforced_before_writing_overflow(self):
        from dataclasses import replace
        from safe_bundle import Limits
        api=UnitOpener('https://unit.blob.core.windows.net/signed')
        storage=UnitOpener(payload=b'UNIT overflow')
        with patch('transport_fetch.LIMITS',replace(Limits(),archive=3)), \
             patch('transport_fetch.urllib.request.build_opener',side_effect=[api,storage]),self.assertRaises(InvalidEvidence):
            download_archive(type('Client',(),{'token':'UNIT'})(),50,self.root/'oversize.zip','0'*64)
        self.assertLessEqual((self.root/'oversize.zip').stat().st_size,3)
