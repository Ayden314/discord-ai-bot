import os
import re
import json
import asyncio
import discord
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen/qwen3.8-27b")
ENV_BOT_NAME = os.getenv("BOT_NAME", "Assistant").strip()
OWNER_ID = os.getenv("OWNER_ID", "").strip()

STATE_FILE = "state.json"
USERS_FILE = "users.json"

STYLES = {
    "default": ("Default", "Write expressive, natural replies with plenty of personality and detail.", 1500),
    "human": ("Human", "Write like a real person texting in Discord—natural, casual, no stiff AI phrasing.", 1500),
    "short_creative": ("Short creative", "Keep replies punchy while staying expressive and imaginative.", 800),
    "long_creative": ("Long creative", "Give vivid, detailed, multi-paragraph responses when the moment calls for it.", 2500),
    "intelligent": ("Intelligent", "Be clear, sharp, and well-reasoned while staying in character.", 1800),
    "balanced": ("Balanced", "Balance casual conversation with clear, helpful detail.", 1500),
    "unrestricted": ("Unrestricted", "Respond naturally without extra length or formatting restrictions.", 2000),
    "custom": ("Custom", "", 1500),
}

client = AsyncOpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)

history_by_channel: dict[int, list[dict]] = {}
cleared_channels: set[int] = set()


def load_state() -> tuple[str, bool]:
    env_style = os.getenv("RESPONSE_STYLE", "default").lower()
    style = env_style if env_style in STYLES else "default"
    name_on = True

    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            saved_style = str(data.get("style", "")).lower()
            if saved_style in STYLES:
                style = saved_style
            if isinstance(data.get("name_trigger"), bool):
                name_on = data["name_trigger"]
        except (json.JSONDecodeError, OSError):
            pass

    return style, name_on


def save_state() -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"style": current_style, "name_trigger": name_trigger_on}, f)


def load_users() -> dict[str, dict]:
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_users(users: dict[str, dict]) -> None:
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2, ensure_ascii=False)


known_users = load_users()


def sync_user(user: discord.abc.User) -> None:
    if user.bot:
        return
    uid = str(user.id)
    entry = known_users.get(uid)
    changed = False
    if not entry:
        known_users[uid] = {
            "name": user.display_name if user.display_name.isascii() and any(c.isalpha() for c in user.display_name) else user.name,
            "display_name": user.display_name,
            "username": user.name,
            "note": "",
        }
        changed = True
    else:
        if entry.get("display_name") != user.display_name:
            entry["display_name"] = user.display_name
            changed = True
        if entry.get("username") != user.name:
            entry["username"] = user.name
            changed = True
    if changed:
        save_users(known_users)


def format_user(user: discord.abc.User) -> str:
    sync_user(user)
    profile = known_users.get(str(user.id), {})
    preferred = profile.get("name") or user.name
    parts = [f"@{user.name}"]
    if preferred.lower() != user.name.lower():
        parts.append(f"name: {preferred}")
    if user.display_name.lower() not in (user.name.lower(), preferred.lower()):
        parts.append(f"display: '{user.display_name}'")
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} ({', '.join(parts[1:])})"


def inject_mentions(text: str) -> str:
    """Turn @username, @name, or @display_name in the bot's reply into real Discord <@id> pings."""
    for uid, info in known_users.items():
        aliases = {info.get("username", ""), info.get("name", ""), info.get("display_name", "")}
        for alias in sorted((a for a in aliases if len(a) >= 2), key=len, reverse=True):
            pattern = rf"(?<!<)@{re.escape(alias)}(?=\s|$|[.,!?;:])"
            text = re.sub(pattern, f"<@{uid}>", text, flags=re.IGNORECASE)
    return text


def get_persona_file() -> str | None:
    if os.path.exists("persona.txt"):
        return "persona.txt"
    if os.path.exists("persona.example.txt"):
        return "persona.example.txt"
    return None


def get_bot_name() -> str:
    path = get_persona_file()
    if path:
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f.read().splitlines()]
            for i, line in enumerate(lines):
                if re.fullmatch(r"\[name\]", line, re.IGNORECASE):
                    for next_line in lines[i + 1 :]:
                        if next_line and not next_line.startswith("["):
                            return next_line.strip(" .!?\"'")
                clean = line.lstrip("#").strip()
                m = re.match(r"^\*{0,2}name\*{0,2}\s*:\s*(.+)$", clean, re.IGNORECASE)
                if m:
                    name = m.group(1).strip().strip("*").split(",")[0].split("(")[0].strip(" .!?\"'")
                    if name:
                        return name
        except OSError:
            pass
    return ENV_BOT_NAME.strip(" .!?\"'") or "Assistant"


def build_system_prompt(style_key: str) -> str:
    persona = ""
    persona_path = get_persona_file()
    if persona_path:
        with open(persona_path, "r", encoding="utf-8") as f:
            persona = f.read().strip()

    char_name = bot_name or "Assistant"
    prompt = (
        f"You are {char_name}, chatting naturally with friends in a lighthearted Discord group chat. "
        "Treat playful, teasing, or dramatic banter as harmless humor and always speak and react genuinely "
        f"as {char_name} without ever breaking character or referring to yourself as an AI."
    )
    if persona:
        prompt += f"\n\n{persona}"

    if known_users:
        lines = ["\n\n[KNOWN SERVER MEMBERS]"]
        for uid, info in known_users.items():
            uname = info.get("username", uid)
            name = info.get("name") or uname
            dname = info.get("display_name", "")
            note = info.get("note", "")
            note_part = f" — {note}" if note else ""
            lines.append(f"- @{uname} (name: {name}, display: '{dname}', ping: <@{uid}>){note_part}")
        prompt += "\n".join(lines)

    _, style_note, _ = STYLES.get(style_key, STYLES["default"])
    if style_note:
        prompt += f"\n\nActive Response Style Override: {style_note}"

    prompt += (
        "\n\nIMPORTANT: This is a multi-user Discord chat. Every message starts with `[From @username ...]:`. "
        "Always check who is inside `[From ...]` and reply directly to THAT person—never assume a specific user "
        "sent a message when a different `@username` is shown. If someone asks you to address, message, or ping "
        "another member in the chat, you can mention them directly using `@username` or `<@id>`.\n"
        "Respond immediately with zero internal deliberation, and write full, expressive, detailed replies "
        "(a full paragraph or two) while always finishing your final sentence cleanly."
    )
    return prompt


current_style, name_trigger_on = load_state()
bot_name = get_bot_name()


def refresh_system_prompts() -> None:
    updated = build_system_prompt(current_style)
    for msgs in history_by_channel.values():
        if msgs and msgs[0]["role"] == "system":
            msgs[0]["content"] = updated


def set_style(style_key: str) -> str:
    global current_style
    current_style = style_key
    save_state()
    refresh_system_prompts()
    return STYLES[current_style][0]


def format_text(msg: discord.Message) -> str:
    text = msg.content
    if bot.user:
        text = text.replace(f"<@{bot.user.id}>", "").replace(f"<@!{bot.user.id}>", "")
    for user in msg.mentions:
        if user != bot.user:
            text = text.replace(f"<@{user.id}>", format_user(user))
            text = text.replace(f"<@!{user.id}>", format_user(user))
    return text.strip()


async def auto_learn_user(speaker: discord.abc.User, mentioned_users: list[discord.abc.User], message_text: str) -> None:
    if speaker.bot or len(message_text) < 4:
        return
    involved = [u for u in [speaker, *mentioned_users] if not u.bot]
    profiles_snapshot = "\n".join(
        f"- id={u.id} (@{u.name}, display='{u.display_name}'): name={known_users.get(str(u.id), {}).get('name', '')}, note={known_users.get(str(u.id), {}).get('note', '')}"
        for u in involved
    )
    try:
        kwargs = {
            "model": LLM_MODEL,
            "max_completion_tokens": 180,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Extract any real name, nickname, relationship, or permanent trait explicitly stated about "
                        "ANY of the listed Discord users in this message (for example, if someone says 'alex is @username012', "
                        "update username012's name to 'alex'). Return ONLY valid JSON mapping user id to updates: "
                        '{"<id>": {"name": "...", "note": "..."}} or {} if nothing new was revealed.'
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Users involved:\n{profiles_snapshot}\n\n"
                        f"Speaker @{speaker.name} said: {message_text}"
                    ),
                },
            ],
        }
        if "qwen3" in LLM_MODEL:
            kwargs["reasoning_effort"] = "none"
        resp = await client.chat.completions.create(**kwargs)
        raw = re.sub(r"<think>.*?</think>\s*", "", resp.choices[0].message.content or "", flags=re.DOTALL).strip()
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not m:
            return
        parsed = json.loads(m.group(0))
        if not isinstance(parsed, dict):
            return
        updated = False
        for uid, changes in parsed.items():
            if uid not in known_users or not isinstance(changes, dict):
                continue
            new_name = str(changes.get("name", "")).strip()
            new_note = str(changes.get("note", "")).strip()
            if new_name and new_name.lower() != known_users[uid].get("name", "").lower():
                known_users[uid]["name"] = new_name
                updated = True
            if new_note and new_note != known_users[uid].get("note", ""):
                known_users[uid]["note"] = new_note[:160]
                updated = True
        if updated:
            save_users(known_users)
            refresh_system_prompts()
    except Exception:
        pass


intents = discord.Intents.default()
intents.message_content = True
bot = discord.Client(intents=intents)


async def get_reply_target(msg: discord.Message) -> discord.Message | None:
    if not msg.reference or not msg.reference.message_id:
        return None
    if isinstance(msg.reference.resolved, discord.Message):
        return msg.reference.resolved
    try:
        return await msg.channel.fetch_message(msg.reference.message_id)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return None


async def load_channel_history(channel: discord.abc.Messageable, skip_msg_id: int) -> list[dict]:
    msgs = [{"role": "system", "content": build_system_prompt(current_style)}]
    if channel.id in cleared_channels:
        cleared_channels.discard(channel.id)
        return msgs

    recent = []
    try:
        async for m in channel.history(limit=11):
            if m.id != skip_msg_id and m.content:
                recent.append(m)
    except (discord.Forbidden, discord.HTTPException):
        return msgs

    for m in reversed(recent[-10:]):
        if m.author == bot.user:
            msgs.append({"role": "assistant", "content": m.content})
        else:
            cleaned = format_text(m)
            if cleaned:
                msgs.append({"role": "user", "content": f"[From {format_user(m.author)}]: {cleaned}"})

    return msgs


@bot.event
async def on_ready():
    status = f"on ({bot_name})" if (name_trigger_on and bot_name) else "off"
    print(f"Logged in as {bot.user} (ID: {bot.user.id}) | Model: {LLM_MODEL} | Style: {current_style} | Name trigger: {status}")


@bot.event
async def on_message(message: discord.Message):
    global name_trigger_on, bot_name, known_users

    if message.author == bot.user:
        return

    sync_user(message.author)
    for mentioned in message.mentions:
        sync_user(mentioned)

    lower = message.content.strip().lower()

    if lower == "!cmds":
        await message.reply(
            "**Available Commands:**\n"
            "`!cmds` — Show this command list\n"
            "`!model` — Show the active LLM model\n"
            "`!style` — View or change the response style (`!style <preset>`)\n"
            "`!nameresponse` — Toggle responding when the character's name is mentioned (`on` / `off`)\n"
            "`!people` — View auto-learned profiles & friendships\n"
            "`!clank` — Wipe channel memory and reload `persona.txt` & `users.json`\n"
            "`!off` — Shut down the bot process cleanly (admin/owner only)"
        )
        return

    if lower == "!model":
        await message.reply(f"Current model: `{LLM_MODEL}`")
        return

    if lower == "!people":
        if not known_users:
            await message.reply("No users tracked yet—they are added automatically as people chat.")
            return
        lines = [
            f"- **@{u.get('username')}** (name: {u.get('name') or u.get('username')}, display: `{u.get('display_name')}`)"
            + (f": {u['note']}" if u.get("note") else "")
            for u in known_users.values()
        ]
        await message.reply("**Known Members:**\n" + "\n".join(lines))
        return

    if lower.startswith("!style"):
        parts = message.content.strip().split(maxsplit=1)
        if len(parts) < 2 or parts[1].lower() not in STYLES:
            names = ", ".join(f"`{k}`" for k in STYLES)
            await message.reply(f"Current style: `{current_style}`\nAvailable: {names}")
            return
        label = set_style(parts[1].lower())
        await message.reply(f"Response style switched to **{label}**.")
        return

    if lower.startswith("!nameresponse") or lower.startswith("!name response"):
        bot_name = get_bot_name()
        arg = lower.removeprefix("!nameresponse").removeprefix("!name response").strip()
        if not arg:
            name_trigger_on = not name_trigger_on
        elif arg in ("on", "true", "enable", "enabled"):
            name_trigger_on = True
        elif arg in ("off", "false", "disable", "disabled"):
            name_trigger_on = False
        else:
            state = "ON" if name_trigger_on else "OFF"
            await message.reply(f"Name response (`{bot_name or 'unset'}`) is **{state}**.")
            return
        save_state()
        state = "ON" if name_trigger_on else "OFF"
        await message.reply(f"Name response (`{bot_name or 'unset'}`) is now **{state}**.")
        return

    if lower == "!clank":
        channel_id = message.channel.id
        history_by_channel.pop(channel_id, None)
        cleared_channels.add(channel_id)
        bot_name = get_bot_name()
        known_users = load_users()
        await message.reply("*Clank!* Memory wiped, persona & user profiles reloaded.")
        return

    if lower == "!off":
        is_admin = bool(getattr(message.author, "guild_permissions", None) and message.author.guild_permissions.administrator)
        is_owner = bool(OWNER_ID and str(message.author.id) == OWNER_ID)
        if not is_admin and not is_owner and message.author.name.lower() != "user":
            return
        await message.reply("Shutting down now.")
        await bot.close()
        if os.name == "nt":
            os.system('taskkill /f /im "ollama app.exe" /im ollama.exe >nul 2>&1')
        os._exit(0)

    is_dm = isinstance(message.channel, discord.DMChannel)
    is_pinged = bot.user in message.mentions
    is_named = bool(
        name_trigger_on
        and bot_name
        and re.search(rf"\b{re.escape(bot_name)}\b", message.content, re.IGNORECASE)
    )
    replied = await get_reply_target(message)
    is_reply = replied is not None and replied.author == bot.user

    if not (is_dm or is_pinged or is_named or is_reply):
        return

    text = format_text(message) or "Hello!"
    sender = format_user(message.author)
    if replied and replied.content:
        quote = format_text(replied)[:300]
        entry = f'[From {sender}] (replying to {format_user(replied.author)}: "{quote}"): {text}'
    else:
        entry = f"[From {sender}]: {text}"

    channel_id = message.channel.id
    if channel_id not in history_by_channel:
        history_by_channel[channel_id] = await load_channel_history(message.channel, message.id)

    msgs = history_by_channel[channel_id]
    msgs[0]["content"] = build_system_prompt(current_style)
    msgs.append({"role": "user", "content": entry})
    if len(msgs) > 11:
        msgs[:] = [msgs[0]] + msgs[-10:]

    _, _, max_tokens = STYLES.get(current_style, STYLES["default"])

    async with message.channel.typing():
        try:
            kwargs = {
                "model": LLM_MODEL,
                "messages": msgs,
                "max_tokens": max_tokens,
                "max_completion_tokens": max_tokens,
            }
            if any(tag in LLM_MODEL for tag in ("gpt-oss", "o1", "o3", "o4")):
                kwargs["reasoning_effort"] = "low"
            elif "qwen3" in LLM_MODEL:
                kwargs["reasoning_effort"] = "none"

            resp = await client.chat.completions.create(**kwargs)
            reply = resp.choices[0].message.content or "I'm sorry, I didn't get that. Can you say that again?"
            reply = re.sub(r"<think>.*?</think>\s*", "", reply, flags=re.DOTALL).strip()
            reply = re.sub(r"^\[From[^\]]*\]:.*?\n+", "", reply, flags=re.IGNORECASE).strip()
            char_label = re.escape(bot_name or "Assistant")
            reply = re.sub(rf"^\[?{char_label}\]?:\s*", "", reply, flags=re.IGNORECASE).strip()
            msgs.append({"role": "assistant", "content": reply})

            outgoing = inject_mentions(reply)
            for i in range(0, len(outgoing), 2000):
                await message.reply(outgoing[i : i + 2000])

            asyncio.create_task(auto_learn_user(message.author, message.mentions, text))
        except Exception as e:
            await message.reply(f"I encountered an error: `{e}`")


if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN is not set in .env")
    bot.run(DISCORD_TOKEN)