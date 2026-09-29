import json
import os
from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

# On Railway, RAILWAY_VOLUME_MOUNT_PATH points at the attached volume so data.json
# survives redeploys. Locally (no volume), it falls back to the current folder.
DATA_FILE = os.path.join(os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "."), "data.json")
FRIDAY = 4  # Monday=0 ... Sunday=6

HOURS_OPTIONS = ["1h", "2h", "3h", "4h", "5h", "6h", "7h", "8h", "9h", "10h", "11h", "12h+"]
HOURS_VALUES = {
    "1h": 1, "2h": 2, "3h": 3, "4h": 4, "5h": 5, "6h": 6, "7h": 7, "8h": 8,
    "9h": 9, "10h": 10, "11h": 11, "12h+": 12,
}

DEFAULT_DATA = {
    "forum_channel_id": None,
    "post_time": "20:00",
    "week_number": 0,
    "current_thread_id": None,
    "last_posted_date": None,
    "travail_channel_id": None,
    "travail_announce_channel_id": None,
    "travail_leaderboard_channel_id": None,
    "travail_post_time": "00:00",
    "travail_today_date": None,
    "travail_today_message_id": None,
    "travail_today_leaderboard_message_id": None,
    "travail_today_stats_message_id": None,
    "hours": {},  # { "YYYY-MM-DD": { user_id: "1h" | "2h" | ... } }
}


def load_data():
    if not os.path.exists(DATA_FILE):
        save_data(DEFAULT_DATA)
        return dict(DEFAULT_DATA)
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for key, value in DEFAULT_DATA.items():
        data.setdefault(key, value)
    return data


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def build_post_content(week_number: int) -> str:
    return (
        f"📅 **Semaine {week_number}**\n\n"
        "Comment était votre semaine ? Partagez vos ressentis, victoires, galères...\n"
        "Et donnez-lui une note sur 10 ! 🔢"
    )


def week_start_str() -> str:
    return (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")


def month_start_str() -> str:
    return datetime.now().replace(day=1).strftime("%Y-%m-%d")


def compute_hours(data, user_id: str, since: str | None = None) -> int:
    total = 0
    for day, entry in data["hours"].items():
        if since and day < since:
            continue
        total += HOURS_VALUES.get(entry.get(user_id), 0)
    return total


def build_hours_leaderboard_embed(data) -> discord.Embed | None:
    user_ids = set()
    for entry in data["hours"].values():
        user_ids.update(entry.keys())

    week_since = week_start_str()
    month_since = month_start_str()
    entries = []
    for user_id in user_ids:
        weekly = compute_hours(data, user_id, week_since)
        monthly = compute_hours(data, user_id, month_since)
        alltime = compute_hours(data, user_id)
        if weekly > 0 or monthly > 0 or alltime > 0:
            entries.append((user_id, weekly, monthly, alltime))

    if not entries:
        return None

    embed = discord.Embed(title="🕒 Classements heures travaillées", color=discord.Color.blue())

    week_top = sorted(entries, key=lambda x: x[1], reverse=True)
    week_top = [e for e in week_top if e[1] > 0][:20]
    if week_top:
        lines = [f"{i+1}. <@{uid}> — **{h}h**" for i, (uid, h, _, _) in enumerate(week_top)]
        embed.add_field(name="📅 Cette semaine — Top 20", value="\n".join(lines), inline=False)

    month_top = sorted(entries, key=lambda x: x[2], reverse=True)
    month_top = [e for e in month_top if e[2] > 0][:20]
    if month_top:
        lines = [f"{i+1}. <@{uid}> — **{h}h**" for i, (uid, _, h, _) in enumerate(month_top)]
        embed.add_field(name="🗓️ Ce mois — Top 20", value="\n".join(lines), inline=False)

    alltime_top = sorted(entries, key=lambda x: x[3], reverse=True)
    alltime_top = [e for e in alltime_top if e[3] > 0][:20]
    if alltime_top:
        lines = [f"{i+1}. <@{uid}> — **{h}h**" for i, (uid, _, _, h) in enumerate(alltime_top)]
        embed.add_field(name="👑 All time — Top 20", value="\n".join(lines), inline=False)

    embed.set_footer(text=f"Mis à jour {datetime.now().strftime('%d/%m %H:%M')}")
    return embed


async def delete_message_safe(channel: discord.abc.Messageable, message_id):
    if not message_id:
        return
    try:
        message = await channel.fetch_message(message_id)
        await message.delete()
    except (discord.Forbidden, discord.NotFound, discord.HTTPException):
        pass


async def add_support_reaction(message: discord.Message):
    try:
        await message.add_reaction("🔥")
    except (discord.Forbidden, discord.HTTPException):
        pass


HOURS_ANNOUNCE_TEXT = "🕒 <@{user_id}> a bossé **{option}** aujourd'hui sur son projet !"


class HoursView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for option in HOURS_OPTIONS:
            self.add_item(HoursButton(option))


class HoursButton(discord.ui.Button):
    def __init__(self, option: str):
        super().__init__(label=option, style=discord.ButtonStyle.secondary, custom_id=f"hours_{option}")
        self.option = option

    async def callback(self, interaction: discord.Interaction):
        data = load_data()
        if interaction.message.id != data.get("travail_today_message_id"):
            await interaction.response.send_message(
                "Ce check-in n'est plus celui du jour, un nouveau a été posté depuis.", ephemeral=True
            )
            return

        user_id = str(interaction.user.id)
        day = datetime.now().strftime("%Y-%m-%d")
        existing = data["hours"].get(day, {}).get(user_id)
        if existing is not None:
            await interaction.response.send_message(
                f"Tu as déjà indiqué **{existing}** aujourd'hui, c'est verrouillé. Rendez-vous au prochain check-in !",
                ephemeral=True,
            )
            return

        data["hours"].setdefault(day, {})[user_id] = self.option
        save_data(data)
        await refresh_hours_leaderboard_message(client, data)

        text = HOURS_ANNOUNCE_TEXT.format(user_id=user_id, option=self.option)

        announce_channel_id = data.get("travail_announce_channel_id")
        if announce_channel_id:
            announce_channel = client.get_channel(announce_channel_id)
            if announce_channel:
                announce_message = await announce_channel.send(text)
                await add_support_reaction(announce_message)
                await interaction.response.send_message("✅ Enregistré !", ephemeral=True)
                return

        await interaction.response.send_message(text)
        sent_message = await interaction.original_response()
        await add_support_reaction(sent_message)


async def post_hours_message(channel: discord.abc.Messageable, data: dict):
    await delete_message_safe(channel, data.get("travail_today_message_id"))

    embed = discord.Embed(
        title="🕒 Check-in boulot du jour",
        description="Clique sur le nombre d'heures travaillées aujourd'hui sur ton projet.",
        color=discord.Color.blue(),
    )
    embed.set_footer(text=datetime.now().strftime("%A %d %B %Y"))

    message = await channel.send(embed=embed, view=HoursView())

    data["travail_today_date"] = today_str()
    data["travail_today_message_id"] = message.id
    save_data(data)
    return message


async def post_hours_leaderboard_message(channel: discord.abc.Messageable, data: dict):
    await delete_message_safe(channel, data.get("travail_today_leaderboard_message_id"))

    embed = build_hours_leaderboard_embed(data) or discord.Embed(
        title="🕒 Classements heures travaillées", description="Aucun check-in enregistré pour le moment.", color=discord.Color.blue()
    )

    message = await channel.send(embed=embed)

    data["travail_today_leaderboard_message_id"] = message.id
    save_data(data)
    return message


async def refresh_hours_leaderboard_message(bot_client: discord.Client, data: dict):
    channel_id = data.get("travail_leaderboard_channel_id")
    message_id = data.get("travail_today_leaderboard_message_id")
    if not channel_id or not message_id:
        return

    embed = build_hours_leaderboard_embed(data)
    if embed is None:
        return

    channel = bot_client.get_channel(channel_id)
    if channel is None:
        return

    try:
        message = await channel.fetch_message(message_id)
        await message.edit(embed=embed)
    except (discord.Forbidden, discord.NotFound, discord.HTTPException):
        pass


class HoursStatsView(discord.ui.View):
    def __init__(self, guild_id: int | None = None, leaderboard_channel_id: int | None = None):
        super().__init__(timeout=None)
        if guild_id and leaderboard_channel_id:
            url = f"https://discord.com/channels/{guild_id}/{leaderboard_channel_id}"
            self.add_item(discord.ui.Button(label="Classement", emoji="🏆", style=discord.ButtonStyle.link, url=url))

    @discord.ui.button(label="Mes heures", emoji="🕒", style=discord.ButtonStyle.secondary, custom_id="travail_stats_heures")
    async def heures_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = load_data()
        user_id = str(interaction.user.id)
        weekly = compute_hours(data, user_id, week_start_str())
        monthly = compute_hours(data, user_id, month_start_str())
        alltime = compute_hours(data, user_id)
        await interaction.response.send_message(
            f"📅 Cette semaine : **{weekly}h**\n🗓️ Ce mois : **{monthly}h**\n👑 All time : **{alltime}h**",
            ephemeral=True,
        )


async def post_hours_stats_message(channel: discord.abc.Messageable, data: dict):
    await delete_message_safe(channel, data.get("travail_today_stats_message_id"))

    embed = discord.Embed(
        title="📊 Tes stats boulot",
        description="Clique sur le bouton pour voir tes heures (réponse visible seulement par toi).",
        color=discord.Color.purple(),
    )

    view = HoursStatsView(guild_id=channel.guild.id, leaderboard_channel_id=data.get("travail_leaderboard_channel_id"))
    message = await channel.send(embed=embed, view=view)

    data["travail_today_stats_message_id"] = message.id
    save_data(data)
    return message


async def archive_thread_safe(thread_id):
    if not thread_id:
        return
    try:
        thread = client.get_channel(thread_id) or await client.fetch_channel(thread_id)
        closed_name = thread.name.replace(" (en cours)", "")
        if not closed_name.startswith("🔒"):
            closed_name = f"🔒 {closed_name}"
        await thread.edit(name=closed_name, archived=True, locked=True)
    except (discord.Forbidden, discord.NotFound, discord.HTTPException):
        pass


async def create_weekly_post(forum_channel: discord.ForumChannel, data: dict):
    await archive_thread_safe(data.get("current_thread_id"))

    data["week_number"] += 1
    week_number = data["week_number"]
    title = f"Semaine {week_number} (en cours)"

    result = await forum_channel.create_thread(name=title, content=build_post_content(week_number))

    data["current_thread_id"] = result.thread.id
    data["last_posted_date"] = today_str()
    save_data(data)
    return result.thread


intents = discord.Intents.default()
intents.guilds = True


class DebriefBot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        self.add_view(HoursView())  # keeps buttons working after a restart
        self.add_view(HoursStatsView())
        self.weekly_post_loop.start()
        self.travail_post_loop.start()
        self.travail_leaderboard_refresh_loop.start()

    async def on_ready(self):
        for guild in self.guilds:
            try:
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
            except discord.HTTPException:
                pass

    @tasks.loop(minutes=1)
    async def weekly_post_loop(self):
        data = load_data()
        forum_channel_id = data.get("forum_channel_id")
        if not forum_channel_id:
            return

        now = datetime.now()
        if now.weekday() != FRIDAY:
            return
        if now.strftime("%H:%M") != data.get("post_time", "20:00"):
            return
        if data.get("last_posted_date") == today_str():
            return  # already posted today

        forum_channel = self.get_channel(forum_channel_id)
        if forum_channel is None:
            return

        await create_weekly_post(forum_channel, data)

    @weekly_post_loop.before_loop
    async def before_weekly_post_loop(self):
        await self.wait_until_ready()

    @tasks.loop(minutes=1)
    async def travail_post_loop(self):
        data = load_data()
        channel_id = data.get("travail_channel_id")
        if not channel_id:
            return

        now_hm = datetime.now().strftime("%H:%M")
        if now_hm != data.get("travail_post_time", "00:00"):
            return
        if data.get("travail_today_date") == today_str():
            return  # already posted today

        channel = self.get_channel(channel_id)
        if channel is None:
            return

        await post_hours_message(channel, data)
        await post_hours_stats_message(channel, data)

        leaderboard_channel_id = data.get("travail_leaderboard_channel_id")
        if leaderboard_channel_id:
            leaderboard_channel = self.get_channel(leaderboard_channel_id)
            if leaderboard_channel:
                await post_hours_leaderboard_message(leaderboard_channel, data)

    @travail_post_loop.before_loop
    async def before_travail_post_loop(self):
        await self.wait_until_ready()

    @tasks.loop(minutes=20)
    async def travail_leaderboard_refresh_loop(self):
        data = load_data()
        await refresh_hours_leaderboard_message(self, data)

    @travail_leaderboard_refresh_loop.before_loop
    async def before_travail_leaderboard_refresh_loop(self):
        await self.wait_until_ready()


client = DebriefBot()


def is_admin(interaction: discord.Interaction) -> bool:
    return isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.manage_guild


@client.tree.command(name="reset_travail_data", description="Efface toutes les heures travaillées de tout le monde (garde la config)")
async def reset_travail_data(interaction: discord.Interaction):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    data = load_data()
    data["hours"] = {}
    save_data(data)
    await interaction.response.send_message("✅ Toutes les heures travaillées ont été effacées.", ephemeral=True)


@client.tree.command(name="setup_forum", description="Définit le salon Forum où seront postés les débriefs hebdomadaires")
@app_commands.describe(channel="Le salon Forum à utiliser")
async def setup_forum(interaction: discord.Interaction, channel: discord.ForumChannel):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    data = load_data()
    data["forum_channel_id"] = channel.id
    save_data(data)
    await interaction.response.send_message(f"✅ Les débriefs hebdomadaires seront postés dans {channel.mention}.")


@client.tree.command(name="setup_time", description="Définit l'heure du post du vendredi (format HH:MM)")
@app_commands.describe(heure="Heure au format HH:MM, ex: 20:00")
async def setup_time(interaction: discord.Interaction, heure: str):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    try:
        datetime.strptime(heure, "%H:%M")
    except ValueError:
        await interaction.response.send_message("Format invalide. Utilise HH:MM, ex: 20:00.", ephemeral=True)
        return

    data = load_data()
    data["post_time"] = heure
    save_data(data)
    await interaction.response.send_message(f"✅ Le débrief hebdomadaire sera posté chaque vendredi à {heure}.")


@client.tree.command(name="post_now", description="Poste immédiatement le débrief de la semaine (admin, pour tester)")
async def post_now(interaction: discord.Interaction):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    data = load_data()
    forum_channel_id = data.get("forum_channel_id")
    forum_channel = client.get_channel(forum_channel_id) if forum_channel_id else None
    if forum_channel is None:
        await interaction.response.send_message("Aucun salon Forum configuré. Utilise /setup_forum d'abord.", ephemeral=True)
        return

    thread = await create_weekly_post(forum_channel, data)
    await interaction.response.send_message(f"✅ Débrief posté : {thread.mention}", ephemeral=True)


@client.tree.command(name="setup_travail_channel", description="Définit le salon où sera posté le check-in boulot quotidien")
@app_commands.describe(channel="Le salon à utiliser (par défaut le salon actuel)")
async def setup_travail_channel(interaction: discord.Interaction, channel: discord.TextChannel = None):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    target = channel or interaction.channel
    data = load_data()
    data["travail_channel_id"] = target.id
    save_data(data)
    await interaction.response.send_message(f"✅ Le check-in boulot quotidien sera posté dans {target.mention}.")


@client.tree.command(name="setup_travail_time", description="Définit l'heure du check-in boulot quotidien (format HH:MM)")
@app_commands.describe(heure="Heure au format HH:MM, ex: 00:00")
async def setup_travail_time(interaction: discord.Interaction, heure: str):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    try:
        datetime.strptime(heure, "%H:%M")
    except ValueError:
        await interaction.response.send_message("Format invalide. Utilise HH:MM, ex: 00:00.", ephemeral=True)
        return

    data = load_data()
    data["travail_post_time"] = heure
    save_data(data)
    await interaction.response.send_message(f"✅ Le check-in boulot sera posté chaque jour à {heure}.")


@client.tree.command(name="setup_travail_announce", description="Définit le salon des annonces publiques du check-in boulot")
@app_commands.describe(channel="Le salon à utiliser (par défaut le salon actuel)")
async def setup_travail_announce(interaction: discord.Interaction, channel: discord.TextChannel = None):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    target = channel or interaction.channel
    data = load_data()
    data["travail_announce_channel_id"] = target.id
    save_data(data)
    await interaction.response.send_message(f"✅ Les annonces du check-in boulot seront envoyées dans {target.mention}.")


@client.tree.command(name="setup_travail_leaderboard", description="Définit le salon où sera posté le classement des heures travaillées")
@app_commands.describe(channel="Le salon à utiliser (par défaut le salon actuel)")
async def setup_travail_leaderboard(interaction: discord.Interaction, channel: discord.TextChannel = None):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    target = channel or interaction.channel
    data = load_data()
    data["travail_leaderboard_channel_id"] = target.id
    save_data(data)

    await post_hours_leaderboard_message(target, data)
    await interaction.response.send_message(f"✅ Le classement des heures sera posté dans {target.mention}.", ephemeral=True)


@client.tree.command(name="post_travail_now", description="Poste immédiatement le check-in boulot du jour (admin, pour tester)")
async def post_travail_now(interaction: discord.Interaction):
    if not is_admin(interaction):
        await interaction.response.send_message("Tu dois avoir la permission 'Gérer le serveur' pour faire ça.", ephemeral=True)
        return

    data = load_data()
    channel_id = data.get("travail_channel_id") or interaction.channel_id
    channel = client.get_channel(channel_id)
    if channel is None:
        await interaction.response.send_message("Salon introuvable.", ephemeral=True)
        return

    await post_hours_message(channel, data)
    await post_hours_stats_message(channel, data)

    leaderboard_channel_id = data.get("travail_leaderboard_channel_id")
    if leaderboard_channel_id:
        leaderboard_channel = client.get_channel(leaderboard_channel_id)
        if leaderboard_channel:
            await post_hours_leaderboard_message(leaderboard_channel, data)

    await interaction.response.send_message("✅ Check-in boulot posté !", ephemeral=True)


@client.tree.command(name="mes_heures", description="Affiche tes heures travaillées cette semaine, ce mois et all time")
async def mes_heures(interaction: discord.Interaction):
    data = load_data()
    user_id = str(interaction.user.id)
    weekly = compute_hours(data, user_id, week_start_str())
    monthly = compute_hours(data, user_id, month_start_str())
    alltime = compute_hours(data, user_id)
    await interaction.response.send_message(
        f"📅 Cette semaine : **{weekly}h**\n🗓️ Ce mois : **{monthly}h**\n👑 All time : **{alltime}h**"
    )


@client.tree.command(name="leaderboard_travail", description="Classements des heures travaillées : semaine, mois et all time")
async def leaderboard_travail(interaction: discord.Interaction):
    data = load_data()
    embed = build_hours_leaderboard_embed(data)
    if embed is None:
        await interaction.response.send_message("Aucun check-in enregistré pour le moment.")
        return
    await interaction.response.send_message(embed=embed)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("Erreur : DISCORD_TOKEN manquant. Copie .env.example en .env et renseigne ton token.")
    client.run(TOKEN)
