# CableScreen

**Use an iPad as a second (external) monitor for Linux over a USB cable.** A free, open source
alternative to Sidecar and Duet Display for Hyprland on Wayland, under the MIT license.

> **Disclaimer:** this tool, its code and these instructions were written by an **AI agent** at the request
> of the repository owner. It comes with no support. It has been tried on one computer and one iPad only. Use it **at your own risk**:
> the owner takes no responsibility and gives no warranty, including for damage, data loss or problems with
> your device or account. Read the code before you run it.

The iPad behaves like another monitor of a Linux computer running Hyprland. The picture travels over the
USB cable only: no Wi-Fi is needed, the computer opens no port and nothing is stored.

```
Linux (Hyprland)                                iPad
virtual monitor → H.264 (VAAPI) ── USB ──→  Monitor app, full screen
virtual tablet and touchscreen ←── USB ───  Pencil and fingers
```

**Setting it up with an AI agent?** Point it at this folder and ask it to set CableScreen up. It should
follow [AGENTS.md](AGENTS.md).

**Hyprland only for now.** It does not work on Sway or X11. There is experimental KDE Plasma and GNOME
support on the [`kde` branch](../../tree/kde) that nobody has tried yet; testers are welcome.

**Touch and Apple Pencil work too** (new in 2.0): pressure and tilt, hover, Pencil Pro squeeze as the right
button, and fingers as a touchscreen. This part is new and has had little testing on real hardware.

## Requirements

- Linux with **Hyprland**. Tested on Fedora 43 with Hyprland 0.56 and a Lua config. An old style
  `hyprland.conf` should work too, but nobody has tried it yet.
- **AMD or Intel** graphics with hardware H.264 encoding (VAAPI). An NVIDIA card next to it is fine; NVIDIA as the only graphics is not.
- An **iPad with iPadOS 17 or newer** and a USB data cable.
- A free Apple ID. No paid developer account and no Mac.

## 1. Programs on the computer

Fedora:

```sh
sudo dnf install wf-recorder usbmuxd libimobiledevice-utils python3 python3-evdev git
```

On Fedora, H.264 encoding on AMD needs the driver from [RPM Fusion](https://rpmfusion.org/):
`sudo dnf swap mesa-va-drivers mesa-va-drivers-freeworld`. For Intel install `intel-media-driver`.

Other distributions need the same tools: `wf-recorder`, `usbmuxd`, `idevicepair`, Python 3.10+, and
`python-evdev` for Pencil and touch.

Pencil and touch create virtual input devices, so your user needs write access to `/dev/uinput`. Fedora
desktops usually have it. If the program says it does not, add a udev rule and log in again:

```sh
echo 'KERNEL=="uinput", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-uinput.rules
sudo udevadm control --reload && sudo udevadm trigger /dev/uinput
```

Without it, or without `python-evdev`, the second monitor still works.

Then:

```sh
git clone <URL of this repository or of your fork> cablescreen
cd cablescreen
```

## 2. Get the app (IPA file)

**The easy way:** download `Monitor-unsigned.ipa` from the [latest release](../../releases/latest) and go to
step 3. It was built by GitHub Actions from this source code.

**Or build it yourself,** for example after changing the code. Apple only allows iPad apps to be built on macOS. GitHub does it for free:

1. **Fork** this repository on GitHub.
2. Open the **Actions** tab of your fork and enable workflows.
3. Choose **CI** → **Run workflow**.
4. When it finishes, open the run and download **Monitor-unsigned-ipa** at the bottom.
5. Unzip it. Inside is `Monitor-unsigned.ipa`.

## 3. Install on the iPad without a paid account

The IPA is unsigned. Your own free Apple ID signs it during installation, for example with
[iloader](https://github.com/nab138/iloader):

1. Download iloader (an AppImage on Linux) and run it. If no window opens on Wayland:
   ```sh
   LD_PRELOAD=/usr/lib64/libwayland-client.so.0 ./iloader-linux-amd64.AppImage
   ```
2. Connect the iPad with the cable, unlock it and tap **Trust This Computer**.
3. In iloader sign in with your Apple ID, select the iPad, choose to import your own IPA and pick
   `Monitor-unsigned.ipa`.
4. On the iPad turn on **Settings → Privacy & Security → Developer Mode** (the iPad restarts).
5. If the app will not open: **Settings → General → VPN & Device Management** → your Apple ID → Trust.

You are signing in to a third party program. If you would rather not use your main Apple ID, create a
separate one for this.

### Limits of a free Apple ID

| Limit | What to do |
|---|---|
| The app stops opening after **7 days** | Install the same IPA again, or use SideStore, which renews it on the iPad |
| At most **3 apps installed this way** per iPad (SideStore counts) | Delete one. Its data is deleted with it |
| At most 10 new App IDs per week | Wait |

## 4. Run it

Check first. This changes nothing and tells you what is still missing:

```sh
PYTHONPATH=pc python3 -m ipad_monitor --check
```

1. Open the **Monitor** app on the iPad. It shows "Waiting for the computer…".
2. On the computer, in the project folder:
   ```sh
   PYTHONPATH=pc python3 -m ipad_monitor
   ```
3. A new monitor called `IPAD` appears to the right of the laptop screen. Stop with **Ctrl+C**.

When you unplug the cable, lock the iPad or close the app, the second monitor disappears (its windows
return to the laptop) and it comes back once you reconnect.

| Option | Default | Meaning |
|---|---|---|
| `--size` | `2360x1640` | resolution; set it to match your iPad (see below) |
| `--fps` | `60` | refresh rate |
| `--scale` | `2` | scale; a smaller number means more room and smaller text |
| `--position` | `auto-right` | where the monitor sits, e.g. `0x0` |
| `--device` | detected | VAAPI render node, e.g. `/dev/dri/renderD128` |

The fps counter in the corner hides after 10 seconds.

| iPad | `--size` |
|---|---|
| iPad 9th generation | `2160x1620` |
| iPad 10th generation and A16, iPad Air 10.9" and 11" | `2360x1640` |
| iPad mini 6th generation and newer | `2266x1488` |
| iPad Pro 11" (2018 to 2022) | `2388x1668` |
| iPad Pro 11" (M4 and newer) | `2420x1668` |
| iPad Pro 12.9", iPad Air 13" | `2732x2048` |
| iPad Pro 13" (M4 and newer) | `2752x2064` |

## Drawing with the Pencil

Pressure only shows in apps that support a graphics tablet, such as Xournal++, Krita or Inkscape
(calligraphy tool). The line follows the pen with a small delay, because the picture travels back through
the video stream. While the Pencil is near the screen, fingers are ignored so a resting hand does not click.

## 5. Optional: start automatically

**You do not need this.** By default nothing starts by itself: you run the command from step 4 when you
want the second monitor, and Ctrl+C ends it. If you would rather not keep a terminal open, you can turn
on either or both of the parts below, and remove them again at any time.

**On the computer** you can install it as a user service (no root needed). It then runs in the background
after every login, waits for the iPad and creates the monitor by itself:

```sh
./pc/service.sh install     # turn on; add options, e.g. install --size 2732x2048
./pc/service.sh uninstall   # turn off and remove
journalctl --user -u ipad-monitor -f     # see what it is doing
```

The service runs the program from this folder, so do not move the folder afterwards (or install again).

**On the iPad** you can let a shortcut open the app, because the computer cannot start it:

1. Open **Shortcuts → Automation → +** (new automation).
2. Choose **Charger → Is Connected** and **Run Immediately**.
3. As the action choose **Open App → Monitor**.

The shortcut runs when any charger is connected, not only this computer. The iPad has to be unlocked.
Delete the automation in Shortcuts to turn it off.

## Troubleshooting

- **"No iPad found":** check the cable (it must carry data) and unlock the iPad.
- **"The iPad does not trust this computer":** run `idevicepair pair` and confirm on the iPad.
- **"The Monitor app is not running":** open it and keep it in the foreground.
- **Super + number does not switch to the second monitor:** with `cursor:no_warps = true`, Hyprland does
  not switch to an empty workspace on another monitor. Move there with the mouse.
- **Long delay and `wf-recorder` says "disabling DMA-BUF":** a different graphics card encodes than the
  one drawing the desktop. Try `--device` with the other device in `/dev/dri/`.

## Security

- Data goes over USB only, through `usbmuxd`, to an iPad that trusts this computer.
- The app listens on the loopback interface only, so it cannot be reached from Wi-Fi or any network.
- The stream is not encrypted on top of that; it relies on the cable being under your control.

## Development

```sh
python3 -m pytest pc      # tests of the computer side
```

The app (Swift, XcodeGen) is built and tested by GitHub Actions.

## License

[MIT](LICENSE): free to use, change and share, without any warranty.
The code was written by an AI agent and the repository owner is not responsible for what it does.
