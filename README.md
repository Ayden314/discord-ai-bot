# Discord AI Persona Bot

An asynchronous Discord companion bot built with `discord.py` and OpenAI-compatible chat completions (supporting both cloud endpoints like Groq and local inference via Ollama). It loads customizable character sheets, tracks multi-user server context and member profiles, resolves `@mentions` into native pings, and persists runtime settings across restarts.

## Highlights & Architecture

- **Provider-Agnostic Inference:** Connects to any OpenAI-compatible API (`LLM_BASE_URL`), switching seamlessly between hosted models (e.g., Groq) and local Ollama instances.
- **Non-Blocking Member Profiling (`users.json`):** Dispatches an asynchronous background extraction task (`asyncio.create_task`) after sending replies to learn member nicknames and traits without adding response latency.
- **Context-Aware Multi-User Memory:** Maintains a rolling 10-message context window per channel, resolves `@user` mentions into display names/pings, and incorporates quoted reply context.
- **Configurable Persona & Styles:** Parses character names from `[NAME]` or `Name:` headers in `persona.txt` (falling back to `persona.example.txt` or `BOT_NAME`), supports 8 live response style presets, and persists settings in `state.json`.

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

1. **Create a virtual environment and install dependencies:**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
