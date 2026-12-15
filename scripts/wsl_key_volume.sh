#!/bin/bash -p
# Use a trusted root-owned copy in WSL. FD 3 carries input, never argv or env.
set +x
set -euo pipefail
umask 077
ulimit -c 0
if [[ $EUID -ne 0 || $OSTYPE != linux* ]]; then
    echo "Run as root in WSL2 Ubuntu." >&2
    exit 1
fi
exec /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C \
    /usr/bin/python3 -I -B - "$@" 3<&0 <<'PY'
import base64
import ctypes
import fcntl
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import stat
import subprocess
import sys
import uuid

SIZE = 96 * 1024 * 1024
ROOT = Path("/var/lib/sagit-signing")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW


def require(ok, why):
    if not ok:
        raise ValueError(why)


def run(*args, key=b""):
    result = subprocess.run(args, input=key, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    require(result.returncode == 0, f"{args[0]} failed ({result.returncode})")
    return result.stdout.decode().strip()


def absent(path):
    return not os.path.lexists(path)


def owned(path, directory=False):
    info = path.lstat()
    expected = stat.S_IFDIR | 0o700 if directory else stat.S_IFREG | 0o600
    require(info.st_uid == info.st_gid == 0 and info.st_mode == expected
            and (directory or info.st_nlink == 1), f"Unexpected owner, type or mode: {path}")
    return info


def create(path, data):
    # No retries on partial provisioning. Never replace an existing path.
    with os.fdopen(os.open(path, NEW, 0o600), "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def read_input(action):
    with os.fdopen(3, "rb") as pipe:
        require(not pipe.isatty(), "Use a private input pipe")
        def line():
            encoded = pipe.readline(16385).rstrip(b"\r\n")
            require(0 < len(encoded) <= 16384, "Invalid input length")
            raw = base64.b64decode(encoded, validate=True)
            require(base64.b64encode(raw) == encoded, "Expected canonical Base64")
            return encoded, raw

        wrapped = None
        if action == "init":
            wrapped, blob = line()
            # Windows DPAPI version 1 and default provider GUID, in wire order.
            require(blob.startswith(bytes.fromhex("01000000d08c9ddf0115d1118c7a00c04fc297eb"))
                    and len(blob) > 88, "Invalid DPAPI envelope")
        key, raw = line()
        require(len(raw) == 64, "Expected 64 random bytes encoded in Base64")
        return wrapped, key


def verify_mapping(mapper, image, identifier):
    # Only the mapping of our private loop file is ever eligible for mkfs or close.
    block = mapper.stat()
    require(stat.S_ISBLK(block.st_mode), "Invalid mapper node")
    device = block.st_rdev
    node = Path(f"/sys/dev/block/{os.major(device)}:{os.minor(device)}")
    require((node / "dm/name").read_text().strip() == mapper.name
            and (node / "dm/uuid").read_text().strip().startswith(f"CRYPT-LUKS2-{identifier.hex}-"),
            "Wrong LUKS2 mapping")
    slaves = list((node / "slaves").iterdir())
    require(len(slaves) == 1 and re.fullmatch(r"loop[0-9]+", slaves[0].name)
            and (slaves[0] / "loop/backing_file").read_text().strip() == str(image),
            "Mapping is not backed by the expected private file")
    return device


def attach(mapper, mountpoint, home_fd, record, user):
    device = verify_mapping(mapper, record["image"], record["uuid"])
    require(run("blkid", "-p", "-s", "TYPE", "-o", "value", mapper) == "ext4",
            "The volume does not contain ext4")
    # Pin the empty root-owned destination through the mount syscall. Its
    # parent is user-writable, so re-resolving its pathname would be unsafe.
    fd = os.open(mountpoint.name, DIRECTORY, dir_fd=home_fd)
    try:
        info = os.fstat(fd)
        require(info.st_ino == record["mount_ino"] and info.st_uid == 0
                and stat.S_IMODE(info.st_mode) == 0o700 and not os.listdir(fd),
                "Unsafe or occupied mountpoint")
        libc = ctypes.CDLL(None, use_errno=True)
        flags = 2 | 4 | 8  # MS_NOSUID | MS_NODEV | MS_NOEXEC
        require(libc.mount(os.fsencode(mapper), f"/proc/self/fd/{fd}".encode(), b"ext4",
                           ctypes.c_ulong(flags), None) == 0,
                "Mount failed. Inspect the existing mapping before closing it.")
    finally:
        os.close(fd)
    fd = os.open(mountpoint.name, DIRECTORY, dir_fd=home_fd)
    try:
        require(os.fstat(fd).st_dev == device, "Unexpected mounted device")
        os.fchmod(fd, 0o700)
        os.fchown(fd, user.pw_uid, user.pw_gid)
    finally:
        os.close(fd)


def main():
    require(len(sys.argv) in (2, 3) and sys.argv[1] in {"init", "open", "close", "status"},
            "Usage: wsl_key_volume.sh {init|open|close|status} [username]")
    action = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) == 3 else "sagit"
    require(re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name), "Invalid Linux username")
    require(os.geteuid() == 0 and platform.machine() == "x86_64"
            and "microsoft" in platform.release().lower() and "wsl2" in platform.release().lower()
            and platform.freedesktop_os_release()["ID"] == "ubuntu", "Expected WSL2 Ubuntu x64")
    user = pwd.getpwnam(name)
    home = Path(user.pw_dir)
    require(user.pw_name == name and 1000 <= user.pw_uid < 65534 and user.pw_gid > 0
            and home.is_absolute() and home.resolve(strict=True) == home
            and home.stat().st_uid == user.pw_uid and not home.is_relative_to("/mnt"),
            "Expected a regular Linux user with a private home path")
    home_fd = os.open(home, DIRECTORY)
    for path in (home, ROOT.parent):
        require(path.resolve(strict=True) == path and run("findmnt", "-no", "FSTYPE", "-T", path) == "ext4",
                "Expected native ext4 storage")
    data = ROOT / name
    image, envelope, metadata = data / "keys.luks", data / "unlock.dpapi", data / "volume.json"
    mapper = Path("/dev/mapper") / ("sagit-signing-" + name)
    target = home / ".sagit-release-keys"

    if action == "init" and absent(ROOT):
        ROOT.mkdir(mode=0o700)
    if not absent(ROOT):
        owned(ROOT, directory=True)
        lock = os.open(ROOT, DIRECTORY)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if absent(data):
        require(absent(target) and absent(mapper), "Existing key directory or mapping. Refusing adoption.")
        if action == "status":
            return "absent"
        require(action == "init", "No initialized key volume")
        for tool in ("cryptsetup", "losetup", "blkid", "mkfs.ext4", "umount"):
            require(shutil.which(tool), f"Missing {tool}")
        require(run("losetup", "--find") and Path("/dev/mapper/control").exists(),
                "WSL loop or device-mapper support unavailable")
        wrapped, key = read_input(action)
        data.mkdir(mode=0o700)
        owned(data, directory=True)
        os.mkdir(target.name, mode=0o700, dir_fd=home_fd)
        mount_ino = owned(target, directory=True).st_ino
        with os.fdopen(os.open(image, NEW, 0o600), "wb") as stream:
            os.posix_fallocate(stream.fileno(), 0, SIZE)
            os.fsync(stream.fileno())
        info = owned(image)
        require(info.st_size == SIZE, "Wrong blank file size")
        identifier = uuid.uuid4()
        create(envelope, wrapped)
        create(metadata, json.dumps(dict(uid=user.pw_uid, gid=user.pw_gid, home=str(home),
                                        mount_ino=mount_ino, image_ino=info.st_ino,
                                        uuid=str(identifier))).encode())
        # cryptsetup uses a temporary loop for an ordinary file. Never accept
        # a device path, existing container or caller-selected format target.
        run("cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2",
            "--uuid", str(identifier), "--key-file=-", image, key=key)
    else:
        require(action != "init", "Existing volume directory. Initialization cannot be repeated.")

    owned(data, directory=True)
    owned(metadata)
    owned(envelope)
    record = json.loads(metadata.read_bytes())
    info = owned(image)
    require(record["uid"] == user.pw_uid and record["gid"] == user.pw_gid
            and record["home"] == str(home) and info.st_size == SIZE
            and record["image_ino"] == info.st_ino, "Volume identity mismatch")
    record["image"] = image
    record["uuid"] = uuid.UUID(record["uuid"])
    require(run("cryptsetup", "luksUUID", image) == str(record["uuid"]), "Wrong LUKS UUID")
    target_info = target.lstat()
    mapped = not absent(mapper)
    device = verify_mapping(mapper, image, record["uuid"]) if mapped else None
    mounted = device is not None and target_info.st_dev == device
    if mounted:
        require(stat.S_ISDIR(target_info.st_mode) and stat.S_IMODE(target_info.st_mode) == 0o700
                and target_info.st_uid == user.pw_uid and target_info.st_gid == user.pw_gid
                and run("findmnt", "-no", "FSTYPE", "-M", target) == "ext4",
                "Wrong key mount or permissions")
    else:
        require(owned(target, directory=True).st_ino == record["mount_ino"]
                and not os.path.ismount(target) and not any(target.iterdir()),
                "Underlying key directory changed or is occupied")

    if action == "status":
        return "open" if mounted else ("mapped" if mapped else "closed")
    if action == "close":
        if mounted:
            run("umount", "--", target)
            require(owned(target, directory=True).st_ino == record["mount_ino"], "Unexpected mountpoint")
        if mapped:
            verify_mapping(mapper, image, record["uuid"])
            run("cryptsetup", "close", mapper.name)
        return "closed"
    if action == "open":
        _, key = read_input(action)
        if mounted:
            return "open"
        require(not mapped, "Mapping still active. Check status and close it explicitly.")
    else:
        require(not mapped, "Mapping name is already in use")
    run("cryptsetup", "open", "--type", "luks2", "--key-file=-", image, mapper.name, key=key)
    if action == "init":
        verify_mapping(mapper, image, record["uuid"])
        run("mkfs.ext4", "-q", "-m", "0", "-E", "nodiscard", mapper)
    attach(mapper, target, home_fd, record, user)
    return "open"


try:
    print(main())
except (OSError, KeyError, ValueError, TypeError) as error:
    sys.exit(f"Key volume operation stopped. {error}")
PY
