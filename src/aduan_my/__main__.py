"""Allow ``python -m aduan_my`` to run the ingestion CLI."""

from aduan_my.cli import main

raise SystemExit(main())
