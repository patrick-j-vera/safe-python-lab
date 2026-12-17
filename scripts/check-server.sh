#!/usr/bin/env bash
# Read-only health check for the SERVER VM. Changes nothing.
# Usage: sudo bash check-server.sh 2    (checks up to guide 2)
#        sudo bash check-server.sh 3    (checks guides 2 and 3)
LEVEL="${1:-3}"
HOME_DIR="$(getent passwd "${SUDO_USER:-$USER}" | cut -d: -f6)"
fails=0

check() { # description, fix, command...
  local what="$1" fix="$2"; shift 2
  if "$@" >/dev/null 2>&1; then echo "PASS  $what"
  else echo "FAIL  $what"; echo "      fix: $fix"; fails=$((fails+1)); fi
}
sh_() { bash -c "$1"; }

echo "--- Guide 2: domain ---"
check "Lab card has 10.10.10.10" "guide 2 step 1" sh_ "ip -4 a | grep -q '10\.10\.10\.10/24'"
check "Name dc1 means 10.10.10.10" "edit /etc/hosts, guide 2 step 2" sh_ "getent hosts dc1 | grep -q '^10\.10\.10\.10 '"
check "Domain controller is running" "sudo systemctl restart samba-ad-dc, then read its log" systemctl is-active --quiet samba-ad-dc
check "Old file server services are off" "guide 2 step 3a" sh_ "! systemctl is-active --quiet smbd && ! systemctl is-active --quiet systemd-resolved"
check "Domain DNS answers for dc1" "guide 2 steps 4 and 5" sh_ "host -t A dc1.lab.internal 127.0.0.1 | grep -q '10\.10\.10\.10'"
check "Internet names resolve" "internet card connected? dns forwarder in smb.conf?" sh_ "getent hosts archive.ubuntu.com"

if [ "$LEVEL" -ge 3 ]; then
  echo "--- Guide 3: repository ---"
  check "Docker is installed and running" "guide 3 step 1" docker info
  for f in compose.yaml .env Caddyfile fake-pypi/simple/lab-good; do
    check "~/lab/$f exists" "guide 3 steps 3 to 5" test -e "$HOME_DIR/lab/$f"
  done
  check "Caddyfile is a file, not a folder" "remove the folder and create the file" test -f "$HOME_DIR/lab/Caddyfile"
  check "Name packages.lab.internal resolves" "guide 3 step 5" sh_ "host packages.lab.internal 127.0.0.1 | grep -q '10\.10\.10\.10'"
  for s in nexus caddy fake-pypi; do
    check "Service $s is running" "guide 3 step 6; docker compose logs $s" \
      sh_ "cd '$HOME_DIR/lab' && docker compose ps --status running --services | grep -qx $s"
  done
fi
echo "--- $fails problem(s) ---"
[ "$fails" -eq 0 ]
