from akaribot.core.api import Bot, I18NContext, Plain, Url, rickroll, get_url
from akaribot.modules.github.utils import time_diff, dirty_check, dark_check


async def user(msg: Bot.MessageSession, name: str, pat: str):
    try:
        result = await get_url(
            f"https://api.github.com/users/{name}",
            200,
            fmt="json",
            headers={"Authorization": f"Bearer {pat}"} if pat else {},
        )
        optional = []
        if "hireable" in result and result["hireable"]:
            optional.append(msg.t("github.message.user.hireable"))
        if "is_staff" in result and result["is_staff"]:
            optional.append(msg.t("github.message.user.staff"))
        if "company" in result and result["company"]:
            optional.append(msg.t("github.message.user.company", company=result["company"]))
        if "twitter_username" in result and result["twitter_username"]:
            optional.append(msg.t("github.message.user.twitter", twitter=result["twitter_username"]))
        if "blog" in result and result["blog"]:
            optional.append(msg.t("github.message.user.site", site=result["blog"]))
        if "location" in result and result["location"]:
            optional.append(msg.t("github.message.user.location", location=result["location"]))

        bio = result.get("bio")
        if not bio:
            bio = ""
        else:
            bio = "\n" + bio

        optional_text = "\n" + " | ".join(optional) if optional else ""
        locale = msg.session_info.locale
        header_line = msg.t(
            "github.message.user.header",
            login=result.get("login", ""),
            name=result.get("name", ""),
            id=result.get("id", ""),
        )
        stats_line = msg.t(
            "github.message.user.stats",
            type=result.get("type", ""),
            followers=result.get("followers", 0),
            following=result.get("following", 0),
        )
        counts_line = msg.t(
            "github.message.user.counts",
            repos=result.get("public_repos", 0),
            gists=result.get("public_gists", 0),
        )
        created_line = msg.t(
            "github.message.user.created",
            created=time_diff(result.get("created_at", ""), locale),
        )
        updated_line = msg.t(
            "github.message.user.updated",
            updated=time_diff(result.get("updated_at", ""), locale),
        )
        message = (
            f"{header_line}{bio}\n"
            f"{stats_line}\n"
            f"{counts_line}{optional_text}\n"
            f"{created_line}\n"
            f"{updated_line}\n"
            f"{str(Url(result.get('html_url', '')))}"
        )

        is_dirty = await dirty_check(msg, message, result.get("login", "")) or dark_check(message)
        if is_dirty:
            await msg.finish(rickroll())

        await msg.finish(Plain(message))
    except ValueError as e:
        if str(e).startswith("404"):
            await msg.finish(I18NContext("github.message.repo.not_found"))
        else:
            raise e
