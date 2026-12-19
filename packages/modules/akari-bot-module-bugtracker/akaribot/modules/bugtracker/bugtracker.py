import orjson

from akaribot.core.api import (
    I18NContext,
    Plain,
    ExternalException,
    Logger,
    post_url,
    get_url,
    cb64imglst,
    web_render,
    ElementScreenshotOptions,
)

elements = ["div[class^='MuiContainer-root']"]

spx_cache = {}


async def make_screenshot(page_link):
    elements_ = elements.copy()
    Logger.info("[WebRender] Generating element screenshot...")
    try:
        imgs = await web_render.element_screenshot(ElementScreenshotOptions(url=page_link, element=elements_))
        if imgs:
            return cb64imglst(imgs, bot_img=True)
        return False
    except Exception:
        Logger.exception("[WebRender] Generation Failed.")
        return False


async def bugtracker_get(msg, mojira_id: str):
    data = {}
    id_ = mojira_id.upper()

    try:
        get_json = await post_url(
            "https://bugs.mojang.com/api/jql-search-post",
            f"""{{
                "advanced": true,
                "project": "{id_.split("-", 1)[0]}",
                "search": "key = {id_}",
                "maxResults": 1
            }}""",
            201,
            headers={"Content-Type": "application/json"},
        )
        issues = orjson.loads(get_json).get("issues", [])
        # 项目或漏洞不存在时接口返回空列表，直接返回失败提示，避免读取首项时抛出 IndexError。
        if not issues:
            return I18NContext("bugtracker.message.get_failed"), None
        load_json = issues[0]
    except ExternalException as e:
        if str(e).startswith("500"):
            return I18NContext("bugtracker.message.error.server"), None
        raise e
    except Exception as e:
        raise e
    if mojira_id not in spx_cache:
        get_spx = await get_url("https://spxx-db.teahouse.team/crowdin/zh-CN/zh_CN.json", 200)
        if get_spx:
            spx_cache.update(orjson.loads(get_spx))
    if id_ in spx_cache and msg.session_info.locale.locale == "zh_cn":
        data["translation"] = spx_cache[id_]
    errmsg = ""
    if get_json:
        if "errorMessages" in load_json:
            for msgs in load_json["errorMessages"]:
                errmsg += "\n" + msgs
        else:
            if "key" in load_json:
                data["title"] = f"[{load_json['key']}] "
            if "fields" in load_json:
                fields = load_json["fields"]
                if "summary" in fields:
                    data["title"] = (
                        data["title"]
                        + fields["summary"]
                        + (f" (spx: {data['translation']})" if data.get("translation", False) else "")
                    )
                if "issuetype" in fields:
                    data["type"] = fields["issuetype"]["name"]
                if "status" in fields:
                    data["status"] = fields["status"]["name"]
                if "project" in fields:
                    data["project"] = fields["project"]["name"]
                if "resolution" in fields:
                    data["resolution"] = (
                        fields["resolution"]["name"]
                        if fields["resolution"]
                        else msg.t("bugtracker.message.resolution.unresolved")
                    )
                # 漏洞未关联版本时 versions 字段为空列表，仅检查键是否存在会在读取首尾元素时抛出 IndexError。
                if fields.get("versions"):
                    versions = fields["versions"]
                    verlist = []
                    for item in versions[:]:
                        verlist.append(item["name"])
                    if verlist[0] == verlist[-1]:
                        data["version"] = msg.t("bugtracker.message.field.version", version=verlist[0])
                    else:
                        data["version"] = msg.t(
                            "bugtracker.message.field.versions",
                            start=verlist[0],
                            end=verlist[-1],
                        )
                data["link"] = f"https://bugs.mojang.com/browse/{id_.split('-', 1)[0]}/issues/" + id_
                if "customfield_12200" in fields:
                    if fields["customfield_12200"]:
                        data["priority"] = msg.t(
                            "bugtracker.message.field.mojang_priority",
                            priority=fields["customfield_12200"]["value"],
                        )
                if "priority" in fields:
                    if fields["priority"]:
                        data["priority"] = msg.t(
                            "bugtracker.message.field.priority",
                            priority=fields["priority"]["name"],
                        )
                if "fixVersions" in fields:
                    if data["status"] == "Resolved":
                        if fields["fixVersions"]:
                            data["fixversion"] = fields["fixVersions"][0]["name"]
    issue_link = None
    msglist = []
    if errmsg:
        msglist.append(errmsg)
    else:
        if title := data.get("title", ""):
            msglist.append(title)
        if type_ := data.get("type", ""):
            status_ = data.get("status", False)
            if status_ in ["Open", "Resolved"]:
                msglist.append(msg.t("bugtracker.message.field.type_status", type=type_, status=status_))
            else:
                msglist.append(msg.t("bugtracker.message.field.type", type=type_))
        if project := data.get("project", ""):
            msglist.append(msg.t("bugtracker.message.field.project", project=project))
        if status_ := data.get("status", ""):
            if status_ not in ["Open", "Resolved"]:
                msglist.append(msg.t("bugtracker.message.field.status", status=status_))
        if priority := data.get("priority", False):
            msglist.append(priority)
        if resolution := data.get("resolution", ""):
            msglist.append(msg.t("bugtracker.message.field.resolution", resolution=resolution))
        if fixversion := data.get("fixversion", ""):
            msglist.append(msg.t("bugtracker.message.field.fixed_version", version=fixversion))
        if version := data.get("version", False):
            msglist.append(version)
        if link := data.get("link", False):
            issue_link = link
    return Plain("\n".join(msglist)), issue_link
