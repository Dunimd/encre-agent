#!/usr/bin/env bash
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

# Official NCBI EDirect bootstrap shared by POSIX and Git Bash (Windows).
# The official installer writes to $HOME/edirect and prompts to edit shell
# profiles; this script answers "n" and wires per-user launchers itself so the
# host can discover every EDirect command without touching profile files.

set -euo pipefail

commands=(
  esearch
  efetch
  elink
  efilter
  einfo
  esummary
  epost
  xtract
  transmute
  rchive
  nquire
)

os_name="$(uname -s)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

curl_bin="$(command -v curl || true)"
if [ -z "$curl_bin" ]; then
  echo "curl is required to download the official NCBI EDirect installer" >&2
  exit 1
fi

installer="$tmp/install-edirect.sh"
url="https://ftp.ncbi.nlm.nih.gov/entrez/entrezdirect/install-edirect.sh"
edir="$HOME/edirect"

if [ -s "$edir/esearch" ] && [ -s "$edir/efetch" ]; then
  echo "EDirect already installed at $edir; refreshing command launchers."
else
  case "$os_name" in
    MINGW*|MSYS*|CYGWIN_NT-*)
      # Git Bash ships curl with Schannel, whose certificate-revocation probe
      # fails on hosts that cannot reach the CA revocation endpoint. Give the
      # official installer a temporary curl shim with IPv4 + no-revoke flags.
      mkdir -p "$tmp/shim"
      printf '#!/bin/sh\nexec "%s" -4 --ssl-no-revoke "$@"\n' "$curl_bin" > "$tmp/shim/curl"
      chmod +x "$tmp/shim/curl"
      install_path="$tmp/shim:$PATH"
      "$curl_bin" -4 --ssl-no-revoke -fsSL "$url" -o "$installer"
      ;;
    *)
      install_path="$PATH"
      "$curl_bin" -fsSL "$url" -o "$installer"
      ;;
  esac

  # Official script installs into $HOME/edirect and ends with one y/N prompt
  # asking to edit shell profiles. Decline; launch wrappers below cover discovery.
  printf 'n\n' | PATH="$install_path" bash "$installer"
fi

if [ ! -f "$edir/esearch" ]; then
  echo "EDirect installation did not produce $edir/esearch" >&2
  exit 1
fi

case "$os_name" in
  MINGW*|MSYS*|CYGWIN_NT-*)
    local_appdata="${LOCALAPPDATA:-}"
    if [ -z "$local_appdata" ]; then
      bin_dir="$HOME/AppData/Local/Programs/edirect/bin"
    else
      local_appdata="$(cygpath -u "$local_appdata" 2>/dev/null || printf '%s' "$local_appdata")"
      bin_dir="$local_appdata/Programs/edirect/bin"
    fi
    mkdir -p "$bin_dir"

    bash_win=""
    for candidate in "/c/Program Files/Git/bin/bash.exe" "/c/Program Files/Git/usr/bin/bash.exe"; do
      if [ -f "$candidate" ]; then
        bash_win="$(cygpath -w "$candidate")"
        break
      fi
    done
    if [ -z "$bash_win" ]; then
      bash_path="$(command -v bash || true)"
      if [ -n "$bash_path" ]; then
        bash_win="$(cygpath -w "$bash_path")"
      fi
    fi
    if [ -z "$bash_win" ]; then
      echo "Git Bash bash.exe could not be located for the EDirect launchers" >&2
      exit 1
    fi

    launch="$bin_dir/launch.sh"
    shim_dir="$bin_dir/curl-shim"
    mkdir -p "$shim_dir"
    escaped_curl="$(printf '%s' "$curl_bin" | sed "s/'/'\\\\''/g")"
    cat > "$shim_dir/curl" <<EOF
#!/bin/bash
curl_bin='$escaped_curl'
args=()
for arg in "\$@"; do
  case "\$arg" in
    --http2|--http2-prior-knowledge|--http3) continue ;;
    *) args+=("\$arg") ;;
  esac
done
exec "\$curl_bin" -4 --ssl-no-revoke "\${args[@]}"
EOF
    chmod +x "$shim_dir/curl"

    escaped_edir="$(printf '%s' "$edir" | sed "s/'/'\\\\''/g")"
    escaped_shim="$(printf '%s' "$shim_dir" | sed "s/'/'\\\\''/g")"
    {
      printf '#!/bin/bash\n'
      printf "EDIRECT_HOME='%s'\n" "$escaped_edir"
      printf "EDIRECT_CURL_SHIM='%s'\n" "$escaped_shim"
      printf 'export EDIRECT_HOME EDIRECT_CURL_SHIM\n'
      printf 'export PATH="$EDIRECT_CURL_SHIM:$EDIRECT_HOME:$PATH"\n'
      printf 'cmd="$1"\n'
      printf 'shift\n'
      printf 'exec "$EDIRECT_HOME/$cmd" "$@"\n'
    } > "$launch"
    chmod +x "$launch"

    for cmd in "${commands[@]}"; do
      printf '@echo off\r\n"%s" "%%~dp0launch.sh" %s %%*\r\n' "$bash_win" "$cmd" > "$bin_dir/$cmd.cmd"
    done
    ;;
  *)
    mkdir -p "$HOME/.local/bin"
    for cmd in "${commands[@]}"; do
      ln -sf "$edir/$cmd" "$HOME/.local/bin/$cmd"
    done
    ;;
esac
