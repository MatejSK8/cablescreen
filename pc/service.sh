#!/bin/sh
# Run ipad-monitor in the background after login: service.sh install [options] | uninstall
# The options are those of `python3 -m ipad_monitor`, e.g. --size 2732x2048
set -eu
dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
units=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
name=ipad-monitor.service

case ${1:-} in
install)
    shift
    # Refuse a typo now rather than let the service fail after every login.
    PYTHONPATH=$dir python3 -c 'import sys; from ipad_monitor.__main__ import _options; _options(sys.argv[1:])' "$@"
    options=${*:+ $*}
    mkdir -p "$units"
    cat > "$units/$name" <<UNIT
[Unit]
Description=CableScreen: iPad as a second monitor over USB

[Service]
Environment="PYTHONPATH=$dir"
ExecStart=$(command -v python3) -u -m ipad_monitor$options
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now "$name"
    echo "The service is running. Status: systemctl --user status $name"
    ;;
uninstall)
    systemctl --user disable --now "$name" || true
    rm -f "$units/$name"
    systemctl --user daemon-reload
    echo "Service removed."
    ;;
*)
    echo "Usage: $0 install [options] | uninstall" >&2
    exit 1
    ;;
esac
