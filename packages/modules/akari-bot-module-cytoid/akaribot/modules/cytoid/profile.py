import orjson

from akaribot.core.api import Bot, ActionText, I18NContext, Image, get_url
from akaribot.modules.cytoid.database.models import CytoidBindInfo


async def cytoid_profile(msg: Bot.MessageSession, username):
    if username:
        query_id = username.lower()
    else:
        bind_info = await CytoidBindInfo.get_by_sender_id(msg, create=False)
        if not bind_info:
            await msg.finish(
                I18NContext(
                    "cytoid.message.user_unbound",
                    cmd=ActionText(f"{msg.session_info.prefixes[0]}cytoid bind"),
                )
            )
        query_id = bind_info.username
    profile_url = f"http://services.cytoid.io/profile/{query_id}"
    try:
        profile = orjson.loads(await get_url(profile_url, 200))
    except ValueError as e:
        if str(e).startswith("404"):
            await msg.finish(I18NContext("cytoid.message.user_not_found"))
        else:
            raise e
    uid = profile.get("user", {}).get("uid", "")
    nick = profile.get("user", {}).get("name", "")
    avatar = profile.get("user", {}).get("avatar", {}).get("large", "")
    exp = profile.get("exp", {})
    basic_exp = exp.get("basicExp", 0)
    level_exp = exp.get("levelExp", 0)
    total_exp = exp.get("totalExp", 0)
    current_level = exp.get("currentLevel", 0)
    next_level_exp = exp.get("nextLevelExp", 0)
    rating = profile.get("rating", 0)
    grade: dict = profile.get("grade", {})
    grade_t = []
    max_ = grade.get("MAX")
    if max_:
        grade_t.append(f"MAX: {max_}")
    sss = grade.get("SSS")
    if sss:
        grade_t.append(f"SSS: {sss}")
    ss = grade.get("SS")
    if ss:
        grade_t.append(f"SS: {ss}")
    s = grade.get("S")
    if s:
        grade_t.append(f"S: {s}")
    aa = grade.get("AA")
    if aa:
        grade_t.append(f"AA: {aa}")
    a = grade.get("A")
    if a:
        grade_t.append(f"A: {a}")
    b = grade.get("B")
    if b:
        grade_t.append(f"B: {b}")
    c = grade.get("C")
    if c:
        grade_t.append(f"C: {c}")
    d = grade.get("D")
    if d:
        grade_t.append(f"D: {d}")
    f = grade.get("F")
    if f:
        grade_t.append(f"F: {f}")
    lines = [Image(avatar), I18NContext("cytoid.message.profile.uid", uid=uid)]
    if nick:
        lines.append(I18NContext("cytoid.message.profile.nickname", nickname=nick))
    lines.extend(
        [
            I18NContext("cytoid.message.profile.basic_exp", exp=basic_exp),
            I18NContext("cytoid.message.profile.level_exp", exp=level_exp),
            I18NContext("cytoid.message.profile.total_exp", exp=total_exp),
            I18NContext("cytoid.message.profile.current_level", level=current_level),
            I18NContext("cytoid.message.profile.next_level_exp", exp=next_level_exp),
            I18NContext("cytoid.message.profile.rating", rating=f"{float(rating):.2f}"),
            I18NContext("cytoid.message.profile.grade", grade=", ".join(grade_t)),
        ]
    )
    await msg.finish(lines)
