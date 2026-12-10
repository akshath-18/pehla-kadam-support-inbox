#!/usr/bin/env bash
# Opens the app in your default browser (macOS / Linux).
cd "$(dirname "$0")"
if command -v open >/dev/null; then open support_inbox.html; else xdg-open support_inbox.html; fi
