"""构造无法录制的测试 Fixture，并写入所属成员包的 tests/fixtures/ 目录。"""

import json
from pathlib import Path

from akaribot.testing.mock.webrender import save_webrender_fixture

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULES_ROOT = REPO_ROOT / "packages" / "modules"

MINECRAFT_NEWS_URL = (
    "https://www.minecraft.net/content/minecraftnet/language-masters/en-us/"
    "jcr:content/root/container/image_grid_a_copy_64.articles.page-1.json"
)

# minecraft_news 逐条读取 default_tile 中的 title、sub_header、image.imageURL 与 article_url。
MINECRAFT_NEWS_PAYLOAD = {
    "article_grid": [
        {
            "default_tile": {
                "title": "Test Article Alpha",
                "sub_header": "A synthetic entry used by the scheduled task test.",
                "image": {"imageURL": "/content/test-alpha.png"},
            },
            "article_url": "/en-us/article/test-alpha",
        },
        {
            "default_tile": {
                "title": "Test Article Beta",
                "sub_header": "A second synthetic entry to cover multi-item handling.",
                "image": {"imageURL": "/content/test-beta.png"},
            },
            "article_url": "/en-us/article/test-beta",
        },
    ]
}

# mcv_rss 的 get_article 仅从页面中提取首个 h1 作为标题，并以 `"404"` 判定页面不存在。
MCV_ARTICLE_TEMPLATE = (
    "<!DOCTYPE html><html><head><title>{title}</title></head>"
    "<body><h1>{title}</h1><p>Synthetic changelog body.</p></body></html>"
)

# minecraft_news 读取图片链接后调用 get_raw 获取图片内容，Fixture 按 URL 匹配即可满足要求。
NEWS_IMAGE_URLS = [
    "https://www.minecraft.net/content/test-alpha.png",
    "https://www.minecraft.net/content/test-beta.png",
]

# 需要预置变更日志 Fixture 的版本号。线上发布新版本后需要同步更新，
# 缺失时 mcv_rss 无法获取文章标题，但版本推送检查仍可正常执行。
MCV_VERSIONS = ("26.2", "26.3-snapshot-6")

# 稳定失败的外部端点。录制工具仅保存成功响应，未录制时此类请求会发起真实网络请求，
# 受重试、超时及外部服务状态波动影响。此处固定记录真实状态码，使模块进入与线上一致的错误分支。
NEGATIVE_RESPONSES = [
    # 该推文不存在，接口稳定返回 404，模块据此提示“未找到推文”。
    (
        "https://react-tweet.vercel.app/api/tweet/1",
        404,
        "Not Found",
        MODULES_ROOT / "akari-bot-module-tweet" / "tests" / "fixtures" / "http",
    ),
    # 皮肤渲染服务源站长期不可用，Cloudflare 返回 521。
    (
        "https://crafatar.com/renders/body/069a79f444e94726a5befca90e38aaf5?overlay",
        521,
        "",
        MODULES_ROOT / "akari-bot-module-mcplayer" / "tests" / "fixtures" / "http",
    ),
    # 基岩版查询接口无响应，使用 502 状态码模拟其超时后的响应表现。
    (
        "http://motd.wd-api.com/v1/bedrock?host=mc.hypixel.net&port=19132",
        502,
        "",
        MODULES_ROOT / "akari-bot-module-mcserver" / "tests" / "fixtures" / "http",
    ),
]

MINECRAFT_NEWS_FIXTURE_DIR = MODULES_ROOT / "akari-bot-module-minecraft_news" / "tests" / "fixtures" / "webrender"
MCV_RSS_FIXTURE_DIR = MODULES_ROOT / "akari-bot-module-mcv_rss" / "tests" / "fixtures" / "webrender"


def build():
    """生成全部合成 Fixture 并写入对应成员包的测试数据目录。"""
    saved = []

    from akaribot.testing.mock.fixtures import save_fixture

    for url, status, text, fixture_dir in NEGATIVE_RESPONSES:
        saved.append(save_fixture(url=url, status_code=status, text=text, method="GET", fixture_dir=fixture_dir))

    saved.append(
        save_webrender_fixture(
            MINECRAFT_NEWS_URL,
            json.dumps(MINECRAFT_NEWS_PAYLOAD, ensure_ascii=False),
            fixture_dir=MINECRAFT_NEWS_FIXTURE_DIR,
        )
    )

    for url in NEWS_IMAGE_URLS:
        saved.append(save_webrender_fixture(url, "synthetic-image-bytes", fixture_dir=MINECRAFT_NEWS_FIXTURE_DIR))

    # 变更日志的 URL 由模块自身推导，此处直接复用其实现，避免规则不一致。
    from akaribot.modules.mcv_rss import get_changelog_url

    for version in MCV_VERSIONS:
        link = get_changelog_url(version)
        if not link:
            print(f"  skipped {version}: 无法推导变更日志地址")
            continue
        saved.append(
            save_webrender_fixture(
                link,
                MCV_ARTICLE_TEMPLATE.format(title=f"Minecraft {version}"),
                fixture_dir=MCV_RSS_FIXTURE_DIR,
            )
        )

    for path in saved:
        print(f"  built {path.relative_to(REPO_ROOT)}")
    print(f"\nBuilt {len(saved)} synthetic fixtures ({len(NEGATIVE_RESPONSES)} HTTP, rest WebRender).")


if __name__ == "__main__":
    build()
