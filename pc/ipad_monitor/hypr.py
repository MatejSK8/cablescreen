"""The virtual monitor. Lua configs take rules through `eval`, hyprlang ones through `keyword`."""
import json
import os
import subprocess

NAME = "IPAD"


def _hyprctl(run, *args):
    try:
        return run(["hyprctl", *args], capture_output=True, text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError as error:
        reason = (error.stderr or error.output or "").strip()
        raise RuntimeError(f"hyprctl {args[0]} failed: {reason}") from error


def use_running_session(env=os.environ, run=subprocess.run) -> None:
    """Point hyprctl and wf-recorder at the newest Hyprland, whatever we were started with."""
    instances = json.loads(_hyprctl(run, "instances", "-j"))
    if not instances:
        raise RuntimeError("Hyprland is not running.")
    newest = max(instances, key=lambda i: i["time"])
    env["HYPRLAND_INSTANCE_SIGNATURE"] = newest["instance"]
    env["WAYLAND_DISPLAY"] = newest["wl_socket"]


def _size(monitor):
    """Width and height in layout pixels, as rotated."""
    width, height = (round(monitor[side] / monitor["scale"]) for side in ("width", "height"))
    return (height, width) if monitor.get("transform", 0) % 2 else (width, height)


def _right_of_laptop(monitors):
    """Same top edge as the laptop screen, so the pointer can cross over, and on top of nothing."""
    laptop = next((m for m in monitors if m["name"].startswith("eDP")), None)
    if not laptop:
        return None
    top, bottom = laptop["y"], laptop["y"] + _size(laptop)[1]
    edge = max(m["x"] + _size(m)[0] for m in monitors
               if m["name"] != NAME and m["y"] < bottom and m["y"] + _size(m)[1] > top)
    return f"{edge}x{top}"


def create(width, height, fps, scale, position, run=subprocess.run) -> str:
    monitors = json.loads(_hyprctl(run, "monitors", "-j"))
    if position == "auto-right":
        position = _right_of_laptop(monitors) or position
    if not any(m["name"] == NAME for m in monitors):
        _hyprctl(run, "output", "create", "headless", NAME)
    try:
        reply = _hyprctl(run, "eval", f'hl.monitor({{output="{NAME}", mode="{width}x{height}@{fps}", '
                                      f'position="{position}", scale={scale}}})')
    except RuntimeError as error:
        reply = str(error)
    if reply != "ok":  # an old style (hyprlang) config has no eval
        old = _hyprctl(run, "keyword", "monitor", f"{NAME},{width}x{height}@{fps},{position},{scale}")
        if old != "ok":
            raise RuntimeError(f"Hyprland rejected the monitor settings: {reply} / {old}")
    return NAME


def map_input(names, run=subprocess.run) -> None:
    """Make the tablet and the touchscreen cover the virtual monitor, not the whole desktop."""
    for name in names:
        rule = f'hl.device({{name="{name}", output="{NAME}"}})'
        try:
            reply = _hyprctl(run, "eval", rule)
        except RuntimeError as error:
            reply = str(error)
        if reply != "ok":  # hyprlang config
            _hyprctl(run, "keyword", f"device[{name}]:output", NAME)


def remove(run=subprocess.run) -> None:
    _hyprctl(run, "output", "remove", NAME)
