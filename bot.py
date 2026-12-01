import os
import json
import discord
from discord import app_commands
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

ai_client = AsyncOpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL,
)

STYLE_PRESETS: dict[str, tuple[str, str, int]] = {
    "default": ("Default", "Keep replies natural and moderately concise.", 1024),
    "human": ("Human", "Write like a real person texting in Discord—natural, casual, no stiff AI phrasing.", 1024),
    "short_creative": ("Short creative", "Keep replies brief and punchy while staying expressive and imaginative.", 512),
    "long_creative": ("Long creative", "Give vivid, detailed, multi-paragraph responses when the moment calls for it.", 2048),
    "intelligent": ("Intelligent", "Be clear, sharp, and well-reasoned while staying in character.", 1536),
    "balanced": ("Balanced", "Balance casual conversation with clear, helpful detail.", 1024),
    "unrestricted": ("Unrestricted", "Respond naturally without extra length or formatting restrictions.", 2048),
    "custom": ("Custom", "", 1024),
}

STATE_FILE = "state.json"


def load_saved_style() -> str:
    """Load the persisted style from state.json, falling back to .env or 'default'."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f).get("style", "").lower()
                if saved in STYLE_PRESETS:
                    return saved
        except (json.JSONDecodeError, OSError):
            pass
    env_style = os.getenv("RESPONSE_STYLE", "default").lower()
    return env_style if env_style in STYLE_PRESETS else "default"


def save_style(style_key: str) -> None:
    """Persist the active style preset to state.json."""
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"style": style_key}, f)


current_style_key = load_saved_style()

channel_history: dict[int, list[dict]] = {}
cleared_channels: set[int] = set()


def load_system_prompt(style_key: str = "default") -> str:
    """Build the system prompt from persona.txt (or persona.example.txt) + active style preset."""
    persona_file = "persona.txt" if os.path.exists("persona.txt") else "persona.example.txt"
    if os.path.exists(persona_file):
        with open(persona_file, "r", encoding="utf-8") as f:
            sheet = f.read().strip()
        base = (
            "You are roleplaying the character defined below. Stay consistently in character without breaking the fourth wall.\n\n"
            f"{sheet}"
        )
    else:
        base = "You are a polite, helpful AI assistant."

    _, style_instruction, _ = STYLE_PRESETS.get(style_key, STYLE_PRESETS["default"])
    style_block = f"\n\nActive Response Style Override: {style_instruction}" if style_instruction else ""

    guardrail = (
        "\n\nIf you do not see the context or details someone is referring to in the conversation history, "
        "honestly say you don't have that context—never guess, make up details, or use bracketed placeholders."
    )
    return base + style_block + guardrail


def apply_style(style_key: str) -> str:
    """Update the active style preset, persist it to disk, and refresh cached channels."""
    global current_style_key
    current_style_key = style_key
    save_style(style_key)
    new_prompt = load_system_prompt(current_style_key)

    for history in channel_history.values():
        if history and history[0]["role"] == "system":
            history[0]["content"] = new_prompt

    return STYLE_PRESETS[current_style_key][0]


class AIBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        await self.tree.sync()


bot = AIBot()


@bot.tree.command(name="style", description="Switch the bot's response style preset")
@app_commands.choices(
    preset=[
        app_commands.Choice(name="Default", value="default"),
        app_commands.Choice(name="Human", value="human"),
        app_commands.Choice(name="Short creative", value="short_creative"),
        app_commands.Choice(name="Long creative", value="long_creative"),
        app_commands.Choice(name="Intelligent", value="intelligent"),
        app_commands.Choice(name="Balanced", value="balanced"),
        app_commands.Choice(name="Unrestricted", value="unrestricted"),
        app_commands.Choice(name="Custom (uses persona.txt)", value="custom"),
    ]
)
async def style_command(interaction: discord.Interaction, preset: app_commands.Choice[str]):
    label = apply_style(preset.value)
    await interaction.response.send_message(f"Response style switched to **{label}**.", ephemeral=True)


@bot.tree.command(name="clank", description="Clank the bot to wipe channel memory and reload persona.txt")
async def clank_command(interaction: discord.Interaction):
    channel_id = interaction.channel_id
    channel_history.pop(channel_id, None)
    cleared_channels.add(channel_id)
    await interaction.response.send_message("*Clank!* Memory wiped and persona reloaded.", ephemeral=True)


async def get_replied_message(message: discord.Message) -> discord.Message | None:
    """Resolve the parent message if the user used Discord's Reply feature."""
    if not message.reference or not message.reference.message_id:
        return None
    if isinstance(message.reference.resolved, discord.Message):
        return message.reference.resolved
    try:
        return await message.channel.fetch_message(message.reference.message_id)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return None


async def build_initial_history(channel: discord.abc.Messageable, current_msg_id: int) -> list[dict]:
    """Backfill the last 10 messages from Discord if this channel isn't cached in RAM yet."""
    messages = [{"role": "system", "content": load_system_prompt(current_style_key)}]
    if channel.id in cleared_channels:
        cleared_channels.discard(channel.id)
        return messages

    past_msgs = []
    try:
        async for msg in channel.history(limit=11):
            if msg.id == current_msg_id or not msg.content:
                continue
            past_msgs.append(msg)
    except (discord.Forbidden, discord.HTTPException):
        return messages

    for msg in reversed(past_msgs[-10:]):
        if msg.author == bot.user:
            messages.append({"role": "assistant", "content": msg.content})
        else:
            cleaned = msg.content.replace(f"<@{bot.user.id}>", "").replace(f"<@!{bot.user.id}>", "").strip()
            if cleaned:
                messages.append({"role": "user", "content": f"{msg.author.display_name}: {cleaned}"})

    return messages


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id}) | Style: {current_style_key}")


@bot.event
async def on_message(message: discord.Message):
    if message.author == bot.user:
        return

    raw_lower = message.content.strip().lower()

    if raw_lower.startswith("!style"):
        parts = message.content.strip().split(maxsplit=1)
        if len(parts) < 2 or parts[1].lower() not in STYLE_PRESETS:
            options = ", ".join(f"`{k}`" for k in STYLE_PRESETS)
            await message.reply(f"Current style: `{current_style_key}`\nAvailable styles: {options}")
            return

        label = apply_style(parts[1].lower())
        await message.reply(f"Response style switched to **{label}**.")
        return

    if raw_lower == "!clank":
        channel_id = message.channel.id
        channel_history.pop(channel_id, None)
        cleared_channels.add(channel_id)
        await message.reply("*Clank!* Memory wiped and persona reloaded.")
        return

    is_dm = isinstance(message.channel, discord.DMChannel)
    is_mentioned = bot.user in message.mentions
    replied_msg = await get_replied_message(message)
    is_reply_to_bot = replied_msg is not None and replied_msg.author == bot.user

    if not (is_dm or is_mentioned or is_reply_to_bot):
        return

    clean_text = message.content.replace(f"<@{bot.user.id}>", "").replace(f"<@!{bot.user.id}>", "").strip()
    if not clean_text:
        clean_text = "Hello!"

    if replied_msg and replied_msg.content:
        quoted = replied_msg.content.strip()[:300]
        user_entry = f'{message.author.display_name} (replying to "{quoted}"): {clean_text}'
    else:
        user_entry = f"{message.author.display_name}: {clean_text}"

    channel_id = message.channel.id
    if channel_id not in channel_history:
        channel_history[channel_id] = await build_initial_history(message.channel, message.id)

    history = channel_history[channel_id]
    history.append({"role": "user", "content": user_entry})

    if len(history) > 11:
        history[:] = [history[0]] + history[-10:]

    _, _, max_tokens = STYLE_PRESETS.get(current_style_key, STYLE_PRESETS["default"])

    async with message.channel.typing():
        try:
            request_kwargs = {
                "model": LLM_MODEL,
                "messages": history,
                "max_completion_tokens": max_tokens,
            }
            if any(tag in LLM_MODEL for tag in ("gpt-oss", "o1", "o3", "o4")):
                request_kwargs["reasoning_effort"] = "low"

            response = await ai_client.chat.completions.create(**request_kwargs)
            reply = response.choices[0].message.content or "I'm sorry, I didn't get that. Can you say that again?"
            history.append({"role": "assistant", "content": reply})

            for i in range(0, len(reply), 2000):
                await message.reply(reply[i : i + 2000])

        except Exception as e:
            await message.reply(f"I encountered an error: `{e}`")


bot.run(DISCORD_TOKEN)