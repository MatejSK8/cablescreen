# Setting up CableScreen: instructions for AI agents

You are setting up this tool for a person: an iPad as a second monitor of their Linux computer over USB.
Read README.md too; it has the details. Do not assume anything about their computer or iPad, check it.

## Rules

- Ask before installing packages, installing the service or changing any configuration file.
- Never ask for the Apple ID password and never type it. The person signs in to the installer themselves.
- Do not change their Hyprland configuration unless they ask. Keep a backup if you do.
- Do not turn on automatic start unless they say they want it. The default is to run it by hand.

## Steps

1. **Check the system:** Linux with Hyprland (`hyprctl version`), AMD or Intel graphics (`lspci`; laptops with an
   NVIDIA card usually have one too, and that is fine).
   If either is missing, say so and stop: it will not work.
2. **Run the check** from the project folder and fix what says FAIL, one thing at a time:
   `PYTHONPATH=pc python3 -m ipad_monitor --check`
3. **Install missing programs** (README section 1; package names differ between distributions). Pencil and
   touch also need `python-evdev` and write access to `/dev/uinput`; ask before adding a udev rule.
4. **Ask which iPad they have** and pick `--size` from the table in README section 4.
5. **The app** (README sections 2 and 3). Use the IPA from the latest release (`gh release download`). Build
   it in a fork only if the person changed the code or prefers that.
   Only the person can do these: connect and unlock the iPad, tap Trust, sign in with their Apple ID in the
   installer, turn on Developer Mode, and open the app.
6. **Try it:** `PYTHONPATH=pc python3 -m ipad_monitor --size WxH`. A monitor named `IPAD` appears
   (`hyprctl monitors`). Ask the person what they see; move it with `--position`, resize with `--scale`.
7. **Ask whether they want automatic start.** If yes: `./pc/service.sh install --size WxH` (same options
   as in step 6). Undo with `./pc/service.sh uninstall`. The iPad shortcut is set up by hand (README
   section 5).

## Verify before you say it works

`--check` shows only OK while the app is open on the iPad, and the person confirms the picture on the iPad.
Tell them what you could not verify.
