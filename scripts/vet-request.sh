#!/usr/bin/env bash
# Gather the evidence for one vetting request, then let evaluate.py judge it.
# It never publishes and never signs. A person decides.
# Usage (SERVER VM, tools environment active):  bash ~/safe-python-lab/scripts/vet-request.sh "lab-good==1.0.0"
set -u
SPEC="${1:-}"
[ -n "$SPEC" ] || { echo "Usage: vet-request.sh \"name==version\""; exit 2; }
PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
QUARANTINE="${QUARANTINE:-http://127.0.0.1:8081/repository/pypi-quarantine/simple}"
export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY="${OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY:-/opt/osv}"
for tool in uv pip guarddog osv-scanner; do
  command -v "$tool" >/dev/null || { echo "'$tool' not found. Run: source ~/vet/bin/activate"; exit 2; }
done
[ -f "$HOME/.netrc" ] || { echo "~/.netrc is missing: see guide 4, 'Before you start'."; exit 2; }

# VET_SUFFIX lets the guide-4b tests repeat a request in a fresh folder, e.g. VET_SUFFIX=-broken-scanner
WORK="$HOME/vet-work/$(echo "$SPEC" | tr -cs 'A-Za-z0-9.' '-' | sed 's/-*$//')${VET_SUFFIX:-}"
if [ -e "$WORK" ]; then
  echo "$WORK already exists. Delete it (rm -r) to repeat this request, so old files cannot be mistaken for new ones."
  exit 2
fi
mkdir -p "$WORK/staging" "$WORK/guarddog"
cd "$WORK" || exit 2
echo "$SPEC" > request.in
echo "Work folder: $WORK"

echo "[1/5] Resolving the full list for the laptop (Windows, Python 3.13)"
uv pip compile request.in --python-platform windows --python-version 3.13 \
  --generate-hashes --index-url "$QUARANTINE" -o requirements.txt > resolve.txt 2>&1
echo $? > resolve.exit

if [ "$(cat resolve.exit)" = 0 ]; then
  echo "[2/5] Downloading exactly those files"
  pip download -r requirements.txt --no-deps --require-hashes --only-binary=:all: \
    --platform win_amd64 --python-version 3.13 --index-url "$QUARANTINE" -d staging/ > download.txt 2>&1
  echo $? > download.exit
else
  echo "Resolving failed: read $WORK/resolve.txt. The package will be held."
fi

echo "[3/5] Deny list"
# Not xargs: it reports exit code 123 whenever the command exits 1 to 125, hiding "denied".
mapfile -t PINS < <(grep -oE '^[A-Za-z0-9._-]+==[^ \;]+' requirements.txt 2>/dev/null)
python3 "$PROJECT/vetting/denylist.py" "${PINS[@]}" > denylist.txt 2>&1
echo $? > denylist.exit

echo "[4/5] Known flaws"
osv-scanner scan source --offline -L requirements.txt > osv.txt 2>&1
echo $? > osv.exit

echo "[5/5] Behavior"
for whl in staging/*.whl; do
  [ -e "$whl" ] || break
  guarddog pypi scan "$whl" --output-format=json > "guarddog/$(basename "$whl").json" 2> "guarddog/$(basename "$whl").err"
done

echo
python3 "$PROJECT/vetting/evaluate.py" "$WORK"
code=$?
echo
echo "Evidence is in $WORK. Next, with your decision:"
echo "  cd $WORK && python3 $PROJECT/vetting/make_receipt.py staging/<file>.whl <pass|reject|review|hold> \"reason\""
exit $code
