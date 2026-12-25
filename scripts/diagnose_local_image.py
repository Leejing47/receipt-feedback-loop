"""Check the configured Label Studio local-file endpoint for one image."""

from __future__ import annotations

import urllib.error
import urllib.request

from local_label_studio import local_env


def main() -> None:
    settings = local_env()
    url = (f"http://127.0.0.1:{settings['LS_PORT']}/data/local-files/"
           "?d=a_locked_test_review_v1/images/cord_test_0000.png")
    request = urllib.request.Request(url, headers={"Authorization": f"Token {settings['LS_API_TOKEN']}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=10) as response:
            print(response.status, response.headers.get("Content-Type"), len(response.read()))
    except urllib.error.HTTPError as error:
        print(error.code, error.read(1000).decode("utf-8", errors="replace"))


if __name__ == "__main__":
    main()
