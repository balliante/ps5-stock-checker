# PS5 Stock Checker

Automated PS5 stock monitor that checks UK retailers every 5 minutes and sends instant Telegram notifications to your phone.

## Retailers Monitored

- Amazon UK
- Argos
- Currys
- Smyths Toys
- GAME
- PlayStation Direct

**Price range:** £470 - £600 (configurable in `config.json`)

## Setup (10 minutes)

### 1. Create a Telegram Bot

1. Open Telegram, search for **@BotFather**
2. Send `/newbot`, give it a name and username
3. Copy the **bot token** BotFather gives you
4. Search for your new bot, tap **Start**, and send it a message

### 2. Push this repo to GitHub

1. Create a **public** repository on GitHub (public = unlimited free Actions minutes)
2. Push this code:
   ```bash
   cd ps5-stock-checker
   git init
   git add .
   git commit -m "Initial commit - PS5 stock checker"
   git remote add origin https://github.com/YOUR_USERNAME/ps5-stock-checker.git
   git push -u origin main
   ```

### 3. Add GitHub Secrets

1. Go to your repo on GitHub
2. **Settings** → **Secrets and variables** → **Actions**
3. Add two secrets:
   - `TELEGRAM_BOT_TOKEN` — the bot token from BotFather
   - `TELEGRAM_CHAT_ID` — your Telegram chat ID (numeric)

### 4. Enable the workflow

1. Go to the **Actions** tab in your repo
2. Click **"I understand my workflows, go ahead and enable them"**
3. Click **PS5 Stock Checker** in the left sidebar
4. Click **Run workflow** to test it manually

That's it! The checker runs every 5 minutes between 6am and 11pm. When stock is found, you'll get an instant Telegram notification with a direct buy link.

## Customisation

Edit `config.json` to:

- Change the price range
- Add or remove retailer URLs
- Enable/disable specific retailers
- Update stock detection patterns

## Testing locally

```bash
export TELEGRAM_BOT_TOKEN="your-bot-token"
export TELEGRAM_CHAT_ID="your-chat-id"
python checker.py
```

## How it works

1. GitHub Actions triggers the script every 5 minutes
2. The script fetches each retailer's product page
3. It checks for "Add to basket" / "In stock" keywords
4. It extracts prices and filters by your range
5. If stock is newly found → instant push notification with buy link
6. State is cached so you only get notified once per restock (not every 5 minutes)

## Important notes

- Some retailers use heavy anti-bot measures. If a retailer consistently fails, the script logs a warning and moves on.
- Product URLs in `config.json` may need updating if retailers change their page structure. Check the URLs manually if notifications stop.
- The workflow only runs during waking hours (6am-11pm) to save Actions minutes and avoid middle-of-the-night alerts.
