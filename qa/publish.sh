#!/usr/bin/env sh
# Stand aus dem privaten Entwicklungs-Repo als einen Commit ins öffentliche Repo übernehmen.
#
#   sh qa/publish.sh "Version 0.2: Kurzbeschreibung"         # zeigt nur, was sich ändert
#   sh qa/publish.sh "Version 0.2: Kurzbeschreibung" --push  # veröffentlicht
#
# Übernommen werden ausschließlich versionierte Dateien des aktuellen Commits (git archive):
# keine Laufzeitordner, Projekte, Bilder, Modelle und keine Entwicklungshistorie.
set -eu

message=${1:?"Bitte eine Commit-Nachricht angeben, z. B. \"Version 0.2: …\""}
push=${2:-}
public_url=${KI_PUBLIC_REPO:-https://github.com/tobijth/ki-unterricht-lokal.git}
identity_name=${KI_PUBLIC_NAME:-Private User}
identity_mail=${KI_PUBLIC_MAIL:-private@example.local}

dev=$(git rev-parse --show-toplevel)
cd "$dev"
if [ -n "$(git status --porcelain)" ]; then
    echo "Das Entwicklungs-Repo hat ungesicherte Änderungen. Erst committen." >&2
    exit 1
fi
revision=$(git rev-parse --short HEAD)

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git clone --quiet --depth 1 "$public_url" "$work/public"
cd "$work/public"
# Alles außer .git ersetzen, damit gelöschte Dateien auch öffentlich verschwinden.
find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
git -C "$dev" archive --format=tar HEAD | tar -xf -
git add -A
if git diff --cached --quiet; then
    echo "Keine Änderungen gegenüber dem öffentlichen Stand."
    exit 0
fi
git diff --cached --stat | tail -n 15
git -c user.name="$identity_name" -c user.email="$identity_mail" commit --quiet \
    -m "$message" -m "Stand des Entwicklungs-Repos: $revision"
if [ "$push" = "--push" ]; then
    git push --quiet origin HEAD:main
    echo "Veröffentlicht: $(git rev-parse --short HEAD) ($message)"
else
    echo "Probelauf – nichts veröffentlicht. Zum Veröffentlichen mit --push wiederholen."
fi
