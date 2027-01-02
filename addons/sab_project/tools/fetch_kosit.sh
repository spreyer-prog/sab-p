#!/usr/bin/env bash
# Run before the isolated synthetic test. No invoice or credential is needed.
set -euo pipefail
umask 077
cd "${1:?Existing KoSIT tools directory required}"
jar=validator-1.6.3-standalone.jar
rules=xrechnung-3.0.2-validator-configuration-2026-08-31.zip
get_file() {
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --retry 2 --max-time 120 --output "$2" "$1"
}
get_file "https://github.com/itplr-kosit/validator/releases/download/v1.6.3/$jar" "$jar"
get_file "https://github.com/itplr-kosit/validator-configuration-xrechnung/releases/download/v2026-08-31/$rules" "$rules"
sha256sum --check <<EOF
799e64befca97d4080e03608c80b85dd5a5ecc5f4ae4f35d1116ec2855b9a7c9  $jar
2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8  $rules
EOF
