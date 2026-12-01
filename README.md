# Discord AI Persona Bot

A lightweight Discord bot powered by `discord.py` and OpenAI-compatible chat completions (defaulting to Groq). It roleplays a custom character defined in `persona.txt`, tracks recent channel context, resolves user `@mentions`, and saves runtime settings across restarts.

## Features

- **Custom Persona (`persona.txt`):** Loads your character sheet at startup and parses the character's name automatically from a `[NAME]` block or `Name:` line (falling back to `BOT_NAME` in `.env`).
- **Flexible Triggers:** Responds to Direct Messages, `@mentions`, direct replies to the bot's messages, and case-insensitive mentions of the character's name when name-response is enabled.
- **Persistent Settings (`state.json`):** Remembers the active response style and name-response toggle across restarts.
- **Per-Channel Memory:** Keeps a rolling 10-message context window per channel, resolves `@user` mentions into display names, and includes quoted reply context.

## Commands

| Command | Description |
| :--- | :--- |
| `!cmds` | List all available bot commands. |
| `!model` | Show the currently active LLM model. |
| `!style` | Show the current response style and list all available presets. |
| `!style <preset>` | Switch to a style preset (`default`, `human`, `short_creative`, `long_creative`, `intelligent`, `balanced`, `unrestricted`, `custom`). |
| `!nameresponse` | Toggle responding when the character's name is mentioned in chat (`on` / `off` also supported). |
| `!clank` | Wipe the current channel's conversation memory and reload `persona.txt`. |

## Setup

1. **Install dependencies:**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
