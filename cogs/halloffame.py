import nextcord
from nextcord.ext import commands
from pymongo.errors import DuplicateKeyError

from config import HALL_OF_FAME_CHANNEL_ID

PHOTO_EMOJI = "📷"
REQUIRED_REACTIONS = 1


def is_image(att):
    return (att.content_type or "").startswith("image/") or att.filename.lower().endswith(
        (".png", ".jpg", ".jpeg", ".gif", ".webp")
    )


class HallOfFame(commands.Cog):
    """ Copies messages reacted to with 📷 into a showcase channel """
    def __init__(self, bot):
        self.bot = bot
        self.posted = bot.db["photo_posts"]

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        if str(payload.emoji) != PHOTO_EMOJI:
            return
        if payload.user_id == self.bot.user.id or (payload.member and payload.member.bot):
            return
        if payload.channel_id == HALL_OF_FAME_CHANNEL_ID:
            return

        target = self.bot.get_channel(HALL_OF_FAME_CHANNEL_ID)
        source = self.bot.get_channel(payload.channel_id)
        if target is None or source is None:
            print(f"[photo] channel {HALL_OF_FAME_CHANNEL_ID} not found")
            return
        if payload.guild_id != target.guild.id:
            return

        if not source.permissions_for(source.guild.default_role).view_channel:
            return

        try:
            message = await source.fetch_message(payload.message_id)
        except nextcord.HTTPException:
            return
        if message.author.bot:
            return

        reaction = nextcord.utils.get(message.reactions, emoji=PHOTO_EMOJI)
        if reaction is None or reaction.count < REQUIRED_REACTIONS:
            return

        try:
            await self.posted.insert_one({"_id": message.id, "shared_by": payload.user_id})
        except DuplicateKeyError:
            return

        try:
            pairs = []
            for att in message.attachments[:10]:
                try:
                    pairs.append((att, await att.to_file()))
                except nextcord.HTTPException:
                    pass

            def build(with_image):
                embed = nextcord.Embed(
                    description=message.content[:4000] or None,
                    color=nextcord.Color.blurple(),
                    timestamp=message.created_at,
                )
                embed.set_author(
                    name=message.author.display_name,
                    icon_url=message.author.display_avatar.url,
                )
                embed.add_field(
                    name="Source",
                    value=f"[Jump to original]({message.jump_url}) in {source.mention}",
                    inline=False,
                )
                if payload.member:
                    embed.set_footer(text=f"Shared by {payload.member.display_name}")
                if with_image:
                    first = next((f for a, f in pairs if is_image(a)), None)
                    if first:
                        embed.set_image(url=f"attachment://{first.filename}")
                return embed

            no_pings = nextcord.AllowedMentions.none()
            try:
                await target.send(embed=build(True), files=[f for _, f in pairs], allowed_mentions=no_pings)
            except nextcord.HTTPException:
                links = "\n".join(a.url for a in message.attachments)
                embed = build(False)
                if links:
                    embed.add_field(name="Attachments", value=links[:1000], inline=False)
                await target.send(embed=embed, allowed_mentions=no_pings)

        except Exception as e:
            await self.posted.delete_one({"_id": message.id})
            print(f"[photo] failed to share message {message.id}: {e}")


def setup(bot):
    bot.add_cog(HallOfFame(bot))