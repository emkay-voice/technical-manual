# 11. Images: Emkay and the house on a machine of their own

Two repos build images to write to a card, a stick or a disk:

| Repo | The machine becomes | For |
|---|---|---|
| [emkay-bootable](https://github.com/emkay-voice/emkay-bootable) | an Emkay: screen, microphone, voice | Raspberry Pi 4/5, Mycroft Mark II |
| [emkay-home-bootable](https://github.com/emkay-voice/emkay-home-bootable) | the house: Emkay Home, with no screen of its own | a PC or a VM (Debian 13), Raspberry Pi 4/5 |

They are made on one plan, so what is learnt in one helps the other:

- **Everything is in the image.** Nothing is fetched at the first start, except
  a language's speech the first time it is chosen.
- **Two sides and what is yours.** The system is on the disk twice, and your
  things are on a partition of their own.
- **The whole image is updated at once**, tried, and left again if it doesn't
  come up.

## The disk

| | emkay-bootable, and the house on a Pi (MBR) | The house on a PC (GPT) |
|---|---|---|
| Starts the machine | `p1` boot-a (also `autoboot.txt`), `p2` boot-b | `bios` (GRUB for a BIOS), `esp` (Debian's signed shim and GRUB, `grub.cfg`, `grubenv`) |
| The system | `p3` side A, `p5` side B | `home-a`, `home-b` |
| What is yours | `p6` | `home-data` |

A side is 12 GB. The image holds only side A. Side B and the data partition are
made at the first start, in the rest of the disk. That takes 32 GB; a smaller disk
gets no side B, and so no updates.

On a PC the kernel is in the side itself, and Secure Boot can stay on.

## What is yours, and where it is

| | emkay-bootable | emkay-home-bootable |
|---|---|---|
| The system runs | OpenVoiceOS in a venv, as `emkay`'s user services | ovos-docker's and Emkay Home's containers |
| On the data partition | the changes in `/home/emkay` (an overlay over the image's) | Docker's volumes: pairings, the certificate, the password, settings, speech, music |
| Taken along to a new side | the name, passwords, Wi-Fi, SSH and its keys, the time zone | the same, and what you changed in the house's `.env` |
| Skills you added | installed again after the update (`extras.txt`) | installed again by the house itself ([kept.py](04-emkay-home.md)) |

Packages installed by hand with `apt` don't come along: the side they were on is
written over.

## An update

`emkay-update` in emkay-bootable, `emkay-home-update` in the house. The second one
uses the first, as it is, for fetching, checking and writing; `pins.env` in
emkay-home-bootable names the commit.

1. The newest release's `….update.json` says which build it is, and the checksums
   of `….root.img.xz` and, on a Pi, `….boot.tar.xz`. A `dev` image follows the
   `dev` pre-release.
2. The new system is written to the side that isn't in use. The machine runs
   meanwhile.
3. The house is stopped, and what is yours is copied – not speech, music and Emkay
   itself, which are big and only added to. A new house may change your settings, and
   an old one must be able to read them again. (Only emkay-home-bootable does this.)
4. The machine starts the new side **once**:

   | | Once | For good |
   |---|---|---|
   | Raspberry Pi | `reboot "0 tryboot"` goes to the `[tryboot]` side in `autoboot.txt` | the two are swapped in `autoboot.txt` |
   | PC | `trial=` in GRUB's `grubenv`, crossed out before it is tried | `side=` in `grubenv` |

5. On the new side a service waits until it is really up. For an Emkay: its skills are
   loaded and its panel answers. For the house: its page answers and OpenVoiceOS is
   ready. Then that side is the one.
6. If not, the machine restarts, and that is the old side again. It is the same when
   the new one never gets that far: nothing has said that it should stay. The house
   then gets its copy back.

The log is `/data/emkay/update.log`, in the house `/data/emkay-home/update.log`.

## The button in the house

The house's page runs in a container and can't do anything to the machine. *Updates*
leaves `update-check` or `update-apply` in the volume where the page leaves its other
requests. `emkay-home-update.path` on the machine sees it, and tells how it goes in
`updates.json` beside it (`emkay_home/image.py`). Only someone signed in with the
house's password can ask.

## How they are built and tried

| | emkay-bootable | emkay-home-bootable |
|---|---|---|
| Built | `tools/build.sh mark2\|pi`, on GitHub's Arm machines | `tools/build.sh pc\|pi`, each on its own kind of machine |
| From | Raspberry Pi OS Lite, checked against its checksum | the same, and Debian 13's cloud image |
| Put in by | `chroot/setup.sh`, inside the image, so nothing is emulated | the same |
| What goes in | `pins.env` | `pins.env`: Emkay Home's commit, and the containers of that commit |
| Tried | in a container (systemd-nspawn): bus, skills, panel, screen | the Pi's in a container; the PC's in QEMU, with Secure Boot, a BIOS, from a USB stick – and updated, also with updates that are broken on purpose |

The house's skills are in a container of their own making,
`emkay-home-core`: ovos-docker's `ovos-core` with the house's `skills.list`
installed (`core/` in emkay-home). It is built from `main` and once a night, and the
ordinary install uses it too.

Neither image has a machine-id, SSH keys or a name from the build: each machine makes
its own. SSH is off until it is turned on. A first start sets every service to
Debian's preset, which would turn it on, so both images bring a preset of their own.
