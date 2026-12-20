"""Bounded read-only GitHub transport with redirects refused."""
import re
import urllib.request
from common import require
from github_repository import REPOSITORY, API

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, target):
        return None


class GitHubReadClient:
    def __init__(self, token):
        require(isinstance(token, str) and bool(token), "read-only API credential absent")
        self.token = token

    def jobs_page(self, endpoint, page):
        require(re.fullmatch(r"/repos/" + re.escape(REPOSITORY) + r"/actions/runs/[1-9][0-9]*/attempts/[1-9][0-9]*/jobs", endpoint), "bad attempt jobs endpoint")
        require(type(page) is int and 1 <= page <= 100, "invalid jobs page")
        return self._request(endpoint + "?per_page=100&page=" + str(page))

    def get(self, endpoint):
        prefix = "/repos/" + REPOSITORY
        require(endpoint.startswith(prefix + "/") or endpoint == prefix, "foreign API repository")
        require(not any(c in endpoint for c in ("?", "#", "..", "\\")), "ambiguous API endpoint")
        return self._request(endpoint)

    def _request(self, endpoint):
        request = urllib.request.Request(API + endpoint, headers={
            "Accept": "application/vnd.github+json", "Authorization": "Bearer " + self.token,
            "X-GitHub-Api-Version": "2022-11-28"}, method="GET")
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            require(response.status == 200 and response.url == API + endpoint, "unexpected API response")
            from safe_bundle import unique_json
            body=response.read(16*1024*1024+1)
            require(len(body)<=16*1024*1024,'primary metadata size limit')
            return unique_json(body)
