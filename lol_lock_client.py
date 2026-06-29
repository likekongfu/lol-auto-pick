"""
LOL 锁英雄桌面客户端。

功能：
- 下拉选择模式：人机、匹配、海克斯大乱斗。
- 人机/匹配：选择一个目标英雄，轮到自己时自动锁定。
- 海克斯大乱斗：手动维护英雄优先级列表，自动监听当前英雄和上方备选池。
- 使用 LOL 客户端本地 LCU API，自动读取端口和鉴权 token。

运行：
    python lol_lock_client.py
"""

from __future__ import annotations

import base64
import json
import os
import queue
import re
import ssl
import subprocess
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


# LCU 使用自签名证书，本地 HTTPS 请求需要关闭证书校验。
SSL_CONTEXT = ssl._create_unverified_context()

# 人机和匹配模式默认目标英雄。11 是 Master Yi。
DEFAULT_TARGET_CHAMPION_ID = 11

# 大乱斗轮询间隔。数值越小反应越快，但请求更频繁。
DEFAULT_ARAM_INTERVAL = 0.3

# 普通选人轮询间隔。
DEFAULT_NORMAL_INTERVAL = 0.2

# 灰头像或不可交换阶段，备选池交换失败时的日志节流间隔。
SWAP_FAILURE_LOG_INTERVAL = 3.0

# 本地配置文件。放在用户目录，重新打包 exe 也不会丢配置。
CONFIG_PATH = Path(os.getenv("APPDATA") or Path.home()) / "LOLLockClient" / "config.json"


# Riot Data Dragon 16.12.1 英雄 ID 到英文名映射。
# 日志和下拉框使用这个字典显示英雄名。
CHAMPION_NAMES = {
    1: "Annie",
    2: "Olaf",
    3: "Galio",
    4: "Twisted Fate",
    5: "Xin Zhao",
    6: "Urgot",
    7: "LeBlanc",
    8: "Vladimir",
    9: "Fiddlesticks",
    10: "Kayle",
    11: "Master Yi",
    12: "Alistar",
    13: "Ryze",
    14: "Sion",
    15: "Sivir",
    16: "Soraka",
    17: "Teemo",
    18: "Tristana",
    19: "Warwick",
    20: "Nunu & Willump",
    21: "Miss Fortune",
    22: "Ashe",
    23: "Tryndamere",
    24: "Jax",
    25: "Morgana",
    26: "Zilean",
    27: "Singed",
    28: "Evelynn",
    29: "Twitch",
    30: "Karthus",
    31: "Cho'Gath",
    32: "Amumu",
    33: "Rammus",
    34: "Anivia",
    35: "Shaco",
    36: "Dr. Mundo",
    37: "Sona",
    38: "Kassadin",
    39: "Irelia",
    40: "Janna",
    41: "Gangplank",
    42: "Corki",
    43: "Karma",
    44: "Taric",
    45: "Veigar",
    48: "Trundle",
    50: "Swain",
    51: "Caitlyn",
    53: "Blitzcrank",
    54: "Malphite",
    55: "Katarina",
    56: "Nocturne",
    57: "Maokai",
    58: "Renekton",
    59: "Jarvan IV",
    60: "Elise",
    61: "Orianna",
    62: "Wukong",
    63: "Brand",
    64: "Lee Sin",
    67: "Vayne",
    68: "Rumble",
    69: "Cassiopeia",
    72: "Skarner",
    74: "Heimerdinger",
    75: "Nasus",
    76: "Nidalee",
    77: "Udyr",
    78: "Poppy",
    79: "Gragas",
    80: "Pantheon",
    81: "Ezreal",
    82: "Mordekaiser",
    83: "Yorick",
    84: "Akali",
    85: "Kennen",
    86: "Garen",
    89: "Leona",
    90: "Malzahar",
    91: "Talon",
    92: "Riven",
    96: "Kog'Maw",
    98: "Shen",
    99: "Lux",
    101: "Xerath",
    102: "Shyvana",
    103: "Ahri",
    104: "Graves",
    105: "Fizz",
    106: "Volibear",
    107: "Rengar",
    110: "Varus",
    111: "Nautilus",
    112: "Viktor",
    113: "Sejuani",
    114: "Fiora",
    115: "Ziggs",
    117: "Lulu",
    119: "Draven",
    120: "Hecarim",
    121: "Kha'Zix",
    122: "Darius",
    126: "Jayce",
    127: "Lissandra",
    131: "Diana",
    133: "Quinn",
    134: "Syndra",
    136: "Aurelion Sol",
    141: "Kayn",
    142: "Zoe",
    143: "Zyra",
    145: "Kai'Sa",
    147: "Seraphine",
    150: "Gnar",
    154: "Zac",
    157: "Yasuo",
    161: "Vel'Koz",
    163: "Taliyah",
    164: "Camille",
    166: "Akshan",
    200: "Bel'Veth",
    201: "Braum",
    202: "Jhin",
    203: "Kindred",
    221: "Zeri",
    222: "Jinx",
    223: "Tahm Kench",
    233: "Briar",
    234: "Viego",
    235: "Senna",
    236: "Lucian",
    238: "Zed",
    240: "Kled",
    245: "Ekko",
    246: "Qiyana",
    254: "Vi",
    266: "Aatrox",
    267: "Nami",
    268: "Azir",
    350: "Yuumi",
    360: "Samira",
    412: "Thresh",
    420: "Illaoi",
    421: "Rek'Sai",
    427: "Ivern",
    429: "Kalista",
    432: "Bard",
    497: "Rakan",
    498: "Xayah",
    516: "Ornn",
    517: "Sylas",
    518: "Neeko",
    523: "Aphelios",
    526: "Rell",
    555: "Pyke",
    711: "Vex",
    777: "Yone",
    799: "Ambessa",
    800: "Mel",
    804: "Yunara",
    875: "Sett",
    876: "Lillia",
    887: "Gwen",
    888: "Renata Glasc",
    893: "Aurora",
    895: "Nilah",
    897: "K'Sante",
    901: "Smolder",
    902: "Milio",
    904: "Zaahen",
    910: "Hwei",
    950: "Naafiri",
}

CHAMPION_CN_NAMES = {
    1: "黑暗之女",
    2: "狂战士",
    3: "正义巨像",
    4: "卡牌大师",
    5: "德邦总管",
    6: "无畏战车",
    7: "诡术妖姬",
    8: "猩红收割者",
    9: "远古恐惧",
    10: "正义天使",
    11: "无极剑圣",
    12: "牛头酋长",
    13: "符文法师",
    14: "亡灵战神",
    15: "战争女神",
    16: "众星之子",
    17: "迅捷斥候",
    18: "麦林炮手",
    19: "祖安怒兽",
    20: "雪原双子",
    21: "赏金猎人",
    22: "寒冰射手",
    23: "蛮族之王",
    24: "武器大师",
    25: "堕落天使",
    26: "时光守护者",
    27: "炼金术士",
    28: "痛苦之拥",
    29: "瘟疫之源",
    30: "死亡颂唱者",
    31: "虚空恐惧",
    32: "殇之木乃伊",
    33: "披甲龙龟",
    34: "冰晶凤凰",
    35: "恶魔小丑",
    36: "祖安狂人",
    37: "琴瑟仙女",
    38: "虚空行者",
    39: "刀锋舞者",
    40: "风暴之怒",
    41: "海洋之灾",
    42: "英勇投弹手",
    43: "天启者",
    44: "瓦洛兰之盾",
    45: "邪恶小法师",
    48: "巨魔之王",
    50: "诺克萨斯统领",
    51: "皮城女警",
    53: "蒸汽机器人",
    54: "熔岩巨兽",
    55: "不祥之刃",
    56: "永恒梦魇",
    57: "扭曲树精",
    58: "荒漠屠夫",
    59: "德玛西亚皇子",
    60: "蜘蛛女皇",
    61: "发条魔灵",
    62: "齐天大圣",
    63: "复仇焰魂",
    64: "盲僧",
    67: "暗夜猎手",
    68: "机械公敌",
    69: "魔蛇之拥",
    72: "水晶先锋",
    74: "大发明家",
    75: "沙漠死神",
    76: "狂野女猎手",
    77: "兽灵行者",
    78: "圣锤之毅",
    79: "酒桶",
    80: "不屈之枪",
    81: "探险家",
    82: "铁铠冥魂",
    83: "牧魂人",
    84: "离群之刺",
    85: "狂暴之心",
    86: "德玛西亚之力",
    89: "曙光女神",
    90: "虚空先知",
    91: "刀锋之影",
    92: "放逐之刃",
    96: "深渊巨口",
    98: "暮光之眼",
    99: "光辉女郎",
    101: "远古巫灵",
    102: "龙血武姬",
    103: "九尾妖狐",
    104: "法外狂徒",
    105: "潮汐海灵",
    106: "不灭狂雷",
    107: "傲之追猎者",
    110: "惩戒之箭",
    111: "深海泰坦",
    112: "机械先驱",
    113: "北地之怒",
    114: "无双剑姬",
    115: "爆破鬼才",
    117: "仙灵女巫",
    119: "荣耀行刑官",
    120: "战争之影",
    121: "虚空掠夺者",
    122: "诺克萨斯之手",
    126: "未来守护者",
    127: "冰霜女巫",
    131: "皎月女神",
    133: "德玛西亚之翼",
    134: "暗黑元首",
    136: "铸星龙王",
    141: "影流之镰",
    142: "暮光星灵",
    143: "荆棘之兴",
    145: "虚空之女",
    147: "星籁歌姬",
    150: "迷失之牙",
    154: "生化魔人",
    157: "疾风剑豪",
    161: "虚空之眼",
    163: "岩雀",
    164: "青钢影",
    166: "影哨",
    200: "虚空女皇",
    201: "弗雷尔卓德之心",
    202: "戏命师",
    203: "永猎双子",
    221: "祖安花火",
    222: "暴走萝莉",
    223: "河流之王",
    233: "百裂冥犬",
    234: "破败之王",
    235: "涤魂圣枪",
    236: "圣枪游侠",
    238: "影流之主",
    240: "暴怒骑士",
    245: "时间刺客",
    246: "元素女皇",
    254: "皮城执法官",
    266: "暗裔剑魔",
    267: "唤潮鲛姬",
    268: "沙漠皇帝",
    350: "魔法猫咪",
    360: "沙漠玫瑰",
    412: "魂锁典狱长",
    420: "海兽祭司",
    421: "虚空遁地兽",
    427: "翠神",
    429: "复仇之矛",
    432: "星界游神",
    497: "幻翎",
    498: "逆羽",
    516: "山隐之焰",
    517: "解脱者",
    518: "万花通灵",
    523: "残月之肃",
    526: "镕铁少女",
    555: "血港鬼影",
    711: "愁云使者",
    777: "封魔剑魂",
    799: "铁血狼母",
    800: "流光镜影",
    804: "Yunara",
    875: "腕豪",
    876: "含羞蓓蕾",
    887: "灵罗娃娃",
    888: "炼金男爵",
    893: "双界灵兔",
    895: "不羁之悦",
    897: "纳祖芒荣耀",
    901: "炽炎雏龙",
    902: "明烛",
    904: "Zaahen",
    910: "异画师",
    950: "纳亚菲利",
}


def champion_name(champion_id: int | None) -> str:
    """返回界面显示用英雄名：优先中文，缺失时回退英文。"""

    if not champion_id:
        return "None"
    return CHAMPION_CN_NAMES.get(champion_id) or CHAMPION_NAMES.get(champion_id, "Unknown")


def pinyin_initial(text: str) -> str:
    """根据中文首字生成拼音首字母，用于下拉框排序。"""

    if not text:
        return "#"

    first_char = text[0]
    if first_char.isascii():
        return first_char.upper()

    try:
        signed_code = int.from_bytes(first_char.encode("gbk"), "big") - 65536
    except UnicodeEncodeError:
        return "#"

    ranges = [
        (-20319, "A"),
        (-20283, "B"),
        (-19775, "C"),
        (-19218, "D"),
        (-18710, "E"),
        (-18526, "F"),
        (-18239, "G"),
        (-17922, "H"),
        (-17417, "J"),
        (-16474, "K"),
        (-16212, "L"),
        (-15640, "M"),
        (-15165, "N"),
        (-14922, "O"),
        (-14914, "P"),
        (-14630, "Q"),
        (-14149, "R"),
        (-14090, "S"),
        (-13318, "T"),
        (-12838, "W"),
        (-12556, "X"),
        (-11847, "Y"),
        (-11055, "Z"),
    ]
    for index, (start, letter) in enumerate(ranges):
        end = ranges[index + 1][0] if index + 1 < len(ranges) else 0
        if start <= signed_code < end:
            return letter
    return "#"


def champion_sort_key(champion_id: int) -> tuple[str, str, int]:
    """按中文名拼音首字母、英雄名、英雄 ID 排序。"""

    name = champion_name(champion_id)
    return (pinyin_initial(name), name, champion_id)


def champion_label(champion_id: int | None) -> str:
    """把英雄 ID 格式化成“ID(英雄名)”形式，方便日志阅读。"""

    if not champion_id:
        return "0(None)"
    return f"{champion_id}({champion_name(champion_id)})"


def champion_list_label(champion_ids: list[int] | set[int] | tuple[int, ...]) -> str:
    """把一组英雄 ID 格式化成可读列表。"""

    return "[" + ", ".join(champion_label(champion_id) for champion_id in sorted(champion_ids)) + "]"


def champion_option(champion_id: int) -> str:
    """生成下拉框选项文本，例如 234 - Viego。"""

    return f"{champion_id} - {champion_name(champion_id)}"


def parse_champion_option(value: str) -> int:
    """从下拉框文本中解析英雄 ID。"""

    match = re.match(r"\s*(\d+)", value)
    if not match:
        raise ValueError(f"无法解析英雄：{value}")
    return int(match.group(1))


def all_champion_options() -> list[str]:
    """返回按英雄名排序的所有下拉框选项。"""

    return [champion_option(champion_id) for champion_id in sorted(CHAMPION_NAMES, key=champion_sort_key)]


@dataclass(frozen=True)
class LcuAuth:
    """保存连接 LCU 所需的端口和 token。"""

    port: int
    token: str

    @property
    def base_url(self) -> str:
        """返回 LCU 本地 HTTPS API 根地址。"""

        return f"https://127.0.0.1:{self.port}"

    @property
    def basic_auth_header(self) -> str:
        """生成 Basic Auth 请求头。"""

        raw = f"riot:{self.token}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")


class LcuClient:
    """封装 GUI 客户端需要用到的 LCU API。"""

    def __init__(self, auth: LcuAuth, timeout: float = 3.0) -> None:
        """初始化 LCU 客户端。"""

        self.auth = auth
        self.timeout = timeout

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        """发送 LCU 请求，并自动解析 JSON 响应。"""

        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(
            self.auth.base_url + path,
            data=data,
            headers={
                "Authorization": self.auth.basic_auth_header,
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "lol-lock-client",
            },
            method=method.upper(),
        )

        try:
            with urlopen(req, timeout=self.timeout, context=SSL_CONTEXT) as resp:
                raw = resp.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LCU 请求失败：{method} {path} -> HTTP {exc.code} {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"无法连接 LCU：{exc.reason}") from exc

        if not raw:
            return None

        text = raw.decode("utf-8", errors="replace")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def get_gameflow_phase(self) -> str | None:
        """读取客户端当前流程阶段，例如 Lobby、ChampSelect、InProgress。"""

        try:
            phase = self.request("GET", "/lol-gameflow/v1/gameflow-phase")
        except RuntimeError:
            return None
        return phase if isinstance(phase, str) else None

    def get_gameflow_session(self) -> dict[str, Any] | None:
        """读取 gameflow 会话，用于获取队列描述。"""

        try:
            data = self.request("GET", "/lol-gameflow/v1/session")
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                return None
            raise
        return data if isinstance(data, dict) else None

    def get_champ_select_session(self) -> dict[str, Any] | None:
        """读取选人会话；不在选人阶段时返回 None。"""

        try:
            data = self.request("GET", "/lol-champ-select/v1/session")
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                return None
            raise
        return data if isinstance(data, dict) else None

    def get_pickable_champion_ids(self) -> set[int]:
        """读取普通选人模式当前可选英雄 ID。"""

        try:
            data = self.request("GET", "/lol-champ-select/v1/pickable-champion-ids")
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                return set()
            raise

        if not isinstance(data, list):
            return set()
        return {champion_id for champion_id in data if isinstance(champion_id, int) and champion_id > 0}

    def swap_from_bench(self, champion_id: int) -> None:
        """大乱斗从上方备选池交换英雄。"""

        self.request("POST", f"/lol-champ-select/v1/session/bench/swap/{champion_id}")

    def lock_action(self, action_id: int, champion_id: int) -> None:
        """提交 pick action 并锁定指定英雄。"""

        self.request(
            "PATCH",
            f"/lol-champ-select/v1/session/actions/{action_id}",
            {"championId": champion_id, "completed": True},
        )


def parse_lcu_lockfile(lockfile: Path) -> LcuAuth | None:
    """从 lockfile 解析 LCU 端口和 token。"""

    if not lockfile.is_file():
        return None

    parts = lockfile.read_text(encoding="utf-8", errors="ignore").strip().split(":")
    if len(parts) < 5:
        return None

    try:
        return LcuAuth(port=int(parts[2]), token=parts[3])
    except ValueError:
        return None


def iter_common_lockfiles() -> list[Path]:
    """列出常见 LOL 安装目录里的 lockfile 候选路径。"""

    candidates: list[Path] = []
    for drive in ("C", "D", "E", "F"):
        root = Path(f"{drive}:/")
        candidates.extend(
            [
                root / "Riot Games" / "League of Legends" / "lockfile",
                root / "League of Legends" / "lockfile",
                root / "LOL" / "lockfile",
                root / "英雄联盟" / "lockfile",
                root / "英雄联盟" / "LeagueClient" / "lockfile",
                root / "腾讯游戏" / "英雄联盟" / "LeagueClient" / "lockfile",
                root / "WeGameApps" / "英雄联盟" / "LeagueClient" / "lockfile",
                root / "Program Files" / "Riot Games" / "League of Legends" / "lockfile",
                root / "Program Files (x86)" / "Riot Games" / "League of Legends" / "lockfile",
            ]
        )
    return candidates


def find_lcu_auth_from_lockfile(lockfile_path: str | None = None) -> LcuAuth | None:
    """优先尝试通过 lockfile 获取 LCU 鉴权。"""

    candidates = []
    if lockfile_path:
        candidates.append(Path(lockfile_path).expanduser())
    candidates.extend(iter_common_lockfiles())

    for candidate in candidates:
        auth = parse_lcu_lockfile(candidate)
        if auth:
            return auth
    return None


def find_lcu_auth_from_process() -> LcuAuth | None:
    """从 LeagueClientUx 进程命令行读取端口和 token。"""

    commands = [
        (
            "Get-CimInstance Win32_Process "
            "| Where-Object { $_.Name -in @('LeagueClientUx.exe','LeagueClientUx') } "
            "| Select-Object -ExpandProperty CommandLine"
        ),
        (
            "Get-WmiObject Win32_Process "
            "| Where-Object { $_.Name -in @('LeagueClientUx.exe','LeagueClientUx') } "
            "| Select-Object -ExpandProperty CommandLine"
        ),
    ]

    output = ""
    for command in commands:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        output += "\n" + (result.stdout or "") + "\n" + (result.stderr or "")

    port_match = re.search(r"--app-port=(\d+)", output)
    token_match = re.search(r"--remoting-auth-token=([\w-]+)", output)
    if port_match and token_match:
        return LcuAuth(port=int(port_match.group(1)), token=token_match.group(1))
    return None


def find_lcu_auth(lockfile_path: str | None = None) -> LcuAuth:
    """按 lockfile、进程命令行的顺序查找 LCU 鉴权。"""

    auth = find_lcu_auth_from_lockfile(lockfile_path)
    if auth:
        return auth

    auth = find_lcu_auth_from_process()
    if auth:
        return auth

    raise RuntimeError("未找到 LCU 连接信息。请确认 LOL 客户端已启动，或以管理员权限运行。")


def get_local_player_cell_id(session: dict[str, Any]) -> int | None:
    """读取本机玩家在选人会话中的 cellId。"""

    value = session.get("localPlayerCellId")
    return value if isinstance(value, int) else None


def get_local_player(session: dict[str, Any]) -> dict[str, Any] | None:
    """从 myTeam 里找到本机玩家对象。"""

    cell_id = get_local_player_cell_id(session)
    if cell_id is None:
        return None

    for player in session.get("myTeam", []):
        if player.get("cellId") == cell_id:
            return player
    return None


def get_pick_action(session: dict[str, Any]) -> dict[str, Any] | None:
    """找到本机玩家尚未完成的 pick 动作。"""

    cell_id = get_local_player_cell_id(session)
    if cell_id is None:
        return None

    for action_group in session.get("actions", []):
        for action in action_group:
            if (
                action.get("actorCellId") == cell_id
                and action.get("type") == "pick"
                and not action.get("completed", False)
            ):
                return action
    return None


def get_bench_champion_ids(session: dict[str, Any]) -> set[int]:
    """读取大乱斗上方备选池英雄 ID。"""

    champion_ids: set[int] = set()
    for champion_id in session.get("benchChampionIds", []):
        if isinstance(champion_id, int) and champion_id > 0:
            champion_ids.add(champion_id)

    for champion in session.get("benchChampions", []):
        if isinstance(champion, dict):
            champion_id = champion.get("championId")
            if isinstance(champion_id, int) and champion_id > 0:
                champion_ids.add(champion_id)
    return champion_ids


def get_aram_available_champion_ids(session: dict[str, Any]) -> set[int]:
    """汇总大乱斗当前可操作英雄：自己身上的英雄 + 上方备选池。"""

    champion_ids = get_bench_champion_ids(session)
    local_player = get_local_player(session)
    if local_player:
        current_id = local_player.get("championId")
        if isinstance(current_id, int) and current_id > 0:
            champion_ids.add(current_id)
    return champion_ids


def choose_priority_champion(available_ids: set[int], priorities: list[int]) -> int | None:
    """根据用户设置的优先级列表，从当前可用池里选择最高优先级英雄。"""

    for champion_id in priorities:
        if champion_id in available_ids:
            return champion_id
    return None


def describe_gameflow(client: LcuClient) -> str:
    """返回当前客户端流程、队列 ID 和队列描述。"""

    phase = client.get_gameflow_phase() or "unknown"
    session = client.get_gameflow_session() or {}
    queue_data = session.get("gameData", {}).get("queue", {})
    queue_id = queue_data.get("id", "unknown")
    queue_desc = queue_data.get("description") or queue_data.get("name") or "unknown queue"
    return f"phase={phase}, queue={queue_id}, description={queue_desc}"


class AutoPickWorker:
    """后台工作线程，负责持续调用 LCU 完成自动选英雄。"""

    def __init__(
        self,
        mode: str,
        target_champion_id: int | None,
        aram_priorities: list[int],
        lockfile_path: str | None,
        logger: Callable[[str], None],
        stop_event: threading.Event,
    ) -> None:
        """保存 GUI 传入的模式、目标英雄、优先级和停止信号。"""

        self.mode = mode
        self.target_champion_id = target_champion_id
        self.aram_priorities = aram_priorities
        self.lockfile_path = lockfile_path
        self.logger = logger
        self.stop_event = stop_event
        self.last_swap_failure: dict[int, float] = {}

    def run(self) -> None:
        """线程入口：连接 LCU 后按模式进入对应监听循环。"""

        try:
            auth = find_lcu_auth(self.lockfile_path)
            client = LcuClient(auth)
            self.logger(f"已连接 LCU：port={auth.port}")
            self.logger(describe_gameflow(client))

            if self.mode == "海克斯大乱斗":
                self.run_aram(client)
            elif self.mode in {"人机", "匹配"}:
                if self.target_champion_id is None:
                    raise RuntimeError("请先选择目标英雄。")
                self.run_normal(client, self.target_champion_id)
            else:
                raise RuntimeError(f"未知模式：{self.mode}")
        except Exception as exc:
            self.logger(f"运行失败：{exc}")

    def run_normal(self, client: LcuClient, champion_id: int) -> None:
        """人机/匹配模式：监听普通选人可选池，轮到自己时锁定目标英雄。"""

        self.logger(f"{self.mode}目标英雄：{champion_label(champion_id)}")
        while not self.stop_event.is_set():
            phase = client.get_gameflow_phase()
            if phase in {"GameStart", "InProgress"}:
                self.logger(f"已进入游戏阶段 {phase}，停止监听。")
                return

            session = client.get_champ_select_session()
            if not session:
                self.logger(f"等待进入选人... {describe_gameflow(client)}")
                self.stop_event.wait(DEFAULT_NORMAL_INTERVAL)
                continue

            pickable_ids = client.get_pickable_champion_ids()
            if champion_id not in pickable_ids:
                self.logger(f"目标暂不可选：{champion_label(champion_id)}")
                self.stop_event.wait(DEFAULT_NORMAL_INTERVAL)
                continue

            pick_action = get_pick_action(session)
            if not pick_action:
                self.logger("未找到可用 pick 动作，可能还没轮到你或已经锁定。")
                self.stop_event.wait(DEFAULT_NORMAL_INTERVAL)
                continue

            client.lock_action(int(pick_action["id"]), champion_id)
            self.logger(f"已锁定：{champion_label(champion_id)}")
            return

    def run_aram(self, client: LcuClient) -> None:
        """海克斯大乱斗：按用户优先级监听当前英雄和备选池。"""

        if not self.aram_priorities:
            raise RuntimeError("请先添加至少一个大乱斗优先英雄。")

        self.logger(f"大乱斗优先级：{champion_list_label(self.aram_priorities)}")
        last_pool: tuple[int, ...] | None = None
        seen_session = False

        while not self.stop_event.is_set():
            phase = client.get_gameflow_phase()
            if phase in {"GameStart", "InProgress"}:
                self.logger(f"已进入游戏阶段 {phase}，停止监听。")
                return

            session = client.get_champ_select_session()
            if not session:
                if seen_session:
                    self.logger("选人阶段已结束。")
                    return
                self.logger(f"等待进入大乱斗选人... {describe_gameflow(client)}")
                self.stop_event.wait(DEFAULT_ARAM_INTERVAL)
                continue

            seen_session = True
            available_ids = get_aram_available_champion_ids(session)
            pool = tuple(sorted(available_ids))
            if pool != last_pool:
                self.logger(f"英雄池刷新：{champion_list_label(pool)}")
                local_player = get_local_player(session)
                current_id = local_player.get("championId") if local_player else None
                self.logger(
                    f"当前英雄：{champion_label(current_id)}，"
                    f"备选池：{champion_list_label(get_bench_champion_ids(session))}"
                )
                last_pool = pool

            target_id = choose_priority_champion(available_ids, self.aram_priorities)
            if target_id is None:
                self.stop_event.wait(DEFAULT_ARAM_INTERVAL)
                continue

            self.try_aram_target(client, session, target_id)
            self.stop_event.wait(DEFAULT_ARAM_INTERVAL)

    def try_aram_target(self, client: LcuClient, session: dict[str, Any], target_id: int) -> None:
        """对大乱斗目标英雄执行交换或锁定。"""

        local_player = get_local_player(session)
        current_id = local_player.get("championId") if local_player else None
        bench_ids = get_bench_champion_ids(session)
        pick_action = get_pick_action(session)

        if target_id != current_id and target_id in bench_ids:
            self.try_swap_from_bench(client, target_id)
            return

        if not pick_action:
            return

        client.lock_action(int(pick_action["id"]), target_id)
        self.logger(f"已锁定：{champion_label(target_id)}")

    def try_swap_from_bench(self, client: LcuClient, target_id: int) -> None:
        """尝试从备选池交换英雄；灰头像不可交换时失败后继续等待。"""

        try:
            client.swap_from_bench(target_id)
            self.last_swap_failure.pop(target_id, None)
            self.logger(f"已从备选池交换：{champion_label(target_id)}")
        except RuntimeError as exc:
            now = time.monotonic()
            last_log = self.last_swap_failure.get(target_id, 0.0)
            if now - last_log >= SWAP_FAILURE_LOG_INTERVAL:
                self.logger(f"暂不可交换 {champion_label(target_id)}，继续等待。原因：{exc}")
                self.last_swap_failure[target_id] = now


class LolLockClientApp:
    """Tkinter 桌面界面，负责收集用户配置并启动后台线程。"""

    def __init__(self, root: tk.Tk) -> None:
        """创建界面控件、变量和日志队列。"""

        self.root = root
        self.root.title("LOL 锁英雄客户端")
        self.root.geometry("820x620")
        self.root.minsize(760, 560)

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.aram_priorities: list[int] = []

        self.mode_var = tk.StringVar(value="海克斯大乱斗")
        self.target_var = tk.StringVar(value=champion_option(DEFAULT_TARGET_CHAMPION_ID))
        self.aram_pick_var = tk.StringVar(value=champion_option(63))
        self.lockfile_var = tk.StringVar(value="")
        self.load_config()
        self.status_var = tk.StringVar(value="就绪")

        self.build_ui()
        self.refresh_aram_list()
        self.on_mode_changed()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.drain_log_queue)

    def load_config(self) -> None:
        """启动时读取上次保存的界面配置。"""

        try:
            if not CONFIG_PATH.is_file():
                return
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

            mode = data.get("mode")
            if isinstance(mode, str) and mode:
                self.mode_var.set(mode)

            target_id = data.get("target_champion_id")
            if isinstance(target_id, int) and target_id in CHAMPION_NAMES:
                self.target_var.set(champion_option(target_id))

            aram_pick_id = data.get("aram_pick_champion_id")
            if isinstance(aram_pick_id, int) and aram_pick_id in CHAMPION_NAMES:
                self.aram_pick_var.set(champion_option(aram_pick_id))

            lockfile_path = data.get("lockfile_path")
            if isinstance(lockfile_path, str):
                self.lockfile_var.set(lockfile_path)

            priorities = data.get("aram_priorities")
            if isinstance(priorities, list):
                self.aram_priorities = [
                    champion_id
                    for champion_id in priorities
                    if isinstance(champion_id, int) and champion_id in CHAMPION_NAMES
                ]
        except Exception:
            return

    def save_config(self) -> None:
        """把当前界面配置保存到本地 JSON 文件。"""

        try:
            target_id = parse_champion_option(self.target_var.get())
        except ValueError:
            target_id = DEFAULT_TARGET_CHAMPION_ID

        try:
            aram_pick_id = parse_champion_option(self.aram_pick_var.get())
        except ValueError:
            aram_pick_id = 63

        data = {
            "mode": self.mode_var.get(),
            "target_champion_id": target_id,
            "aram_pick_champion_id": aram_pick_id,
            "aram_priorities": self.aram_priorities,
            "lockfile_path": self.lockfile_var.get().strip(),
        }
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def on_close(self) -> None:
        """关闭窗口前保存配置，并通知后台线程停止。"""

        self.save_config()
        self.stop_event.set()
        self.root.destroy()

    def build_ui(self) -> None:
        """搭建主界面布局。"""

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)

        top = ttk.Frame(self.root, padding=12)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="游戏模式").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.mode_combo = ttk.Combobox(
            top,
            textvariable=self.mode_var,
            values=["海克斯大乱斗", "人机", "匹配"],
            state="readonly",
            width=18,
        )
        self.mode_combo.grid(row=0, column=1, sticky="w")
        self.mode_combo.bind("<<ComboboxSelected>>", lambda _event: self.on_mode_changed())

        ttk.Label(top, text="Lockfile 路径").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(10, 0))
        ttk.Entry(top, textvariable=self.lockfile_var).grid(row=1, column=1, sticky="ew", pady=(10, 0))
        ttk.Label(top, text="可留空，程序会自动查找").grid(row=1, column=2, sticky="w", padx=(8, 0), pady=(10, 0))

        self.target_frame = ttk.LabelFrame(self.root, text="人机 / 匹配目标", padding=12)
        self.target_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
        self.target_frame.columnconfigure(1, weight=1)
        ttk.Label(self.target_frame, text="目标英雄").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.target_combo = ttk.Combobox(
            self.target_frame,
            textvariable=self.target_var,
            values=all_champion_options(),
            state="readonly",
        )
        self.target_combo.grid(row=0, column=1, sticky="ew")
        self.target_combo.bind("<<ComboboxSelected>>", lambda _event: self.save_config())

        self.aram_frame = ttk.LabelFrame(self.root, text="海克斯大乱斗优先级", padding=12)
        self.aram_frame.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))
        self.aram_frame.columnconfigure(0, weight=1)
        self.aram_frame.rowconfigure(1, weight=1)

        add_row = ttk.Frame(self.aram_frame)
        add_row.grid(row=0, column=0, sticky="ew")
        add_row.columnconfigure(0, weight=1)
        self.aram_combo = ttk.Combobox(
            add_row,
            textvariable=self.aram_pick_var,
            values=all_champion_options(),
            state="readonly",
        )
        self.aram_combo.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.aram_combo.bind("<<ComboboxSelected>>", lambda _event: self.save_config())
        ttk.Button(add_row, text="添加", command=self.add_aram_champion).grid(row=0, column=1, padx=(0, 6))
        ttk.Button(add_row, text="删除", command=self.remove_aram_champion).grid(row=0, column=2, padx=(0, 6))
        ttk.Button(add_row, text="上移", command=lambda: self.move_aram_champion(-1)).grid(row=0, column=3, padx=(0, 6))
        ttk.Button(add_row, text="下移", command=lambda: self.move_aram_champion(1)).grid(row=0, column=4)

        self.aram_list = tk.Listbox(self.aram_frame, height=7, activestyle="dotbox")
        self.aram_list.grid(row=1, column=0, sticky="nsew", pady=(10, 0))

        controls = ttk.Frame(self.root, padding=(12, 0, 12, 10))
        controls.grid(row=3, column=0, sticky="ew")
        controls.columnconfigure(2, weight=1)
        self.start_button = ttk.Button(controls, text="启动", command=self.start_worker)
        self.start_button.grid(row=0, column=0, padx=(0, 8))
        self.stop_button = ttk.Button(controls, text="停止", command=self.stop_worker, state="disabled")
        self.stop_button.grid(row=0, column=1, padx=(0, 8))
        ttk.Label(controls, textvariable=self.status_var).grid(row=0, column=2, sticky="e")

        log_frame = ttk.LabelFrame(self.root, text="运行日志", padding=8)
        log_frame.grid(row=4, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.root.rowconfigure(4, weight=1)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=12, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scrollbar.set)

    def on_mode_changed(self) -> None:
        """模式切换时显示或隐藏对应配置区域。"""

        mode = self.mode_var.get()
        if mode == "海克斯大乱斗":
            self.target_frame.grid_remove()
            self.aram_frame.grid()
        else:
            self.aram_frame.grid_remove()
            self.target_frame.grid()
        self.save_config()

    def add_aram_champion(self) -> None:
        """把当前下拉框选中的英雄加入大乱斗优先级列表。"""

        champion_id = parse_champion_option(self.aram_pick_var.get())
        if champion_id in self.aram_priorities:
            messagebox.showinfo("提示", f"{champion_label(champion_id)} 已在列表中。")
            return
        self.aram_priorities.append(champion_id)
        self.refresh_aram_list()
        self.save_config()

    def remove_aram_champion(self) -> None:
        """删除大乱斗优先级列表里当前选中的英雄。"""

        selection = self.aram_list.curselection()
        if not selection:
            return
        index = selection[0]
        self.aram_priorities.pop(index)
        self.refresh_aram_list()
        self.save_config()

    def move_aram_champion(self, offset: int) -> None:
        """调整大乱斗优先级顺序，offset=-1 上移，offset=1 下移。"""

        selection = self.aram_list.curselection()
        if not selection:
            return
        index = selection[0]
        new_index = index + offset
        if new_index < 0 or new_index >= len(self.aram_priorities):
            return
        self.aram_priorities[index], self.aram_priorities[new_index] = (
            self.aram_priorities[new_index],
            self.aram_priorities[index],
        )
        self.refresh_aram_list(selected_index=new_index)
        self.save_config()

    def refresh_aram_list(self, selected_index: int | None = None) -> None:
        """刷新大乱斗优先级 Listbox 的显示内容。"""

        self.aram_list.delete(0, tk.END)
        for index, champion_id in enumerate(self.aram_priorities, start=1):
            self.aram_list.insert(tk.END, f"{index}. {champion_label(champion_id)}")
        if selected_index is not None:
            self.aram_list.selection_set(selected_index)

    def start_worker(self) -> None:
        """读取界面配置并启动后台监听线程。"""

        if self.worker_thread and self.worker_thread.is_alive():
            return

        try:
            mode = self.mode_var.get()
            target_id = None
            priorities = list(self.aram_priorities)
            if mode in {"人机", "匹配"}:
                target_id = parse_champion_option(self.target_var.get())
            elif not priorities:
                messagebox.showwarning("缺少配置", "请先添加大乱斗优先英雄。")
                return

            self.save_config()
            self.stop_event.clear()
            self.log_text_clear()
            self.set_running(True)

            worker = AutoPickWorker(
                mode=mode,
                target_champion_id=target_id,
                aram_priorities=priorities,
                lockfile_path=self.lockfile_var.get().strip() or None,
                logger=self.log,
                stop_event=self.stop_event,
            )
            self.worker_thread = threading.Thread(target=worker.run, daemon=True)
            self.worker_thread.start()
            self.log(f"启动模式：{mode}")
        except Exception as exc:
            messagebox.showerror("启动失败", str(exc))
            self.set_running(False)

    def stop_worker(self) -> None:
        """通知后台线程停止监听。"""

        self.stop_event.set()
        self.log("正在停止...")
        self.set_running(False)

    def set_running(self, running: bool) -> None:
        """根据运行状态切换按钮可用性和状态文字。"""

        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")
        self.status_var.set("运行中" if running else "就绪")

    def log(self, message: str) -> None:
        """线程安全地把日志放入队列，由主线程刷新到界面。"""

        timestamp = time.strftime("%H:%M:%S")
        self.log_queue.put(f"[{timestamp}] {message}")

    def drain_log_queue(self) -> None:
        """定时从日志队列取消息并写入 Text 控件。"""

        try:
            while True:
                message = self.log_queue.get_nowait()
                self.log_text.configure(state="normal")
                self.log_text.insert(tk.END, message + "\n")
                self.log_text.see(tk.END)
                self.log_text.configure(state="disabled")
        except queue.Empty:
            pass

        if self.worker_thread and not self.worker_thread.is_alive() and not self.stop_event.is_set():
            self.set_running(False)
        self.root.after(100, self.drain_log_queue)

    def log_text_clear(self) -> None:
        """清空日志窗口。"""

        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")


def main() -> None:
    """GUI 程序入口。"""

    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    LolLockClientApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
