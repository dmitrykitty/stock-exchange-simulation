#!/usr/bin/env bash
# Build slides.pdf and notatki.pdf with Tectonic (XeTeX). TECTONIC: path to the binary (default: tectonic on PATH).
set -euo pipefail
cd "$(dirname "$0")"
"${TECTONIC:-tectonic}" --untrusted slides.tex
if [ -f notatki.tex ]; then "${TECTONIC:-tectonic}" --untrusted notatki.tex; fi
