#!/bin/bash
# Run it in dify/docker, the folder of Dify's docker-compose.yaml. It makes your Dify trust the Geodesia signature, keeps signature checks on for everybody else, and downloads the plugin.
set -euo pipefail
R=https://github.com/geodesia-ai/geodesia-eos-dify/releases/latest/download K=geodesia_eos.public.pem
[ -f docker-compose.yaml ] && [ -f .env ] || { echo "Run this in dify/docker, where docker-compose.yaml and .env are."; exit 1; }
curl -fsSL "$R/geodesia_eos.difypkg" -o geodesia_eos.difypkg; curl -fsSL "$R/$K" -o "$K"
C=$(docker compose ps -q plugin_daemon); [ -n "$C" ] || { echo "Dify's plugin_daemon is not running: start Dify first."; exit 1; }
docker compose exec -T -u 0 plugin_daemon sh -c "mkdir -p /app/storage/public_keys && cat > /app/storage/public_keys/$K && chmod 644 /app/storage/public_keys/$K" < "$K"
P=/app/storage/public_keys/$K; old=$(sed -n 's/^THIRD_PARTY_SIGNATURE_VERIFICATION_PUBLIC_KEYS=//p' .env | tail -1)
case ",$old," in *",$P,"*) new=$old;; *) new=${old:+$old,}$P;; esac
if [ "$old" != "$new" ] || ! grep -qx 'THIRD_PARTY_SIGNATURE_VERIFICATION_ENABLED=true' .env; then
  cp .env ".env.before-geodesia-eos"; sed -i.tmp -e '/^THIRD_PARTY_SIGNATURE_VERIFICATION_ENABLED=/d' -e '/^THIRD_PARTY_SIGNATURE_VERIFICATION_PUBLIC_KEYS=/d' .env; rm -f .env.tmp
  [ -z "$(tail -c1 .env)" ] || echo >> .env
  printf 'THIRD_PARTY_SIGNATURE_VERIFICATION_ENABLED=true\nTHIRD_PARTY_SIGNATURE_VERIFICATION_PUBLIC_KEYS=%s\n' "$new" >> .env; docker compose up -d --no-deps plugin_daemon
fi
rm -f "$K"; echo; echo "Ready. In Dify: Plugins > Install plugin > Local package file, and choose $PWD/geodesia_eos.difypkg"
