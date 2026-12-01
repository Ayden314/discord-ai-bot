import os
import discord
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


def load_system_prompt() -> str:
    """Load the character sheet from persona.txt (or persona.example.txt as fallback)."""
    persona_file = "persona.txt" if os.path.exists("persona.txt") else "persona.example.txt"
    if not os.path.exists(persona_file):
        return (
            "You are a polite, helpful AI assistant. "
            "If you do not see the context or details someone is referring to in the conversation history, "
            "honestly say you don't have that context—never guess, make up details, or use bracketed placeholders."
        )

    with open(persona_file, "r", encoding="utf-8") as f:
        sheet = f.read().strip()

    return (
        f"You are roleplaying the character defined below. Stay consistently in character without breaking the fourth wall.\n\n"
        f"{sheet}\n\n"
        "If you do not see the context or details someone is referring to in the conversation history, "
        "honestly say you don't have that context—never guess, make up details, or use bracketed placeholders."
    )


SYSTEM_PROMPT = load_system_prompt()
channel_history: dict[int, list[dict]] = {}

intents = discord.Intents.default()
intents.message_content = True
bot = discord.Client(intents=intents)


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
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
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
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_message(message: discord.Message):
    if message.author == bot.user:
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

    async with message.channel.typing():
        try:
            request_kwargs = {
                "model": LLM_MODEL,
                "messages": history,
                "max_completion_tokens": 1024,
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