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

SYSTEM_PROMPT = (
    "You are a polite, helpful AI assistant. "  # Tone and Personality
    "Keep responses concise, friendly, and natural."
)

channel_history: dict[int, list[dict]] = {}

intents = discord.Intents.default()
intents.message_content = True
bot = discord.Client(intents=intents)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_message(message: discord.Message):
    if message.author == bot.user:
        return

    is_dm = isinstance(message.channel, discord.DMChannel)
    if not (is_dm or bot.user in message.mentions):
        return

    clean_text = message.content.replace(f"<@{bot.user.id}>", "").strip()
    if not clean_text:
        clean_text = "Hello!"

    channel_id = message.channel.id
    history = channel_history.setdefault(channel_id, [{"role": "system", "content": SYSTEM_PROMPT}])
    history.append({"role": "user", "content": f"{message.author.display_name}: {clean_text}"})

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