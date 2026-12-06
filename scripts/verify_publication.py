"""Check that the public Pages deployment serves this build's exact edition."""

import os
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def verify(page_url):
    expected_files = {
        name: Path("site", name).read_bytes()
        for name in ("index.html", "data.json", "price-index.json")
    }

    for attempt in range(6):
        failures = []
        for name, expected in expected_files.items():
            # Check the normal homepage endpoint, rather than the /index.html path.
            path = "" if name == "index.html" else name
            query = urlencode({"edition_check": time.time_ns()})
            request = Request(
                f"{page_url.rstrip('/')}/{path}?{query}",
                headers={"Cache-Control": "no-cache"},
            )
            try:
                with urlopen(request, timeout=10) as response:
                    if response.status != 200 or response.read() != expected:
                        failures.append(f"{name} differs from the deployed snapshot")
            except (URLError, TimeoutError) as exc:
                failures.append(f"{name}: {exc}")

        if not failures:
            print("The live homepage, data.json and price-index.json match the deployed snapshot.")
            return

        print(f"Check {attempt + 1}: {'; '.join(failures)}", flush=True)
        if attempt < 5:
            time.sleep(10)

    raise SystemExit("GitHub Pages did not serve the expected edition.")


if __name__ == "__main__":
    verify(os.environ["PAGE_URL"])
