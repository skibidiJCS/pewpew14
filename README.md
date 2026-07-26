# pewpew14

![pewpew14 banner](assets/banner.png)

a small discord bot for live nhl updates.

use `/watch`, pick a game, and pewpew14 will post:

- game starts
- goals
- period endings
- overtime and shootouts
- final scores

use `/unwatch` when you want it to stop.

## setup

you'll need python 3.11 or newer and a bot from the
[discord developer portal](https://discord.com/developers/applications).

in the app's installation settings, enable `guild install` and give the bot
these permissions:

- view channels
- send messages
- embed links

then set up the project:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cp .env.example .env
```

open `.env` and add your bot token. add a server id if you want slash commands
to update instantly while testing. leave it blank if you want to use `/watch`
in your dm with the bot.

start it with:

```bash
python3 -m sportsbot
```

keep the process running. subscriptions are saved in `sportsbot.db`, so they
come back after a restart.

## tests

```bash
python3 -m pip install -r requirements-dev.txt
pytest
```

