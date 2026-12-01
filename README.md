# Ai discord bot

A Discord AI bot built with `discord.py` and the OpenAI Python SDK (`AsyncOpenAI`).

## Features
- Replies when `@mentioned` in a server or messaged directly (DMs)
- Keeps rolling per-channel conversation history (last 10 messages)
- Works with Groq by default or any OpenAI-compatible API via `.env`
- Splits responses over Discord's 2,000-character limit automatically

## Quick Config (`.env`)
```env
DISCORD_TOKEN=your_discord_bot_token
LLM_API_KEY=your_api_key

# Optional
LLM_BASE_URL=[https://api.groq.com/openai/v1](https://api.groq.com/openai/v1)
LLM_MODEL=openai/gpt-oss-120b
