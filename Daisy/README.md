# Daisy Yapin bot

Daisy's Yapin bot commands:

- `/ping` replies: `Helloo. am Daisy`
- `/web` replies with `meow meow`, the KATS website link, and a final `meow`.
- `/hi` replies: `Hi!`
- `/pet` gives Daisy a playful petting response.
- `/about` shares Daisy's creator and reports the OS, RAM, storage capacity, and CPU model detected when Daisy starts.
- `/runtime` replies with how long Daisy has been running.
- `/restart password` restarts Daisy when the password matches `DAISY_RESTART_PASSWORD` in `Daisy/.env`. Daisy never echoes the supplied password. The same `/restart password` line also works in Daisy's CMD window.
- `/maintenance password reason` posts a Maintenance embed and blocks the other bot commands. `/unmaintenance password` posts an Unmaintenance embed and re-enables commands. Neither command stops Daisy. Both use `DAISY_RESTART_PASSWORD` and never echo the password.
- `/delete password msg id` deletes a message by ID when the password matches `DAISY_RESTART_PASSWORD` in `Daisy/.env`. Usage is `/delete (password) (msg id)`, for example `/delete 0102 3dbe37fb-bf8b-42bc-9580-9a15a5cfd0b2`. Daisy never echoes the supplied password.
- `/clear password msgs nun` deletes the last N messages in the channel when the password matches `DAISY_RESTART_PASSWORD` in `Daisy/.env`. Usage is `/clear (password) (msgs nun)`, for example `/clear 0102 5`. Daisy DMs the person who ran the command when the clear starts.
- `/daisy your message` sends your prompt to `ollama run qwen3:0.6b`, adds Daisy's cat style, and posts a reply of no more than two lines in the same Yapin channel. Enable AI mode first from the Windows CMD using `/mode on`.
- Daisy posts `Meow Meow! Me on` to channel `085a49af-a9b9-4fb5-9651-83dbbb813dd1` when it starts and `meow meow :(` when it shuts down cleanly. These are automatic status posts, not commands.
- `/post` shows how long until Daisy's next `@Revive Chat` ping and cat meow. Daisy also includes this schedule when someone directly pings `@Daisy_0429`.
- In the Windows command window running Daisy, `/mode on` and `/mode off` toggle AI mode, `/setruntime 2h 30m` sets the elapsed time shown by `/runtime` (units: `d`, `h`, `m`, `s`; a bare number means seconds), `/update` immediately refreshes the website's People in the Server count, and `/type your message` posts in channel `085a49af-a9b9-4fb5-9651-83dbbb813dd1`. These are console commands, not Yapin bot commands.
- Daisy starts an open-ended chat only when someone directly pings `@Daisy_0429`. Special replies use a random 15–30 second per-user cooldown: “Daisy, I need you off for a bit to update you” and “Daisy be quiet” get `:(`; “awhh” gets `:)`; all-caps messages get `MEOW!`; “meow” gets `meow`; and “Who is a good girl?” gets `meow! meow!`.
- `bad_words.json` is the editable starter word list. If a message contains a listed word, Daisy tries to delete it, posts `🚨Mrow! Purr-purr, *hiss!*🚨`, and deletes its warning after 3 seconds. Daisy needs permission to manage messages in the channel to delete user messages.
- On startup, Daisy rebuilds the website announcement list from the complete message history in both configured Yapin announcement channels, replacing old website announcement data in one update. New posts while Daisy is online are added as they arrive.
- Member join and leave events update `peopleInServer` immediately, and Daisy refreshes it every 60 seconds from Yapin's live server count.
- Every 3–4 hours, at random, Daisy pings the `Revive Chat` role in channel `085a49af-a9b9-4fb5-9651-83dbbb813dd1`.
- Every 6–12 minutes Daisy sends a random meow in channel `0f8f1029-a1f8-468d-af03-55c40faefc3f`.
- Known author IDs are shown with their matching names and profile images from the website folder.

## Run it on Windows

1. Install Python 3.10 or newer if it is not already installed.
2. Install and run Ollama if you want to use `/mode on` and `/daisy` in Yapin.
3. Create a GitHub fine-grained personal access token limited to `adamprojects26/KATS` with **Contents: Read and write** permission.
4. Open `Daisy/.env` and set `GITHUB_TOKEN` to that token. Do not share or upload `.env`.
5. Double-click `run.bat`.
6. Keep the Daisy terminal window open while the bot is online.

The first run installs the `yapin` Python package. Daisy listens to the two channel IDs in `YAPIN_ANNOUNCEMENT_CHANNEL_IDS` and commits new posts and member counts to the repository's default branch; GitHub Pages then publishes the changes. It locates the server by finding one of those channel IDs or the `/type` destination; if the bot is in several servers and none match, set `YAPIN_SERVER_ID` in `.env`. Keep Daisy running for automatic updates. Both bot and GitHub tokens are kept in `.env`, which is excluded by `.gitignore`; do not upload that file or share its contents.
