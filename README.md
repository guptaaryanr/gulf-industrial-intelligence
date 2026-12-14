# Gulf Industrial Intelligence

[Open the briefing](https://guptaaryanr.github.io/gulf-industrial-intelligence/)

GII compiles selected public notices and source records for the six Gulf markets. Review document deadlines, look up companies and assets, expand evidence and bookmark records in your browser. Coverage is partial. Confirm eligibility, amendments and closing times with the buyer. Historical inventories cannot establish current purchasing activity.

GitHub Actions checks the sources at 02:23, 10:23 and 18:23 UTC and after successful tests on the main branch. A failed build leaves the published edition in place. The page shows its check time, missing feeds and data credits. Search and bookmarks stay in the browser.

The site runs without sign-in or a backend. To build it in a fresh Python 3.14 environment, install the dependencies in `requirements-dev.txt`, run `python -m gii.pages site` and verify with `python deploy/check_pages.py site`. The build requires a new output directory. Pages deploys only the checked output when `GII_PAGES_APPROVED` is set to `true`.
