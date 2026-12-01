import os
import re
import json
import discord
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
ENV_BOT_NAME = os.getenv("BOT_NAME", "").strip()

STATE_FILE = "state.json"

STYLES = {
    "default": ("Default", "Keep replies natural and moderately concise.", 1024),
    "human": ("Human", "Write like a real person texting in Discord—natural, casual, no stiff AI phrasing.", 1024),
    "short_creative": ("Short creative", "Keep replies brief and punchy while staying expressive and imaginative.", 512),
    "long_creative": ("Long creative", "Give vivid, detailed, multi-paragraph responses when the moment calls for it.", 2048),
    "intelligent": ("Intelligent", "Be clear, sharp, and well-reasoned while staying in character.", 1536),
    "balanced": ("Balanced", "Balance casual conversation with clear, helpful detail.", 1024),
    "unrestricted": ("Unrestricted", "Respond naturally without extra length or formatting restrictions.", 2048),
    "custom": ("Custom", "", 1024),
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
    return ENV_BOT_NAME.strip(" .!?\"'")


def build_system_prompt(style_key: str) -> str:
    path = get_persona_file()
    if path:
        with open(path, "r", encoding="utf-8") as f:
            persona = f.read().strip()
        prompt = (
            "You are roleplaying the character defined below. "
            "Stay consistently in character without breaking the fourth wall.\n\n"
            f"{persona}"
        )
    else:
        prompt = "You are a polite, helpful AI assistant."

    _, style_note, _ = STYLES.get(style_key, STYLES["default"])
    if style_note:
        prompt += f"\n\nActive Response Style Override: {style_note}"

    prompt += (
        "\n\nIf you do not see the context or details someone is referring to in the conversation history, "
        "honestly say you don't have that context—never guess, make up details, or use bracketed placeholders."
    )
    return prompt


current_style, name_trigger_on = load_state()
bot_name = get_bot_name()


def set_style(style_key: str) -> str:
    global current_style
    current_style = style_key
    save_state()
    updated_prompt = build_system_prompt(current_style)
    for msgs in history_by_channel.values():
        if msgs and msgs[0]["role"] == "system":
            msgs[0]["content"] = updated_prompt
    return STYLES[current_style][0]


def format_text(msg: discord.Message) -> str:
    text = msg.content
    if bot.user:
        text = text.replace(f"<@{bot.user.id}>", "").replace(f"<@!{bot.user.id}>", "")
    for user in msg.mentions:
        if user != bot.user:
            text = text.replace(f"<@{user.id}>", f"@{user.display_name}")
            text = text.replace(f"<@!{user.id}>", f"@{user.display_name}")
    return text.strip()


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
                msgs.append({"role": "user", "content": f"{m.author.display_name}: {cleaned}"})

    return msgs


@bot.event
async def on_ready():
    status = f"on ({bot_name})" if (name_trigger_on and bot_name) else "off"
    print(f"Logged in as {bot.user} (ID: {bot.user.id}) | Model: {LLM_MODEL} | Style: {current_style} | Name trigger: {status}")


@bot.event
async def on_message(message: discord.Message):
    global name_trigger_on, bot_name

    if message.author == bot.user:
        return

    lower = message.content.strip().lower()

    if lower == "!cmds":
        await message.reply(
            "**Available Commands:**\n"
            "`!cmds` — Show this command list\n"
            "`!model` — Show the active LLM model\n"
            "`!style` — View or change the response style (`!style <preset>`)\n"
            "`!nameresponse` — Toggle responding when the character's name is mentioned (`on` / `off`)\n"
            "`!clank` — Wipe channel memory and reload `persona.txt`"
        )
        return

    if lower == "!model":
        await message.reply(f"Current model: `{LLM_MODEL}`")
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
        await message.reply("*Clank!* Memory wiped and persona reloaded.")
        return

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
    if replied and replied.content:
        quote = format_text(replied)[:300]
        entry = f'{message.author.display_name} (replying to {replied.author.display_name}: "{quote}"): {text}'
    else:
        entry = f"{message.author.display_name}: {text}"

    channel_id = message.channel.id
    if channel_id not in history_by_channel:
        history_by_channel[channel_id] = await load_channel_history(message.channel, message.id)

    msgs = history_by_channel[channel_id]
    msgs.append({"role": "user", "content": entry})
    if len(msgs) > 11:
        msgs[:] = [msgs[0]] + msgs[-10:]

    _, _, max_tokens = STYLES.get(current_style, STYLES["default"])

    async with message.channel.typing():
        try:
            kwargs = {
                "model": LLM_MODEL,
                "messages": msgs,
                "max_completion_tokens": max_tokens,
            }
            if any(tag in LLM_MODEL for tag in ("gpt-oss", "o1", "o3", "o4")):
                kwargs["reasoning_effort"] = "low"

            resp = await client.chat.completions.create(**kwargs)
            reply = resp.choices[0].message.content or "I'm sorry, I didn't get that. Can you say that again?"
            msgs.append({"role": "assistant", "content": reply})

            for i in range(0, len(reply), 2000):
                await message.reply(reply[i : i + 2000])
        except Exception as e:
            await message.reply(f"I encountered an error: `{e}`")


bot.run(DISCORD_TOKEN)