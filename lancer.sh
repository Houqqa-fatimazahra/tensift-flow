#!/usr/bin/env sh
# Tensift Flow (Linux, macOS) : mêmes commandes que lancer.py (installer, preparer, verifier, demarrer).
cd "$(dirname "$0")" || exit 1
if [ -x backend/.venv/bin/python ]; then exec backend/.venv/bin/python lancer.py "$@"; fi
for candidate in python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then exec "$candidate" lancer.py "$@"; fi
done
echo "Python 3.10 à 3.12 introuvable." >&2; exit 1
