import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "service.sh"


def run(tmp_path, *args):
    log = tmp_path / "systemctl.log"
    fake = tmp_path / "bin" / "systemctl"
    fake.parent.mkdir(exist_ok=True)
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\n')
    fake.chmod(0o755)
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config"),
           "PATH": f"{fake.parent}:{os.environ['PATH']}"}
    subprocess.run(["sh", str(SCRIPT), *args], env=env, check=True, capture_output=True)
    return log.read_text()


def test_install_and_remove(tmp_path):
    unit = tmp_path / "config" / "systemd" / "user" / "ipad-monitor.service"
    calls = run(tmp_path, "install")
    text = unit.read_text()
    assert f'Environment="PYTHONPATH={SCRIPT.parent}"' in text
    assert "-m ipad_monitor" in text and "Restart=on-failure" in text
    assert "--user enable --now ipad-monitor.service" in calls
    calls = run(tmp_path, "uninstall")
    assert "--user disable --now ipad-monitor.service" in calls
    assert not unit.exists()


def test_install_keeps_the_chosen_options(tmp_path):
    run(tmp_path, "install", "--size", "2732x2048", "--scale", "1.5")
    unit = (tmp_path / "config" / "systemd" / "user" / "ipad-monitor.service").read_text()
    assert "-m ipad_monitor --size 2732x2048 --scale 1.5\n" in unit


def test_install_refuses_unknown_options(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        run(tmp_path, "install", "--nonsense")
    assert not (tmp_path / "config" / "systemd" / "user" / "ipad-monitor.service").exists()
