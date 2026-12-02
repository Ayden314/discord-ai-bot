# Discord AI Persona Bot

An asynchronous Discord companion bot built with `discord.py` and OpenAI-compatible chat completions (supporting both cloud endpoints like Groq and local inference via Ollama). It loads customizable character sheets defined in `persona.txt`, tracks recent channel context and member profiles, resolves user `@mentions`, and saves runtime settings across restarts.

## Features

- **Provider-Agnostic Inference:** Connects to any OpenAI-compatible API (`LLM_BASE_URL`), switching seamlessly between hosted models (e.g., Groq) and local Ollama instances.
- **Custom Persona (`persona.txt`):** Loads your character sheet at startup and parses the character's name automatically from a `[NAME]` block or `Name:` line (falling back to `persona.example.txt` or `BOT_NAME` in `.env`).
- **Flexible Triggers:** Responds to Direct Messages, `@mentions`, direct replies to the bot's messages, and case-insensitive mentions of the character's name when name-response is enabled.
- **Non-Blocking Member Profiling (`users.json`):** Dispatches an asynchronous background task (`asyncio.create_task`) after replies to learn member names and notes without adding response latency.
- **Persistent Settings (`state.json`):** Remembers the active response style and name-response toggle across restarts.
- **Per-Channel Memory:** Keeps a rolling 10-message context window per channel, resolves `@user` mentions into display names and native pings, and includes quoted reply context.

## Commands

| Command | Description |
| :--- | :--- |
| `!cmds` | List all available bot commands. |
| `!model` | Show the currently active LLM model. |
| `!style` | Show the current response style and list all available presets. |
| `!style <preset>` | Switch to a style preset (`default`, `human`, `short_creative`, `long_creative`, `intelligent`, `balanced`, `unrestricted`, `custom`). |
| `!nameresponse` | Toggle responding when the character's name is mentioned in chat (`on` / `off` also supported). |
| `!people` | Display tracked server members and auto-learned profile notes. |
| `!clank` | Wipe the current channel's conversation memory and reload `persona.txt` & `users.json`. |
| `!off` | Gracefully shut down the bot process (server administrators and configured `OWNER_ID` only). |

## Setup

1. **Install dependencies:**

        python -m venv venv
        venv\Scripts\activate
        pip install -r requirements.txt

2. **Configure environment variables:**
   Copy `.env.example` to `.env` and fill in your credentials:

        copy .env.example .env

   - `DISCORD_TOKEN`: Your Discord bot token (requires **Message Content Intent** enabled in the Discord Developer Portal).
   - `LLM_API_KEY`: API key for your provider (or `ollama` for local Ollama).
   - `LLM_BASE_URL`: OpenAI-compatible endpoint URL (e.g., `[https://api.groq.com/openai/v1](https://api.groq.com/openai/v1)` or `http://localhost:11434/v1`).
   - `LLM_MODEL`: Model identifier (e.g., `qwen/qwen3.8-27b` or `dolphin3`).
   - `BOT_NAME`: Fallback character name if not specified in `persona.txt` (defaults to `Assistant`).
   - `OWNER_ID`: Optional numeric Discord user ID authorized to run `!off`.

3. **Customize the persona (optional):**
   Copy `persona.example.txt` to `persona.txt` and edit your character sheet:

        copy persona.example.txt persona.txt

4. **Run the bot:**

        python bot.py

   *(On Windows, you can also double-click `run_bot.bat` to launch local Ollama and the bot silently in the background.)*
