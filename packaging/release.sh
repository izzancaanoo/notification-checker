#!/usr/bin/env bash
# Genera en dist/ los archivos que hay que adjuntar a cada release de GitHub:
#   - notification_checker-X-py3-none-any.whl   (pipx; actualización automática con pipx)
#   - notification_checker-X.tar.gz             (código fuente)
#   - notification-checker-X-1-any.pkg.tar.zst  (Arch; actualización automática con pacman)
#   (el .exe de Windows lo compila y adjunta GitHub Actions al publicar la release)
# La app busca estos archivos por su extensión al actualizarse, así que no les cambies el nombre.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
rm -rf dist build packaging/src packaging/pkg packaging/*.pkg.tar.*
python -m build --no-isolation
(cd packaging && makepkg -f --noconfirm)
mv packaging/*.pkg.tar.zst dist/
rm -rf packaging/src packaging/pkg
ls -lh dist
