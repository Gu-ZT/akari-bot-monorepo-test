import uuid

from akaribot.core.api import Bot, I18NContext, Image, Plain, Url, rickroll, download, get_url
from akaribot.modules.github.utils import time_diff, dirty_check, dark_check


async def repo(msg: Bot.MessageSession, name: str, pat: str):
    try:
        result = await get_url(
            f"https://api.github.com/repos/{name}",
            200,
            fmt="json",
            headers={"Authorization": f"Bearer {pat}"} if pat else {},
        )
        rlicense = msg.t("github.message.repo.license_unknown")
        if "license" in result and result.get("license"):
            if "spdx_id" in result["license"]:
                rlicense = result["license"]["spdx_id"]
        is_fork = result.get("fork", False)
        parent = ""

        if result.get("homepage"):
            website = str(Url(result["homepage"])) + "\n"
        else:
            website = ""

        if result.get("mirror_url"):
            mirror = msg.t("github.message.repo.mirror", url=str(Url(result["mirror_url"])))
        else:
            mirror = ""

        if is_fork:
            parent_name = result.get("parent", {}).get("name", "")
            parent = msg.t("github.message.repo.fork", parent=parent_name)

        desc = result.get("description")
        if not desc:
            desc = ""
        else:
            desc = "\n" + desc

        locale = msg.session_info.locale
        stats_line = msg.t(
            "github.message.repo.stats",
            forks=result.get("forks_count", 0),
            stars=result.get("stargazers_count", 0),
            watchers=result.get("subscribers_count", 0),
        )
        meta_line = msg.t(
            "github.message.repo.meta",
            language=result.get("language", ""),
            license=rlicense,
        )
        time_line = msg.t(
            "github.message.repo.time",
            created=time_diff(result.get("created_at", ""), locale),
            updated=time_diff(result.get("updated_at", ""), locale),
        )
        message = (
            f"{result.get('full_name', '')} ({result.get('id', '')}){desc}\n"
            f"{stats_line}\n"
            f"{meta_line}\n"
            f"{time_line}\n"
            f"{website}{str(Url(result.get('html_url', '')))}"
        )

        if mirror:
            message += "\n" + mirror

        if parent:
            message += "\n" + parent

        is_dirty = await dirty_check(msg, message, result.get("owner", {}).get("login", "")) or dark_check(message)
        if is_dirty:
            await msg.finish(rickroll())
        else:
            await msg.send_message(Plain(message))

        repo_hash = str(uuid.uuid4())
        download_pic = await download(
            url=f"https://opengraph.githubassets.com/{repo_hash}/{result['full_name']}",
            filename=f"{repo_hash}.png",
        )
        if download_pic:
            await msg.finish(Image(download_pic), quote=False)

    except ValueError as e:
        if str(e).startswith("404"):
            await msg.finish(I18NContext("github.message.repo.not_found"))
        else:
            raise e
