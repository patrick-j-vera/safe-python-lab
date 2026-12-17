#!/usr/bin/env bash
# Creates the three Nexus repositories. Safe to run again. Run on the SERVER VM.
API=http://127.0.0.1:8081/service/rest/v1/repositories

read -rsp "Nexus admin password: " NEXUS_PW; echo

post() { # type, name, json
  local code
  code=$(curl -sS -o /tmp/nexus-reply -w '%{http_code}' -u "admin:$NEXUS_PW" \
         -H 'Content-Type: application/json' -X POST "$API/pypi/$1" -d "$3")
  case "$code" in
    201) echo "CREATED  $2" ;;
    401) echo "FAILED   $2: wrong admin password"; exit 1 ;;
    403) echo "FAILED   $2: not allowed. Was the license accepted?"; exit 1 ;;
    *)   if grep -qiE 'already|used' /tmp/nexus-reply; then echo "EXISTS   $2"
         else echo "FAILED   $2 (code $code):"; cat /tmp/nexus-reply; echo; fi ;;
  esac
}

# Nexus blocks proxy targets on private addresses (SSRF protection). Keep it on,
# and allow only the lab's fake site and the domain controller (LDAP sign-in).
# This replaces any existing allow list, so every allowed host must be listed here.
code=$(curl -sS -o /tmp/nexus-reply -w '%{http_code}' -u "admin:$NEXUS_PW" \
       -H 'Content-Type: application/json' -X PUT "${API%/repositories}/security/ssrf-protection" \
       -d '{"enabled":true,"allowedIPs":[],"allowedDomains":["fake-pypi","dc1.lab.internal"]}')
case "$code" in
  2??) echo "ALLOWED  fake-pypi, dc1.lab.internal" ;;
  401) echo "FAILED   wrong admin password"; exit 1 ;;
  *)   echo "FAILED   allow list (code $code):"; cat /tmp/nexus-reply; echo; exit 1 ;;
esac

post hosted pypi-approved '{"name":"pypi-approved","online":true,
 "storage":{"blobStoreName":"default","strictContentTypeValidation":true,"writePolicy":"allow_once"}}'

post proxy pypi-quarantine '{"name":"pypi-quarantine","online":true,
 "storage":{"blobStoreName":"default","strictContentTypeValidation":true},
 "proxy":{"remoteUrl":"http://fake-pypi:8080","contentMaxAge":1440,"metadataMaxAge":1440},
 "negativeCache":{"enabled":true,"timeToLive":1440},
 "httpClient":{"blocked":false,"autoBlock":true}}'

post group pypi-virtual '{"name":"pypi-virtual","online":true,
 "storage":{"blobStoreName":"default","strictContentTypeValidation":true},
 "group":{"memberNames":["pypi-approved"]}}'

rm -f /tmp/nexus-reply
