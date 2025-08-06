import discord
from flask import Flask, request, jsonify, abort
import os
import hmac
import hashlib
import asyncio
import threading

# --- Configuration from Environment Variables ---
# Your Discord Bot Token (get from Discord Developer Portal)
DISCORD_BOT_TOKEN = os.getenv('DISCORD_BOT_TOKEN')
# The ID of the Discord channel where messages will be posted
DISCORD_CHANNEL_ID = os.getenv('DISCORD_CHANNEL_ID')
# A secret key you set in GitHub webhook settings for security
GITHUB_WEBHOOK_SECRET = os.getenv('GITHUB_WEBHOOK_SECRET')

# --- Discord Bot Setup ---
# Define intents for your bot (necessary for message content and other events)
intents = discord.Intents.default()
intents.message_content = True # Enable this if your bot needs to read message content
intents.guilds = True # Enable this to get guild (server) information

# Initialize the Discord client
client = discord.Client(intents=intents)

# --- Flask App Setup ---
app = Flask(__name__)

# --- Discord Bot Events ---
@client.event
async def on_ready():
    """
    Called when the bot successfully connects to Discord.
    Prints a confirmation message to the console.
    """
    print(f'🚀 Logged in as {client.user} (ID: {client.user.id})')
    print('------')
    # You can set the bot's status here if needed
    await client.change_presence(activity=discord.Game(name="Monitoring GitHub"))

@client.event
async def on_disconnect():
    """
    Called when the bot disconnects from Discord.
    """
    print("Bot disconnected from Discord.")

# --- GitHub Webhook Endpoint ---
@app.route('/github-webhook', methods=['POST'])
async def github_webhook():
    """
    Receives GitHub webhook payloads.
    Verifies the signature, processes the commit messages, and sends Discord messages.
    """
    # 1. Verify GitHub Webhook Signature for security
    # This ensures the request truly came from GitHub and hasn't been tampered with.
    # Get the X-Hub-Signature-256 header from the request
    signature_header = request.headers.get('X-Hub-Signature-256')
    if not signature_header:
        print("🚫 Missing X-Hub-Signature-256 header.")
        abort(400, "Missing signature header.")

    # Get the raw request body
    # It's crucial to use request.get_data() to get the raw bytes, not request.json
    payload_body = request.get_data()

    # Calculate the expected signature
    # GitHub uses HMAC-SHA256
    try:
        # The secret must be bytes
        secret_bytes = GITHUB_WEBHOOK_SECRET.encode('utf-8')
        # Calculate the HMAC digest
        mac = hmac.new(secret_bytes, msg=payload_body, digestmod=hashlib.sha256)
        expected_signature = "sha256=" + mac.hexdigest()
    except Exception as e:
        print(f"❌ Error calculating HMAC: {e}")
        abort(500, "Internal server error during signature calculation.")

    # Compare the calculated signature with the one from the header
    if not hmac.compare_digest(expected_signature, signature_header):
        print(f"⚠️ Invalid signature. Expected: {expected_signature}, Got: {signature_header}")
        abort(403, "Invalid signature.")
    print("✅ GitHub webhook signature verified.")

    # 2. Process the GitHub Payload
    data = request.json
    event_type = request.headers.get('X-GitHub-Event')

    if event_type == 'ping':
        # Respond to GitHub's ping event (sent when webhook is created/updated)
        print("Received GitHub 'ping' event.")
        return jsonify({"msg": "pong"}), 200
    elif event_type == 'push':
        commits = data.get('commits', [])
        repository_name = data.get('repository', {}).get('full_name', 'Unknown Repository')
        pusher_name = data.get('pusher', {}).get('name', 'Unknown Pusher')
        ref = data.get('ref', 'Unknown Ref').replace('refs/heads/', '') # e.g., 'main' or 'develop'

        print(f"Received 'push' event for {repository_name} on branch {ref} by {pusher_name} with {len(commits)} commits.")

        # Find the Discord channel
        channel = client.get_channel(int(DISCORD_CHANNEL_ID))
        if not channel:
            print(f"🔴 Error: Discord channel with ID {DISCORD_CHANNEL_ID} not found.")
            return jsonify({"error": "Discord channel not found"}), 500

        found_commit = False
        for commit in commits:
            commit_message = commit.get('message', '')
            commit_author = commit.get('author', {}).get('name', 'N/A')
            commit_url = commit.get('url', '#')

            # Check if the commit message contains the magic keyword
            if "#DiscordPost" in commit_message:
                found_commit = True
                print(f"✨ Found '#DiscordPost' in commit: {commit_message}")

                # Create a Discord Embed for a nice looking message
                embed = discord.Embed(
                    title=f"New Commit to {repository_name}",
                    description=f"**Branch:** `{ref}`\n**Author:** `{commit_author}`\n\n**Commit Message:**\n```\n{commit_message}\n```",
                    url=commit_url,
                    color=discord.Color.blue() # You can choose any color
                )
                embed.set_footer(text="Triggered by #DiscordPost")
                embed.set_thumbnail(url="https://placehold.co/60x60/0000FF/FFFFFF?text=GH") # Placeholder for GitHub icon

                # Send the embed to the Discord channel
                # Use asyncio.run_coroutine_threadsafe to send Discord message from Flask thread
                future = asyncio.run_coroutine_threadsafe(channel.send(embed=embed), client.loop)
                try:
                    future.result(timeout=5) # Wait for the message to be sent (with a timeout)
                except Exception as e:
                    print(f"❌ Error sending Discord message: {e}")
                    # Log the error but don't fail the webhook, as GitHub might retry
                    return jsonify({"status": "processed with Discord error", "error": str(e)}), 200
            else:
                print(f"Commit without #DiscordPost: {commit_message}")

        if not found_commit:
            print("No commits with '#DiscordPost' found in this push.")

        return jsonify({"status": "processed"}), 200
    else:
        print(f"Received unhandled GitHub event: {event_type}")
        return jsonify({"status": f"Unhandled event type: {event_type}"}), 200

# --- Running the Bot and Flask App Concurrently ---
def run_discord_bot():
    """Runs the Discord bot in its own thread."""
    try:
        client.run(DISCORD_BOT_TOKEN)
    except Exception as e:
        print(f"Fatal error running Discord bot: {e}")
        os._exit(1) # Exit the process if the bot fails to start/run

if __name__ == '__main__':
    # Start the Discord bot in a separate thread
    # This allows the Flask app to listen for webhooks simultaneously
    bot_thread = threading.Thread(target=run_discord_bot)
    bot_thread.start()

    # Give the bot a moment to connect before starting the Flask server
    # In a production environment, you'd use a more robust readiness check
    import time
    time.sleep(5)

    # Run the Flask app
    # Listen on all interfaces (0.0.0.0) and the port specified by Cloud Run (default 8080)
    port = int(os.environ.get('PORT', 8080))
    print(f"Starting Flask app on port {port}...")
    app.run(host='0.0.0.0', port=port)  