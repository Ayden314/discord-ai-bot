# Ai discord bot

A Discord AI bot built with `discord.py` and the OpenAI Python SDK (`AsyncOpenAI`).

## Features
- Replies when `@mentioned` in a server, replied to directly, or messaged in DMs
- Tracks exact reply chains by passing the quoted parent message into context
- Keeps rolling per-channel conversation history (last 10 messages) and auto-loads recent chat on restart
- Customizable character sheet via a plain-text `persona.txt` file (see `persona.example.txt`)
- Built-in `/style` and `!style` commands to switch response presets on the fly (automatically persisted across restarts via `state.json`)
- Built-in `/clank` and `!clank` commands to clear channel history and reload `persona.txt`
- Works with Groq by default or any OpenAI-compatible API via `.env`
- Splits responses over Discord's 2,000-character limit automatically

## Quick Config (`.env`)
```env
DISCORD_TOKEN=your_discord_bot_token
LLM_API_KEY=your_api_key

# Optional
LLM_BASE_URL=[https://api.groq.com/openai/v1](https://api.groq.com/openai/v1)
LLM_MODEL=openai/gpt-oss-120b
RESPONSE_STYLE=default
