"""Daisy: /ping plus announcement publishing for the KATS GitHub Pages site."""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import platform
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


def _load_local_env():
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    try:
        with open(env_path, encoding="utf-8") as env_file:
            for line in env_file:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, value)
    except FileNotFoundError:
        pass


_load_local_env()

import yapin


bot = yapin.Bot()

ANNOUNCEMENT_CHANNEL_IDS = {
    value.strip()
    for value in os.getenv("YAPIN_ANNOUNCEMENT_CHANNEL_IDS", "").split(",")
    if value.strip()
}
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "adamprojects26/KATS")
GITHUB_ANNOUNCEMENTS_PATH = os.getenv("GITHUB_ANNOUNCEMENTS_PATH", "announcements.json")
GITHUB_INDEX_PATH = os.getenv("GITHUB_INDEX_PATH", "index.html")
GITHUB_API = "https://api.github.com"
WEBSITE_URL = "https://adamprojects26.github.io/KATS/"
TYPE_CHANNEL_ID = "085a49af-a9b9-4fb5-9651-83dbbb813dd1"
STATUS_CHANNEL_ID = "085a49af-a9b9-4fb5-9651-83dbbb813dd1"
REVIVE_CHANNEL_ID = "085a49af-a9b9-4fb5-9651-83dbbb813dd1"
CAT_MEOW_CHANNEL_ID = "0f8f1029-a1f8-468d-af03-55c40faefc3f"
REVIVE_ROLE_NAME = "Revive Chat"
DAISY_HANDLE = "Daisy_0429"
BAD_WORDS_PATH = os.path.join(os.path.dirname(__file__), "bad_words.json")
YAPIN_SERVER_ID = os.getenv("YAPIN_SERVER_ID", "").strip()
DAISY_RESTART_PASSWORD = os.getenv("DAISY_RESTART_PASSWORD", "").strip()
BAD_WORDS_WARNING = "🚨Mrow! Purr-purr, *hiss!*🚨"
AUTHOR_PROFILES = {
    "3b92b5a9-8291-4715-80e4-26644f610387": ("alonis.", "alonis.png"),
    "1d77db0f-5ffe-4c61-88f8-3b57c48fefb1": ("AdamDev", "adamdev.webp"),
    "94a6fe33-275d-4496-9c8e-82566802bb29": ("JustaKrill", "JustaKrill.png"),
}
_missing_github_token_logged = False
_announcement_queue = queue.Queue(maxsize=1000)
_announcement_startup_sync_complete = threading.Event()
_announcement_startup_sync_lock = threading.Lock()
_announcement_startup_sync_started = False
_MAINTENANCE_MODE = False
_last_cat_reply = {}
_cat_reply_lock = threading.Lock()
_CAT_REPLIES = (
    "meow",
    "mrrp!",
    "nya~",
    "mrow",
    "purrr...",
    "meow meow!",
    "mew?",
    "mrrrow!",
    "prrrt",
    "nyaa!",
)
_DAISY_PING_REPLIES = (
    "Mrow! I'm here! What would you like to chat about?",
    "Meow? Tell me what's on your mind!",
    "Daisy has arrived! Got any fun news?",
    "Purr... I'm listening!",
)
_moderated_message_ids = set()
_BOT_STARTED_AT = time.monotonic()
_AI_MODE_ENABLED = False
_POST_SCHEDULE_LOCK = threading.Lock()
_NEXT_REVIVE_INTERVAL = random.choice((3, 4)) * 3600
_NEXT_REVIVE_POST_AT = _BOT_STARTED_AT + _NEXT_REVIVE_INTERVAL
_NEXT_CAT_POST_AT = _BOT_STARTED_AT + random.randint(6 * 60, 12 * 60)


def _load_bad_words():
    try:
        with open(BAD_WORDS_PATH, encoding="utf-8") as words_file:
            words = json.load(words_file)
    except (OSError, json.JSONDecodeError) as error:
        print(f"[Daisy] Could not load bad_words.json: {error}")
        return []
    if not isinstance(words, list):
        print("[Daisy] bad_words.json must contain a JSON list of words.")
        return []
    return [word.strip() for word in words if isinstance(word, str) and word.strip()]


def _compile_bad_words(words):
    patterns = [re.escape(word).replace(r"\ ", r"\s+") for word in words]
    if not patterns:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)", re.IGNORECASE)


_BAD_WORD_PATTERN = _compile_bad_words(_load_bad_words())


def _delete_warning(channel_id, message_id):
    try:
        bot.delete(channel_id, message_id)
    except Exception as error:
        print(f"[Daisy] Could not delete the moderation warning after 3 seconds: {error}")


def _format_capacity(byte_count):
    if byte_count is None or byte_count <= 0:
        return "Unknown"
    megabytes = byte_count / (1024 ** 2)
    if megabytes < 1024:
        return f"{round(megabytes)} MB"
    return f"{megabytes / 1024:.1f} GB"


def _detect_total_ram():
    physical_bytes = None
    try:
        if os.name == "nt":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                physical_bytes = int(status.ullTotalPhys)
        else:
            physical_bytes = int(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    except (AttributeError, OSError, ValueError):
        pass

    # In containers, report the RAM limit assigned to Daisy rather than host RAM.
    for limit_path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            with open(limit_path, encoding="ascii") as limit_file:
                raw_limit = limit_file.read().strip()
            if raw_limit != "max":
                limit = int(raw_limit)
                if limit > 0 and (physical_bytes is None or limit < physical_bytes):
                    physical_bytes = limit
        except (OSError, ValueError):
            continue
    return physical_bytes


def _detect_cpu_name():
    if os.path.exists("/proc/cpuinfo"):
        try:
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as cpu_file:
                for line in cpu_file:
                    key, separator, value = line.partition(":")
                    if separator and key.strip().casefold() in ("model name", "hardware"):
                        return value.strip()
        except OSError:
            pass
    return platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER") or "Unknown"


def _detect_os_name():
    if platform.system() == "Linux":
        try:
            return platform.freedesktop_os_release().get("PRETTY_NAME") or "Linux"
        except (AttributeError, OSError):
            return "Linux"
    return platform.platform() or platform.system() or "Unknown"


def _detect_system_info():
    system = platform.system() or "Computer"
    machine = "Linux PC" if system == "Linux" else f"{system} PC"
    icon = "🐧" if system == "Linux" else "🖥️"
    try:
        storage_bytes = shutil.disk_usage(os.path.dirname(os.path.abspath(__file__))).total
    except OSError:
        storage_bytes = None
    return (
        f"{icon} Running on a {machine} ({_format_capacity(_detect_total_ram())} RAM, "
        f"{_format_capacity(storage_bytes)} storage, CPU {_detect_cpu_name()}, OS {_detect_os_name()})"
    )


_SYSTEM_INFO = _detect_system_info()


@bot.command("ping", "Daisy says hello")
def ping(msg):
    msg.reply("Pong. Online Here by your best friend")


@bot.command("web", "Get the KATS website link")
def web(msg):
    msg.reply(f"meow meow {WEBSITE_URL} meow")


@bot.command("tickets", "Read the latest KAT ART Beta feedback tickets")
def tickets(msg):
    tickets_data = []
    source = "server"
    local_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tickets.json")
    try:
        with open(local_path, "r", encoding="utf-8") as fh:
            tickets_data = json.load(fh)
    except (OSError, ValueError):
        try:
            repo = urllib.parse.quote(GITHUB_REPOSITORY, safe="/")
            remote = _github_request("GET", f"/repos/{repo}/contents/tickets.json")
            tickets_data = json.loads(base64.b64decode(remote["content"]).decode("utf-8"))
            source = "GitHub"
        except Exception:
            tickets_data = []
    if not isinstance(tickets_data, list) or not tickets_data:
        msg.reply("No KAT ART Beta feedback tickets yet. Send one from the KATS website!")
        return
    latest = tickets_data[-5:][::-1]
    lines = [f"**KAT ART Beta tickets ({source}, {len(tickets_data)} total):**"]
    for t in latest:
        lines.append(
            f"`{t.get('id','?')}` [{t.get('category','General')}] "
            f"{t.get('name','Anonymous')}: {str(t.get('message',''))[:180]}"
        )
    msg.reply("\n".join(lines))


@bot.command("hi", "Say hi to Daisy")
def hi(msg):
    msg.reply("Hi!")


@bot.command("pet", "Give Daisy a pet")
def pet(msg):
    msg.reply("*purrs and leans into your hand* Thank you for the pets! 🐾")


@bot.command("about", "About Daisy")
def about(msg):
    msg.reply(f"👨‍💻 Made by **adamedev**\n{_SYSTEM_INFO}")


@bot.command("daisy", "Ask Daisy's local AI a question")
def daisy_ai(msg):
    if not _AI_MODE_ENABLED:
        msg.reply("Turn AI mode on in Daisy's CMD with /mode on first.")
        return
    user_text = str(msg.get("args") or "").strip()
    if not user_text:
        msg.reply("Add your message after /daisy.")
        return

    channel_id = str(msg.get("channel_id") or "")
    if not channel_id:
        msg.reply("I couldn't find this channel to send my reply.")
        return
    if msg.get("interaction"):
        msg.ack()
    else:
        msg.reply("🐾 Mrow, let me think about that... 🐾")
    threading.Thread(
        target=_generate_and_send_daisy_reply,
        args=(channel_id, user_text),
        daemon=True,
    ).start()


@bot.command("runtime", "See how long Daisy has been running")
def runtime(msg):
    elapsed = max(0, int(time.monotonic() - _BOT_STARTED_AT))
    days, elapsed = divmod(elapsed, 86400)
    hours, elapsed = divmod(elapsed, 3600)
    minutes, seconds = divmod(elapsed, 60)
    parts = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours or days:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes or hours or days:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    parts.append(f"{seconds} second{'s' if seconds != 1 else ''}")
    msg.reply("I've been running for " + ", ".join(parts) + ".")


def _restart_program():
    os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])


@bot.command("restart", "Restart Daisy (password required)")
def restart(msg):
    supplied_password = str(msg.get("args") or "").strip()
    if not DAISY_RESTART_PASSWORD:
        msg.reply("Restart is not configured.")
        return
    if not hmac.compare_digest(supplied_password, DAISY_RESTART_PASSWORD):
        msg.reply("Password incorrect.")
        return

    msg.reply("Restarting Daisy now.")
    timer = threading.Timer(1.5, _restart_program)
    timer.daemon = True
    timer.start()


def _maintenance_notice(msg, label, reason_required=True):
    global _MAINTENANCE_MODE

    arguments = str(msg.get("args") or "").strip()
    supplied_password, separator, reason = arguments.partition(" ")
    reason = reason.strip()
    if not DAISY_RESTART_PASSWORD:
        msg.reply("Maintenance notices are not configured.")
        return
    if not hmac.compare_digest(supplied_password, DAISY_RESTART_PASSWORD):
        msg.reply("Password incorrect.")
        return
    if reason_required and (not separator or not reason):
        msg.reply(f"Add a reason after the password: /{label.casefold()} (password) (reason)")
        return

    reason = reason[:300]
    embed = yapin.Embed().title(label).color("orange")
    if reason:
        embed.description(reason)
    try:
        if str(msg.get("channel_id") or "") == STATUS_CHANNEL_ID:
            msg.reply(embeds=embed)
        else:
            bot.send_embed(STATUS_CHANNEL_ID, embed)
            msg.reply(f"{label} mode {'enabled' if label == 'Maintenance' else 'ended'}.")
    except Exception as error:
        print(f"[Daisy] Could not post the {label.casefold()} notice: {error}")
        msg.reply(f"Could not post the {label.casefold()} notice.")
        return

    _MAINTENANCE_MODE = label == "Maintenance"


@bot.command("maintenance", "Post a maintenance notice (password and reason required)")
def maintenance(msg):
    _maintenance_notice(msg, "Maintenance")


@bot.command("unmaintenance", "Post an unmaintenance notice (password required)")
def unmaintenance(msg):
    _maintenance_notice(msg, "Unmaintenance", reason_required=False)


@bot.command("delete", "Delete a message (password required)")
def delete_message(msg):
    arguments = str(msg.get("args") or "").strip()
    supplied_password, separator, message_id = arguments.partition(" ")
    message_id = message_id.strip()
    if not DAISY_RESTART_PASSWORD:
        msg.reply("Delete is not configured.")
        return
    if not hmac.compare_digest(supplied_password, DAISY_RESTART_PASSWORD):
        msg.reply("Password incorrect.")
        return
    if not separator or not message_id:
        msg.reply("Add the message ID after the password: /delete (password) (msg id)")
        return

    channel_id = str(msg.get("channel_id") or "")
    if not channel_id:
        msg.reply("I couldn't find this channel to delete the message in.")
        return
    try:
        bot.delete(channel_id, message_id)
    except Exception as error:
        print(f"[Daisy] Could not delete message {message_id}: {error}")
        msg.reply(f"Could not delete message {message_id}.")
        return

    author = msg.get("author") or {}
    author_id = str(msg.get("author_id") or author.get("id") or "")
    try:
        bot.dm_send(author_id, f"Deleted message {message_id}.")
    except Exception as error:
        print(f"[Daisy] Could not DM the delete confirmation for message {message_id}: {error}")


@bot.command("clear", "Clear the last N messages (password required)")
def clear_messages(msg):
    arguments = str(msg.get("args") or "").strip()
    supplied_password, separator, count_text = arguments.partition(" ")
    count_text = count_text.strip()
    if not DAISY_RESTART_PASSWORD:
        msg.reply("Clear is not configured.")
        return
    if not hmac.compare_digest(supplied_password, DAISY_RESTART_PASSWORD):
        msg.reply("Password incorrect.")
        return
    if not separator or not count_text.isdigit() or int(count_text) <= 0:
        msg.reply("Add a message count after the password: /clear (password) (msgs nun)")
        return

    count = int(count_text)
    channel_id = str(msg.get("channel_id") or "")
    if not channel_id:
        msg.reply("I couldn't find this channel to clear messages in.")
        return

    try:
        messages = bot.messages_after(channel_id, 0, limit=100) or []
        recent_ids = [
            str(message.get("id") or "")
            for message in sorted(
                messages,
                key=lambda message: str(message.get("created_at") or message.get("timestamp") or ""),
            )[-count:]
            if str(message.get("id") or "")
        ]
        if not recent_ids:
            msg.reply("No messages found to clear in this channel.")
            return
        cleared_ids = []
        for message_id in recent_ids:
            bot.delete(channel_id, message_id)
            cleared_ids.append(message_id)
    except Exception as error:
        print(f"[Daisy] Could not clear messages in {channel_id}: {error}")
        msg.reply("Could not clear messages in this channel.")
        return

    author = msg.get("author") or {}
    author_id = str(msg.get("author_id") or author.get("id") or "")
    try:
        bot.dm_send(author_id, f"Cleared the last {len(cleared_ids)} message(s) from this channel.")
    except Exception as error:
        print(f"[Daisy] Could not DM the clear confirmation: {error}")


def _install_maintenance_command_guards():
    for command_name, command in bot.commands.items():
        if command_name == "unmaintenance":
            continue
        previous_check = command.get("check")

        def maintenance_guard(msg, previous_check=previous_check):
            if _MAINTENANCE_MODE:
                msg.reply("Daisy is in maintenance mode.")
                return False
            if previous_check:
                return previous_check(msg)
            return True

        command["check"] = maintenance_guard


def _format_wait(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def _post_schedule_text():
    now = time.monotonic()
    with _POST_SCHEDULE_LOCK:
        revive_in = _NEXT_REVIVE_POST_AT - now
        meow_in = _NEXT_CAT_POST_AT - now
    return (
        f"Next @{REVIVE_ROLE_NAME} ping: in {_format_wait(revive_in)} "
        f"(channel {REVIVE_CHANNEL_ID}; repeats every 3–4 hours).\n"
        f"Next cat meow: in {_format_wait(meow_in)} "
        f"(channel {CAT_MEOW_CHANNEL_ID}; repeats every 6–12 minutes)."
    )


@bot.command("post", "See when Daisy will next ping Revive Chat and post a cat meow")
def post_schedule(msg):
    msg.reply(_post_schedule_text())


def _github_request(method, path, payload=None):
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise RuntimeError("GITHUB_TOKEN is missing from Daisy/.env")

    url = f"{GITHUB_API}{path}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Daisy-KATS-announcement-sync",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read()
    return json.loads(raw.decode("utf-8")) if raw else {}


def _read_announcements():
    path = urllib.parse.quote(GITHUB_ANNOUNCEMENTS_PATH, safe="/")
    repo = urllib.parse.quote(GITHUB_REPOSITORY, safe="/")
    try:
        remote = _github_request("GET", f"/repos/{repo}/contents/{path}")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return [], None
        raise

    contents = base64.b64decode(remote["content"]).decode("utf-8")
    announcements = json.loads(contents)
    if not isinstance(announcements, list):
        raise ValueError("announcements.json must contain a JSON list")
    return announcements, remote["sha"]


def _save_announcement(announcement):
    repo = urllib.parse.quote(GITHUB_REPOSITORY, safe="/")
    path = urllib.parse.quote(GITHUB_ANNOUNCEMENTS_PATH, safe="/")

    # Retry a few times if two announcement messages arrive close together.
    for _ in range(3):
        announcements, sha = _read_announcements()
        if any(str(item.get("id", "")) == announcement["id"] for item in announcements):
            return False

        updated = [announcement, *announcements]
        encoded = base64.b64encode(
            json.dumps(updated, ensure_ascii=False, indent=2).encode("utf-8")
        ).decode("ascii")
        payload = {
            "message": f"Publish KATS announcement from {announcement['author']}",
            "content": encoded,
        }
        if sha:
            payload["sha"] = sha

        try:
            _github_request("PUT", f"/repos/{repo}/contents/{path}", payload)
            return True
        except urllib.error.HTTPError as error:
            if error.code not in (409, 422):
                raise

    raise RuntimeError("Could not update announcements.json after concurrent updates")


def _replace_announcements(announcements):
    """Replace the website's announcement list in one commit after a history sync."""
    repo = urllib.parse.quote(GITHUB_REPOSITORY, safe="/")
    path = urllib.parse.quote(GITHUB_ANNOUNCEMENTS_PATH, safe="/")
    encoded_content = json.dumps(announcements, ensure_ascii=False, indent=2)

    for _ in range(3):
        current, sha = _read_announcements()
        if current == announcements:
            return False
        payload = {
            "message": "Rebuild KATS announcements from Yapin history",
            "content": base64.b64encode(encoded_content.encode("utf-8")).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        try:
            _github_request("PUT", f"/repos/{repo}/contents/{path}", payload)
            return True
        except urllib.error.HTTPError as error:
            if error.code not in (409, 422):
                raise
    raise RuntimeError("Could not rebuild announcements.json after concurrent updates")


def _announcement_publish_worker():
    while True:
        _announcement_startup_sync_complete.wait()
        announcement = _announcement_queue.get()
        try:
            if _save_announcement(announcement):
                print(f"[Daisy] Published an announcement by {announcement['author']} to GitHub Pages.")
        except Exception as error:
            print(f"[Daisy] Could not publish announcement: {error}")
        finally:
            _announcement_queue.task_done()


def _update_server_count(count):
    count = int(count)
    if count < 0:
        raise ValueError("member_count cannot be negative")
    repo = urllib.parse.quote(GITHUB_REPOSITORY, safe="/")
    path = urllib.parse.quote(GITHUB_INDEX_PATH, safe="/")
    for _ in range(3):
        remote = _github_request("GET", f"/repos/{repo}/contents/{path}")
        html = base64.b64decode(remote["content"]).decode("utf-8")
        updated, replacements = re.subn(
            r"(peopleInServer\s*:\s*)\d+", rf"\g<1>{count}", html, count=1
        )
        if replacements != 1:
            raise ValueError("Could not find peopleInServer in index.html")
        if updated == html:
            return
        payload = {
            "message": f"Update KATS server member count to {count}",
            "content": base64.b64encode(updated.encode("utf-8")).decode("ascii"),
            "sha": remote["sha"],
        }
        try:
            _github_request("PUT", f"/repos/{repo}/contents/{path}", payload)
            return
        except urllib.error.HTTPError as error:
            if error.code not in (409, 422):
                raise
    raise RuntimeError("Could not update the server count after concurrent edits")


def _message_announcement(msg):
    author = msg.get("author") or {}
    if not isinstance(author, dict):
        author = {}

    author_id = str(msg.get("author_id") or author.get("id") or "")
    fallback_author_name = str(
        author.get("display_name")
        or author.get("global_name")
        or author.get("username")
        or msg.get("username")
        or author_id
        or "KATS member"
    )
    images = []

    for attachment in msg.get("attachments") or []:
        if not isinstance(attachment, dict):
            continue
        url = attachment.get("url") or attachment.get("proxy_url")
        content_type = str(attachment.get("content_type") or "").lower()
        if url and (content_type.startswith("image/") or str(url).lower().split("?")[0].endswith((".png", ".jpg", ".jpeg", ".gif", ".webp"))):
            images.append(str(url))

    for embed in msg.get("embeds") or []:
        if not isinstance(embed, dict):
            continue
        image = embed.get("image") or {}
        if isinstance(image, dict) and image.get("url"):
            images.append(str(image["url"]))

    content = str(msg.get("content") or "").strip()
    if not content and not images:
        return None

    message_id = str(msg.get("id") or "")
    if not message_id:
        stable_data = json.dumps([author_id, content, images], ensure_ascii=False)
        message_id = hashlib.sha256(stable_data.encode("utf-8")).hexdigest()

    created_at = msg.get("created_at") or msg.get("timestamp")
    if not created_at:
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    mapped_name, mapped_avatar = AUTHOR_PROFILES.get(author_id, ("", ""))
    author_name = mapped_name or fallback_author_name
    avatar = mapped_avatar or author.get("avatar_url") or author.get("avatar") or msg.get("avatar_url") or ""
    return {
        "id": message_id,
        "title": "Announcement",
        "author": author_name,
        "author_id": author_id,
        "avatar": str(avatar),
        "content": content,
        "images": list(dict.fromkeys(images)),
        "created_at": str(created_at),
        "source": "yapin",
    }


def _sync_recent_announcements():
    """Rebuild the website's announcement list from the configured channel histories."""
    if not ANNOUNCEMENT_CHANNEL_IDS:
        _announcement_startup_sync_complete.set()
        return

    try:
        announcements_by_id = {}
        failed_channels = []
        for channel_id in sorted(ANNOUNCEMENT_CHANNEL_IDS):
            cursor = 0
            previous_cursor = None
            try:
                for _ in range(1000):
                    messages = bot.messages_after(channel_id, cursor, limit=100)
                    if not messages:
                        break
                    for msg in messages:
                        author = msg.get("author") or {}
                        if isinstance(author, dict) and (author.get("bot") or author.get("is_bot")):
                            continue
                        announcement = _message_announcement(msg)
                        if announcement:
                            announcements_by_id[announcement["id"]] = announcement

                    latest_timestamp = messages[-1].get("created_at") or messages[-1].get("timestamp")
                    if not latest_timestamp or latest_timestamp == previous_cursor:
                        break
                    previous_cursor = latest_timestamp
                    cursor = latest_timestamp
                    if len(messages) < 100:
                        break
            except Exception as error:
                failed_channels.append((channel_id, error))

        if failed_channels:
            details = "; ".join(f"{channel_id}: {error}" for channel_id, error in failed_channels)
            print(f"[Daisy] Announcement history sync incomplete; website data was left unchanged. {details}")
            return

        rebuilt = sorted(
            announcements_by_id.values(),
            key=lambda item: (item.get("created_at", ""), item.get("id", "")),
            reverse=True,
        )
        changed = _replace_announcements(rebuilt)
        action = "Rebuilt" if changed else "Checked"
        print(f"[Daisy] {action} the website announcement list with {len(rebuilt)} Yapin post(s).")
    except Exception as error:
        print(f"[Daisy] Could not rebuild the website announcement list at startup: {error}")
    finally:
        _announcement_startup_sync_complete.set()


@bot.on("ready")
def sync_announcements_on_ready(_bot_user):
    global _announcement_startup_sync_started
    with _announcement_startup_sync_lock:
        if _announcement_startup_sync_started:
            return
        _announcement_startup_sync_started = True
    threading.Thread(target=_sync_recent_announcements, daemon=True).start()


@bot.on("message")
def publish_announcement(msg):
    global _missing_github_token_logged

    author = msg.get("author") or {}
    if isinstance(author, dict) and (author.get("bot") or author.get("is_bot")):
        return
    if _moderate_message(msg):
        return

    if str(msg.get("channel_id") or "") not in ANNOUNCEMENT_CHANNEL_IDS:
        return

    announcement = _message_announcement(msg)
    if not announcement:
        return

    if not os.getenv("GITHUB_TOKEN", "").strip():
        if not _missing_github_token_logged:
            print("[Daisy] Add a GitHub fine-grained token with Contents write access to Daisy/.env as GITHUB_TOKEN.")
            _missing_github_token_logged = True
        return

    try:
        _announcement_queue.put_nowait(announcement)
    except queue.Full:
        print("[Daisy] Announcement queue is full; this post was not sent to GitHub.")


def _is_daisy_ping(msg, content):
    if re.search(rf"(?<!\w)@{re.escape(DAISY_HANDLE)}(?!\w)", content, re.IGNORECASE):
        return True
    if msg.get("mentions_bot") or msg.get("bot_mentioned") or msg.get("mentioned_bot"):
        return True
    mentions = msg.get("mentions") or msg.get("mentioned_users") or []
    if isinstance(mentions, dict):
        mentions = [mentions]
    for mention in mentions:
        if isinstance(mention, str):
            if mention.strip().lstrip("@").casefold() == DAISY_HANDLE.casefold():
                return True
            continue
        if isinstance(mention, dict):
            if any(
                str(mention.get(key) or "").strip().lstrip("@").casefold() == DAISY_HANDLE.casefold()
                for key in ("username", "display_name", "name")
            ):
                return True
    return False


@bot.on("message")
def daisy_chat(msg):
    author = msg.get("author") or {}
    if not isinstance(author, dict):
        author = {}
    if author.get("bot") or author.get("is_bot") or msg.get("is_bot"):
        return

    content = str(msg.get("content") or "").strip()
    if not content or content.startswith(("/", "!")):
        return
    if _moderate_message(msg):
        return

    user_id = str(msg.get("author_id") or author.get("id") or "")
    if not user_id:
        return
    is_ping = _is_daisy_ping(msg, content)

    lowered = content.casefold()
    normalized = re.sub(r"[^\w\s]", "", lowered).strip()
    if "daisy i need you off for a bit to update you" in normalized:
        response = ":("
    elif "daisy be quiet" in lowered:
        response = ":("
    elif re.search(r"\bawhh+\b", lowered):
        response = ":)"
    elif "who is a good girl" in lowered:
        response = "meow! meow!"
    elif any(letter.isalpha() for letter in content) and content.upper() == content:
        response = "MEOW!"
    elif "meow" in lowered:
        response = "meow"
    elif re.search(r"\bdaisy\b", content, re.IGNORECASE):
        response = "meow?"
    elif is_ping:
        response = (
            f"{random.choice(_CAT_REPLIES)} {random.choice(_DAISY_PING_REPLIES)}\n\n"
            f"{_post_schedule_text()}"
        )
    else:
        return

    now = time.monotonic()
    with _cat_reply_lock:
        if now < _last_cat_reply.get(user_id, 0):
            return
        _last_cat_reply[user_id] = now + random.uniform(15, 30)

    try:
        msg.reply(response)
    except Exception as error:
        print(f"[Daisy] Could not reply to chat message: {error}")


def _moderate_message(msg):
    if not _BAD_WORD_PATTERN:
        return False
    content = str(msg.get("content") or "")
    if not _BAD_WORD_PATTERN.search(content):
        return False

    message_id = str(msg.get("id") or "")
    channel_id = str(msg.get("channel_id") or "")
    if not message_id or not channel_id:
        return True
    with _cat_reply_lock:
        if message_id in _moderated_message_ids:
            return True
        _moderated_message_ids.add(message_id)

    try:
        bot.delete(channel_id, message_id)
    except Exception as error:
        print(f"[Daisy] Could not delete a message matching bad_words.json: {error}")
    try:
        warning = bot.send(channel_id, BAD_WORDS_WARNING)
        warning_id = str(warning.get("id") or "")
        if warning_id:
            timer = threading.Timer(3, _delete_warning, args=(channel_id, warning_id))
            timer.daemon = True
            timer.start()
    except Exception as error:
        print(f"[Daisy] Could not send the moderation warning: {error}")
    return True


def _update_count_from_event(event):
    if not isinstance(event, dict):
        return
    count = event.get("member_count")
    if count is None:
        return
    try:
        _update_server_count(count)
        print(f"[Daisy] Updated the website server count to {int(count)}.")
    except Exception as error:
        print(f"[Daisy] Could not update the website server count: {error}")


@bot.on("member_join")
def member_joined(event):
    _update_count_from_event(event)


@bot.on("member_leave")
def member_left(event):
    _update_count_from_event(event)


def _find_server_id():
    if YAPIN_SERVER_ID:
        return YAPIN_SERVER_ID
    servers = bot.servers()
    known_channels = set(ANNOUNCEMENT_CHANNEL_IDS) | {TYPE_CHANNEL_ID}
    for server in servers:
        server_id = str(server.get("id") or "")
        if server_id and any(str(channel.get("id") or "") in known_channels for channel in bot.channels(server_id)):
            return server_id
    if len(servers) == 1:
        return str(servers[0].get("id") or "") or None
    return None


def _refresh_server_count_now():
    server_id = _find_server_id()
    if not server_id:
        raise RuntimeError("Could not identify the KATS server")
    counts = bot.member_counts(server_id)
    count = counts.get("member_count")
    if count is None:
        raise RuntimeError("Yapin did not return a member count")
    _update_server_count(count)
    return int(count)


def _refresh_server_count_every_minute():
    server_id = None
    while True:
        time.sleep(60)
        try:
            count = _refresh_server_count_now()
            print(f"[Daisy] Refreshed the website server count: {count}.")
        except Exception as error:
            print(f"[Daisy] Could not refresh the website server count: {error}")


def _find_revive_role_id():
    channel = bot.channel(REVIVE_CHANNEL_ID)
    server_id = str((channel or {}).get("server_id") or (channel or {}).get("guild_id") or "")
    if not server_id:
        for server in bot.servers():
            candidate_id = str(server.get("id") or "")
            if candidate_id and any(
                str(item.get("id") or "") == REVIVE_CHANNEL_ID
                for item in bot.channels(candidate_id)
            ):
                server_id = candidate_id
                break
    if not server_id:
        return None

    expected_name = REVIVE_ROLE_NAME.casefold().lstrip("@ ")
    for role in bot.roles(server_id):
        role_name = str(role.get("name") or "").casefold().lstrip("@ ")
        if role_name == expected_name:
            return str(role.get("id") or "") or None
    return None


def _scheduled_revive_ping():
    global _NEXT_REVIVE_INTERVAL, _NEXT_REVIVE_POST_AT
    while True:
        with _POST_SCHEDULE_LOCK:
            wait = max(0, _NEXT_REVIVE_POST_AT - time.monotonic())
        time.sleep(wait)
        try:
            role_id = _find_revive_role_id()
            if not role_id:
                print(f"[Daisy] Could not find the @{REVIVE_ROLE_NAME} role for the hourly ping.")
            else:
                bot.send(REVIVE_CHANNEL_ID, f"<@&{role_id}>")
                print(f"[Daisy] Sent the hourly @{REVIVE_ROLE_NAME} ping.")
        except Exception as error:
            print(f"[Daisy] Could not send the hourly revive ping: {error}")
        finally:
            with _POST_SCHEDULE_LOCK:
                _NEXT_REVIVE_INTERVAL = random.choice((3, 4)) * 3600
                _NEXT_REVIVE_POST_AT = time.monotonic() + _NEXT_REVIVE_INTERVAL


def _scheduled_cat_meows():
    global _NEXT_CAT_POST_AT
    while True:
        with _POST_SCHEDULE_LOCK:
            wait = max(0, _NEXT_CAT_POST_AT - time.monotonic())
        time.sleep(wait)
        try:
            bot.send(CAT_MEOW_CHANNEL_ID, random.choice(_CAT_REPLIES))
            print("[Daisy] Sent a scheduled cat meow.")
        except Exception as error:
            print(f"[Daisy] Could not send a scheduled cat meow: {error}")
        finally:
            with _POST_SCHEDULE_LOCK:
                _NEXT_CAT_POST_AT = time.monotonic() + random.randint(6 * 60, 12 * 60)


def _console_command_loop():
    print("[Daisy] Console ready. Use /mode on|off, /setruntime <duration>, /update, or /type your message.")
    global _AI_MODE_ENABLED, _BOT_STARTED_AT
    while True:
        try:
            command = input("Daisy CMD> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not command:
            continue
        if command == "/mode on":
            _AI_MODE_ENABLED = True
            print("[Daisy] AI mode is on (Ollama: qwen3:0.6b). Use /daisy in Yapin to chat.")
            continue
        if command == "/mode off":
            _AI_MODE_ENABLED = False
            print("[Daisy] AI mode is off.")
            continue
        if command == "/update":
            try:
                count = _refresh_server_count_now()
                print(f"[Daisy] Updated the website People in the Server count to {count}.")
            except Exception as error:
                print(f"[Daisy] Could not update the website server count: {error}")
            continue
        if command == "/restart" or command.startswith("/restart "):
            supplied_password = command[len("/restart"):].strip()
            if not DAISY_RESTART_PASSWORD:
                print("[Daisy] Restart is not configured.")
            elif not hmac.compare_digest(supplied_password, DAISY_RESTART_PASSWORD):
                print("[Daisy] Password incorrect.")
            else:
                print("[Daisy] Restarting now.")
                time.sleep(0.5)
                _restart_program()
            continue
        if command.startswith("/mode"):
            print("Usage: /mode on or /mode off")
            continue
        if command.startswith("/update"):
            print("Usage: /update")
            continue
        if command == "/setruntime" or command.startswith("/setruntime "):
            duration_text = command[len("/setruntime"):].strip()
            seconds = _parse_duration_seconds(duration_text)
            if seconds is None:
                print("Usage: /setruntime 2h 30m (units: d, h, m, s; use 0 to reset)")
                continue
            _BOT_STARTED_AT = time.monotonic() - seconds
            print(f"[Daisy] Runtime set to {_format_wait(seconds)}.")
            continue
        if command == "/type":
            print("Usage: /type your message")
            continue
        if command.startswith("/type "):
            content = command[len("/type "):].strip()
            if not content:
                print("Usage: /type your message")
                continue
            try:
                bot.send(TYPE_CHANNEL_ID, content)
                print("[Daisy] Sent your message to the announcements channel.")
            except Exception as error:
                print(f"[Daisy] Could not send your message: {error}")
            continue
        print("Unknown console command. Use /type your message.")


def _parse_duration_seconds(value):
    value = value.strip().casefold()
    if value.isdigit():
        return int(value)
    matches = list(re.finditer(r"(\d+)\s*([dhms])", value))
    if not matches:
        return None
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    seconds = 0
    position = 0
    for match in matches:
        if value[position:match.start()].strip():
            return None
        seconds += int(match.group(1)) * units[match.group(2)]
        position = match.end()
    if value[position:].strip():
        return None
    return seconds


def _generate_daisy_ai_reply(user_text):
    current_date = datetime.now(timezone.utc).date().isoformat()
    prompt = (
        "You are Daisy, a friendly and playful cat. Answer the user's request helpfully and briefly in no more than two lines. "
        "Use a cute cat-like voice and include a natural cat sound such as meow or purr. "
        "Never include your thinking, analysis, plans, or drafting; output only the final answer. "
        f"Today's date is {current_date}; if asked for the current year, answer {current_date[:4]}.\n\n"
        f"User message: {user_text[:4000]}"
    )
    result = subprocess.run(
        ["ollama", "run", "qwen3:0.6b", "--think=false", "--hidethinking", prompt],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=True,
    )
    answer = result.stdout.strip()
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.IGNORECASE | re.DOTALL).strip()
    finished_thinking = re.search(
        r"(?:\.{3}|…)?\s*done thinking\.?\\*\s*", answer, flags=re.IGNORECASE
    )
    if finished_thinking:
        answer = answer[finished_thinking.end():].strip()
    answer = re.sub(r"(?is)^.*?final answer\s*:\s*", "", answer, count=1)
    answer = answer.strip(' \t\r\n"')
    if not answer:
        raise RuntimeError("Ollama returned an empty answer")
    answer = "\n".join(line.strip() for line in answer.splitlines() if line.strip())
    answer = "\n".join(answer.splitlines()[:2])
    if not re.search(r"\b(meow|mrow|purr|nya)\b", answer, re.IGNORECASE):
        answer += " Meow!"
    return ("🐾 " + answer + " 🐾")[:1800]


def _generate_and_send_daisy_reply(channel_id, user_text):
    try:
        reply = _generate_daisy_ai_reply(user_text)
        bot.send(channel_id, reply)
    except FileNotFoundError:
        bot.send(channel_id, "Ollama isn't installed or isn't available in PATH, meow!")
    except subprocess.TimeoutExpired:
        bot.send(channel_id, "Ollama took too long to answer. Try again in a bit, meow!")
    except subprocess.CalledProcessError as error:
        details = (error.stderr or error.stdout or "").strip()
        message = details[:400] or "Check that Ollama is running and qwen3:0.6b is available."
        bot.send(channel_id, f"Ollama had trouble answering: {message} Meow!")
    except Exception as error:
        print(f"[Daisy] Could not generate or send the AI reply: {error}")


def _post_lifecycle_status(message):
    try:
        bot.send(STATUS_CHANNEL_ID, message)
        return True
    except Exception as error:
        print(f"[Daisy] Could not post lifecycle status: {error}")
        return False


if __name__ == "__main__":
    _install_maintenance_command_guards()
    if not ANNOUNCEMENT_CHANNEL_IDS:
        print("[Daisy] No announcement channel IDs are configured in Daisy/.env.")
    print(f"[Daisy] Detected system: {_SYSTEM_INFO}")
    posted_online = _post_lifecycle_status("Meow Meow! Me on")
    try:
        threading.Thread(target=_announcement_publish_worker, daemon=True).start()
        threading.Thread(target=_refresh_server_count_every_minute, daemon=True).start()
        threading.Thread(target=_scheduled_revive_ping, daemon=True).start()
        threading.Thread(target=_scheduled_cat_meows, daemon=True).start()
        threading.Thread(target=_console_command_loop, daemon=True).start()
        retry_delay = 5
        while True:
            connection_started_at = time.monotonic()
            try:
                print("[Daisy] Connecting to Yapin...")
                bot.run()
                print("[Daisy] Yapin connection stopped unexpectedly.")
            except KeyboardInterrupt:
                print("[Daisy] Shutting down.")
                break
            except Exception as error:
                print(f"[Daisy] Yapin connection failed: {error}")

            if time.monotonic() - connection_started_at >= 300:
                retry_delay = 5
            print(f"[Daisy] Reconnecting in {retry_delay} seconds...")
            time.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, 120)
    finally:
        if posted_online:
            _post_lifecycle_status("meow meow :(")
