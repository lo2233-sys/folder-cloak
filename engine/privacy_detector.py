"""6-Country Offline Privacy Detector (Layer 1: Regex + Math Checksums, Layer 2: Heuristics).

100% local, zero network calls, zero heavy ML frameworks.
Supports: China (zh-CN), US/UK (en), Japan (ja), Korea (ko), Spain/LatAm (es), France (fr),
plus universal formats (Email, Luhn Bank Cards, IBAN Mod-97, IPv4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Iterable

from engine.contacts import chinese_names, chinese_phone_spans, contact_key, overlaps_phone

ALL_ENTITY_TYPES: tuple[str, ...] = (
    "id_number",
    "phone",
    "bank_card",
    "email",
    "person",
    "org",
    "address",
    "other",
)

# Entity categories extracted for review only; NEVER auto-selected or
# auto-applied unless the user explicitly opts in.
OPT_IN_ONLY_ENTITY_TYPES: frozenset[str] = frozenset({"other"})


@dataclass(slots=True)
class DetectedEntity:
    entity_type: str
    value: str
    suggested_mask: str
    country: str = "global"
    review_only: bool = False
    count: int = 1


# ---------------------------------------------------------------------------
# Layer 1: Mathematical Checksum Validators (eliminate false positives)
# ---------------------------------------------------------------------------


def verify_cn_id(value: str) -> bool:
    """Validate 18-digit Chinese Resident ID (ISO 7064 Mod 11-2 + valid birth date)."""
    s = value.strip().upper()
    if len(s) != 18 or not s[:17].isdigit():
        return False
    # Province code sanity check (11-65, 71, 81, 82)
    prov = int(s[:2])
    if prov < 11 or prov > 82:
        return False
    try:
        y, m, d = int(s[6:10]), int(s[10:12]), int(s[12:14])
        if not (1900 <= y <= 2030):
            return False
        date(y, m, d)
    except ValueError:
        return False

    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    check_chars = "10X98765432"
    total = sum(int(s[i]) * weights[i] for i in range(17))
    return check_chars[total % 11] == s[17]


def verify_luhn(value: str) -> bool:
    """Validate 13-19 digit credit/debit card numbers using the Luhn algorithm."""
    digits = re.sub(r"[\s-]", "", value)
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    # Reject all-identical digits like 0000000000000000
    if len(set(digits)) == 1:
        return False
    # Common card prefixes: 3 (Amex), 4 (Visa), 5 (MC), 6 (UnionPay/Discover)
    if digits[0] not in {"3", "4", "5", "6"}:
        return False

    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def verify_iban(value: str) -> bool:
    """Validate International Bank Account Number (ISO 13616 Mod-97)."""
    s = re.sub(r"\s+", "", value).upper()
    if not (15 <= len(s) <= 34) or not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]+$", s):
        return False
    rearranged = s[4:] + s[:4]
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    return int(numeric) % 97 == 1


def verify_us_ssn(value: str) -> bool:
    """Validate US Social Security Number format and disallowed ranges."""
    m = re.match(r"^(\d{3})-(\d{2})-(\d{4})$", value.strip())
    if not m:
        return False
    area, group, serial = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if area in {0, 666} or area >= 900 or group == 0 or serial == 0:
        return False
    return True


def verify_jp_mynumber(value: str) -> bool:
    """Validate 12-digit Japanese My Number (Individual Number) check digit."""
    digits = re.sub(r"[\s-]", "", value)
    if len(digits) != 12 or not digits.isdigit():
        return False
    p = [int(c) for c in digits[:11]][::-1]
    total = 0
    for idx, digit in enumerate(p, start=1):
        q = idx + 1 if idx <= 6 else idx - 5
        total += digit * q
    rem = total % 11
    expected = 0 if rem <= 1 else 11 - rem
    return expected == int(digits[11])


def verify_kr_rrn(value: str) -> bool:
    """Validate 13-digit Korean Resident Registration Number (RRN)."""
    m = re.match(r"^(\d{6})-?([1-4]\d{6})$", value.strip())
    if not m:
        return False
    digits = m.group(1) + m.group(2)
    try:
        mm, dd = int(digits[2:4]), int(digits[4:6])
        if not (1 <= mm <= 12 and 1 <= dd <= 31):
            return False
    except ValueError:
        return False
    weights = (2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5)
    total = sum(int(digits[i]) * weights[i] for i in range(12))
    expected = (11 - (total % 11)) % 10
    return expected == int(digits[12])


def verify_es_dni_nie(value: str) -> bool:
    """Validate Spanish DNI / NIE (Mod-23 check letter)."""
    s = re.sub(r"[\s-]", "", value).upper()
    if not re.match(r"^[XYZ\d]\d{7}[A-Z]$", s):
        return False
    prefix_map = {"X": "0", "Y": "1", "Z": "2"}
    num_str = prefix_map.get(s[0], s[0]) + s[1:8]
    letters = "TRWAGMYFPDXBNJZSQVHLCKE"
    return letters[int(num_str) % 23] == s[8]


def verify_fr_nir(value: str) -> bool:
    """Validate French INSEE / NIR social security number (13 digits + Mod-97 key)."""
    s = re.sub(r"[\s-]", "", value).upper()
    if len(s) != 15 or s[0] not in {"1", "2"}:
        return False
    # Handle Corsica 2A / 2B
    body = s[:13].replace("2A", "19").replace("2B", "18")
    key = s[13:15]
    if not (body.isdigit() and key.isdigit()):
        return False
    expected = 97 - (int(body) % 97)
    return expected == int(key)


# ---------------------------------------------------------------------------
# Format-Preserving Partial Masking
# ---------------------------------------------------------------------------


def format_partial_mask(value: str, entity_type: str) -> str:
    """Produce a human-readable, format-preserving partial mask."""
    s = value.strip()
    if not s:
        return s

    if entity_type == "person":
        s = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", s)
        if len(s) <= 1:
            return "*"
        if len(s) == 2:
            return s[0] + "*"
        # Multi-word Western name
        if " " in s:
            parts = s.split()
            return " ".join(p[0] + "*" * max(2, len(p) - 1) for p in parts if p)
        return s[0] + "*" * (len(s) - 2) + s[-1]

    if entity_type == "phone":
        if re.search("[OoIl]", s):
            return "****"
        digits = re.sub(r"\D", "", contact_key(s))
        if len(digits) == 11 and digits.startswith("1"):
            return f"{digits[:3]}****{digits[-4:]}"
        if len(digits) >= 10:
            return f"{digits[:3]}****{digits[-3:]}"
        if len(digits) >= 7:
            return f"{digits[:2]}****{digits[-2:]}"
        return "***"

    if entity_type == "id_number":
        if len(s) == 18:
            return f"{s[:6]}********{s[-4:]}"
        if len(s) >= 8:
            return f"{s[:3]}{'*' * (len(s) - 6)}{s[-3:]}"
        return "****"

    if entity_type == "bank_card":
        compact = re.sub(r"[\s-]", "", s)
        if len(compact) >= 10:
            return f"{compact[:4]}{'*' * (len(compact) - 8)}{compact[-4:]}"
        return "****"

    if entity_type == "email":
        if "@" in s:
            local, domain = s.split("@", 1)
            prefix = local[0] if local else "*"
            return f"{prefix}***@{domain}"
        return "***@***"

    if entity_type == "org":
        if len(s) >= 6:
            return f"{s[:2]}****{s[-2:]}"
        if len(s) >= 3:
            return f"{s[0]}**{s[-1]}"
        return "***"

    if entity_type == "address":
        keep = min(6, max(2, len(s) // 3))
        return f"{s[:keep]}****"

    if entity_type == "other":
        if " " in s:
            head = s.split()[0]
            return f"{head} ***"
        if len(s) >= 2 and s[-1] in "站点库坝厂区段":
            return f"***{s[-1]}"
        return "***"

    return "***"


# ---------------------------------------------------------------------------
# Compiled Patterns (6 Countries + Universal)
# ---------------------------------------------------------------------------

_RE_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![a-zA-Z0-9])")
_RE_CN_ID = re.compile(r"(?<!\d)[1-8]\d{16}[\dXx](?!\d)")
_RE_JP_PHONE = re.compile(r"(?<!\d)(?:\+?81[-\s]?)?0[789]0[-\s]?\d{4}[-\s]?\d{4}(?!\d)")
_RE_KR_PHONE = re.compile(r"(?<!\d)(?:\+?82[-\s]?)?010[-\s]?\d{3,4}[-\s]?\d{4}(?!\d)")
_RE_FR_PHONE = re.compile(r"(?<!\d)(?<!\d\.)(?:\+33[- ]?|0)[67](?:[- .\u00a0]?\d{2}){4}(?!\d|\.\d)")
_RE_US_PHONE = re.compile(r"(?<!\d)(?:\+1[-\s]?)?(?:\(\d{3}\)|\d{3})[-\s.]\d{3}[-\s.]\d{4}(?!\d)")
_RE_US_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_RE_KR_RRN = re.compile(r"(?<!\d)\d{6}-[1-4]\d{6}(?!\d)")
_RE_ES_DNI = re.compile(r"\b[XYZ\d]\d{7}-?[A-Za-z]\b")
_RE_FR_NIR = re.compile(r"(?<!\d)[12]\s?\d{2}\s?\d{2}\s?(?:\d{2}|2[AB])\s?\d{3}\s?\d{3}\s?\d{2}(?!\d)")
_RE_JP_MYNUMBER = re.compile(r"(?<!\d)\d{4}-\d{4}-\d{4}(?!\d)")
_RE_BANK_CARD = re.compile(r"(?<!\d)(?:[3456]\d{3}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{1,7})(?!\d)")
_RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,4})?\b")

# Layer 2: Multi-language Organizations
_RE_CN_ORG = re.compile(
    r"[\u4e00-\u9fa5]{2,18}(?:有限责任公司|股份有限公司|科技有限公司|集团有限公司|有限公司|研究院|医院|律师事务所|会计师事务所|银行|学校|大学|管理局|委员会)"
)
_GENERIC_ORGS = frozenset({
    "汇款银行", "转账银行", "受理银行", "国有银行", "本地银行", "本地学校", "本地医院",
    "当地银行", "当地医院", "当地学校", "其他学校", "其他银行", "其他医院", "质量管理局",
    "开户银行", "收款银行", "付款银行", "代理银行", "合作银行", "网上银行", "手机银行", "商业银行",
    "综合管理局", "应急管理局", "业务管理局", "教育委员会", "人民医院", "综合医院", "指定医院", "定点医院", "公立医院", "普通学校", "高等学校", "毕业学校",
    "所在学校", "职业学校", "高等院校", "有限责任公司", "股份有限公司", "集团有限公司", "科技有限公司",
    "评标委员会", "评审委员会", "管理委员会", "业主委员会", "专家委员会", "工作委员会", "居民委员会",
})
_RE_JP_ORG = re.compile(
    r"(?:株式会社[\u3040-\u30ff\u4e00-\u9fa5A-Za-z0-9]{2,16}|[\u3040-\u30ff\u4e00-\u9fa5A-Za-z0-9]{2,16}(?:株式会社|有限会社|合同会社))"
)
_RE_KR_ORG = re.compile(
    r"(?:주식회사\s?[\uac00-\ud7a3A-Za-z0-9]{2,14}|\(주\)\s?[\uac00-\ud7a3A-Za-z0-9]{2,14}|[\uac00-\ud7a3A-Za-z0-9]{2,14}\s?주식회사)"
)
_RE_WESTERN_ORG = re.compile(
    r"\b[A-Z][A-Za-z0-9&.\-]{1,24}(?:\s+[A-Z][A-Za-z0-9&.\-]{1,24}){0,3}\s+(?:Inc\.|LLC|Ltd\.|Corp\.|Corporation|GmbH|S\.L\.|S\.A\.|SARL|SAS|EURL)\b"
)

# Layer 2: Multi-language Labeled Person Names
_RE_JP_LABELED_NAME = re.compile(
    r"(?:氏名|担当者|代表者)\s*[：:]\s*([\u4e00-\u9fa5\u3040-\u30ff]{2,8})"
)
_RE_KR_LABELED_NAME = re.compile(
    r"(?:성명|이름|담당자|대표자)\s*[：:]\s*([\uac00-\ud7a3]{2,4})"
)
_RE_WESTERN_LABELED_NAME = re.compile(
    r"(?:Name|Full Name|Contact|Prepared by|Nombre|Contacto|Nom|Prénom)\s*:\s*([A-ZÀ-Ý][a-zà-ÿ]+(?:\s+[A-ZÀ-Ý][a-zà-ÿ]+){1,2})"
)

# Layer 2: Multi-language Addresses
_RE_CN_ADDRESS = re.compile(
    r"[\u4e00-\u9fa5]{2,6}(?:省|市|自治区)[\u4e00-\u9fa50-9\-]{2,24}(?:区|县|路|街|道|巷|号|栋|室)"
)
_RE_JP_POSTAL_ADDR = re.compile(
    r"(?<!\d)〒?\d{3}-\d{4}[ \t]*[\u4e00-\u9fff\u3040-\u30ff]{2,5}[都道府県市区町村][\u4e00-\u9fff\u3040-\u30ff0-9\-－]{1,28}"
)

# Layer 2 (Opt-in): Cross-Industry Sites / Facilities / Hubs / Projects / Code Names
# Extracts ONLY the proper-name core stem (e.g. '白鹤滩', '大亚湾', '洋山', '张江', '长庆')
# so one rule masks all variants while preserving domain nouns and never touching common words.
_CN_OTHER_SUFFIXES = (
    r"(?:"
    # Hydrology / Meteorology / Environment
    r"水文站|雨量站|水位站|水情站|气象站|观测站|监测站|测雨站|遥测站|泥沙站|蒸发站|墒情站|水质站|流量站|潮位站|"
    r"水库|水闸|大坝|枢纽|库区|灌区|流域|污水厂|净水厂|水厂|"
    # Energy / Power / Chemical / Manufacturing / Mining
    r"核电站|水电站|火电厂|发电厂|风电场|光伏电站|变电站|换流站|升压站|开关站|储能站|泵站|电站|加氢站|"
    r"炼油厂|化工厂|制造厂|装配厂|储油库|油田|气田|矿区|煤矿|矿井|井区|"
    r"产业园|工业园|科技园|软件园|物流园|厂区|生产基地|研发基地|实验基地|基地|"
    # Transport / Port / Infrastructure
    r"港区|码头|港口|机场|航站楼|编组站|车辆段|检修基地|大桥|隧道|"
    # Research / Tech / Medical / Operations Centers (specific compounds only)
    r"实验室|数据中心|算力中心|超算中心|研发中心|研究中心|监测中心|检测中心|指挥中心|调度中心|运营中心|疾控中心|物流中心|配送中心|"
    r"院区|校区|分院|"
    # General Sites / Points / Projects
    r"工作站|服务站|测站|基站|监测点|观测点|采样点|控制点|测量点|点位|站点|片区|标段|工程|项目"
    r")"
)
_RE_CN_OTHER_COMPOUND = re.compile(
    rf"([A-Za-z0-9\u4e00-\u9fa5]{{1,10}}?)({_CN_OTHER_SUFFIXES})"
)
_RE_CN_PURE_STEM = re.compile(r"^[\u3400-\u9fff]{2,8}$")
_RE_CN_OTHER_SHORT_SITE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z](?:\d{0,3})?(?:号)?(?:站|点|库|坝|厂|区)|\d{1,3}号(?:站|点|库|坝|厂|区|标段))"
)
_RE_EN_OTHER_CODE = re.compile(
    r"(?<![A-Za-z0-9])(?:Station|Site|Point|Project|Plant|Facility|Depot|Terminal|Reservoir|Dam|Block|Zone|Sector|Unit|Lab|Port|Campus)[ ]+[A-Z0-9][A-Za-z0-9\-]{0,16}(?![A-Za-z0-9])"
)
_RE_EN_OTHER_STEM = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Za-z0-9\-]{2,20}(?:[ ]+[A-Z][A-Za-z0-9\-]{2,16})??)[ ]+"
    r"(?:Power[ ]+Plant|Nuclear[ ]+Plant|Hydro[ ]+Plant|Solar[ ]+Plant|Wind[ ]+Farm|Data[ ]+Center|Research[ ]+Center|Station|Substation|Plant|Refinery|Dam|Reservoir|Port|Terminal|Airport|Depot|Facility|Laboratory|Lab|Campus|Mine|Oilfield|Project)(?![A-Za-z0-9])"
)
_EN_OTHER_GENERIC_STEMS: frozenset[str] = frozenset({
    "national", "central", "main", "north", "south", "east", "west", "upper", "lower",
    "new", "old", "smart", "green", "public", "general", "emergency", "regional", "local",
    "municipal", "industrial", "data", "test", "pilot", "standard", "primary", "secondary",
    "backup", "key", "major", "core", "global", "international", "state", "federal", "city",
    "the", "this", "that", "our", "each", "all", "other", "service", "water", "power", "energy",
})

# Japanese (JP) facilities -> extract core proper-name stem
_RE_JP_OTHER_COMPOUND = re.compile(
    r"([\u4e00-\u9fa5\u30a0-\u30ff]{2,8})(?:発電所|変電所|観測所|研究所|実験室|データセンター|工場|製造所|製油所|空港|港湾|埠頭|ダム|貯水池|基地|キャンパス|プロジェクト)"
)
_JP_OTHER_GENERIC_STEMS: frozenset[str] = frozenset({
    "国立", "県立", "市立", "中央", "総合", "主要", "重点", "新型", "既存", "緊急",
    "防災", "公共", "一般", "標準", "実証", "試験", "データ", "情報", "スマート", "地域", "全国", "国際",
})

# Korean (KR) facilities -> extract core proper-name stem
_RE_KR_OTHER_COMPOUND = re.compile(
    r"([\uac00-\ud7a3]{2,8})\s?(?:발전소|변전소|관측소|연구소|실험실|데이터센터|공장|제조소|공항|항만|부두|댐|저수지|기지|캠퍼스|단지|프로젝트)"
)
_KR_OTHER_GENERIC_STEMS: frozenset[str] = frozenset({
    "국립", "시립", "도립", "중앙", "종합", "주요", "중점", "신규", "기존", "비상",
    "공공", "일반", "표준", "시범", "시험", "데이터", "정보", "스마트", "지역", "전국", "국제",
})

# Spanish (ES) & French (FR): '<Facility> de/du/d' <ProperName>' -> extract core proper-name stem
_RE_ES_OTHER_STEM = re.compile(
    r"\b(?:Estación|Central|Planta|Presa|Embalse|Puerto|Aeropuerto|Refinería|Laboratorio|Centro\s+de\s+Datos|Parque|Campus|Proyecto)\s+"
    r"(?:del|de\s+la|de\s+los|de\s+las|de)\s+"
    r"([A-ZÁÉÍÓÚÑ][A-Za-záéíóúñ\-]{2,20}(?:\s+[A-ZÁÉÍÓÚÑ][A-Za-záéíóúñ\-]{2,16})?)"
)
_RE_FR_OTHER_STEM = re.compile(
    r"\b(?:Station|Centrale|Usine|Barrage|Réservoir|Port|Aéroport|Raffinerie|Laboratoire|Centre\s+de\s+Données|Parc|Campus|Projet)\s+"
    r"(?:d'|de\s+la\s+|de\s+l'|du\s+|des\s+|de\s+)"
    r"([A-ZÀÂÇÉÈÊËÎÏÔÙÛÜŸ][A-Za-zàâçéèêëîïôùûüÿ\-]{2,20}(?:\s+[A-ZÀÂÇÉÈÊËÎÏÔÙÛÜŸ][A-Za-zàâçéèêëîïôùûüÿ\-]{2,16})?)"
)
_ROMANCE_GENERIC_STEMS: frozenset[str] = frozenset({
    "nacional", "central", "principal", "general", "emergencia", "datos", "información",
    "servicios", "prueba", "piloto", "energía", "agua", "norte", "sur", "este", "oeste",
    "nationale", "centrale", "principale", "générale", "urgence", "données", "information",
    "services", "essai", "pilote", "énergie", "eau", "nord", "sud", "est", "ouest",
})

# Cross-industry metric/indicator headers & cells (e.g. '白鹤滩雨量', '溪洛渡水位(mm)', '宁德销量', 'Hoover Rainfall')
_CN_METRIC_SUFFIXES = (
    r"(?:降雨量|降水量|雨量|降雨|降水|水位|流量|入库|出库|库容|泄流|径流|蒸发量|含沙量|水质|"
    r"发电量|用电量|负荷|能耗|产量|销量|营收|利润|库存|吞吐量|产能|出货量)"
)
_RE_CN_OTHER_METRIC = re.compile(
    rf"([\u4e00-\u9fa5]{{2,8}})[ _\-（(]?({_CN_METRIC_SUFFIXES})"
)
_CN_METRIC_GENERIC_STEMS: frozenset[str] = frozenset({
    "日均", "月均", "年均", "时均", "平均", "最大", "最小", "最高", "最低", "累计", "累积",
    "小时", "时段", "逐日", "逐月", "逐时", "前期", "后期", "当前", "历史", "实测", "观测",
    "监测", "预报", "预测", "设计", "校核", "正常", "汛限", "防洪", "兴利", "洪峰", "区间",
    "流域", "入库", "出库", "下泄", "总计", "合计", "小计", "实际", "计划", "目标", "有效",
    "可用", "全部", "全站", "全厂", "全网", "综合", "单位", "人均", "净增", "同比", "环比",
    "本年", "本月", "本日", "上年", "上月", "昨日", "今日", "年度", "月度", "季度", "日常",
    "标准", "基准", "额定", "峰值", "谷值", "均值", "总装", "装机", "发电", "供电", "用电",
    "工业", "农业", "商业", "居民", "生活", "生态", "环境", "区域", "全国", "全省", "全市",
    "上游", "下游", "中游", "左岸", "右岸", "一期", "二期", "三期", "主要", "核心", "重点",
})
_RE_EN_OTHER_METRIC = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Za-z0-9\-]{2,20})[ ]+"
    r"(?:Rainfall|Precipitation|Water[ ]+Level|Discharge|Inflow|Outflow|Storage|Generation|Throughput|Production|Output|Sales|Revenue|Load)(?![A-Za-z0-9])"
)
_EN_METRIC_GENERIC_STEMS: frozenset[str] = _EN_OTHER_GENERIC_STEMS | frozenset({
    "total", "daily", "monthly", "annual", "hourly", "average", "mean", "max", "min",
    "peak", "observed", "forecast", "design", "net", "gross", "current", "normal",
    "cumulative", "actual", "target", "planned", "estimated", "historical", "baseline",
})
_RE_JP_OTHER_METRIC = re.compile(
    r"([\u4e00-\u9fa5\u30a0-\u30ff]{2,6})(?:降水量|雨量|水位|流量|流入量|流出量|貯水量|発電量|生産量|販売量|売上|負荷)"
)
_JP_METRIC_GENERIC_STEMS: frozenset[str] = _JP_OTHER_GENERIC_STEMS | frozenset({
    "最大", "最小", "平均", "累計", "時間", "観測", "予測", "計画", "実績", "現在", "通常", "合計", "日別", "月別", "年間",
})
_RE_KR_OTHER_METRIC = re.compile(
    r"([\uac00-\ud7a3]{2,6})\s?(?:강우량|강수량|수위|유량|유입량|방류량|저수량|발전량|생산량|판매량|매출|부하)"
)
_KR_METRIC_GENERIC_STEMS: frozenset[str] = _KR_OTHER_GENERIC_STEMS | frozenset({
    "최대", "최소", "평균", "누적", "시간", "관측", "예측", "계획", "실적", "현재", "정상", "합계", "일간", "월간", "연간",
})
# An incidental substring before a suffix is not a name. Look for a field,
# site code, proper-name compound, or a standalone metric heading.
_CN_SITE_FIELDS = "站点名称|站名|测站名称|电站名称|水库名称|库名|点位名称|工程名称|项目名称|项目代号|内部代号"
SITE_FIELD_NAMES = frozenset(_CN_SITE_FIELDS.split("|"))
_CN_NAME_FIELD = re.compile(
    rf"(?:{_CN_SITE_FIELDS})"
    r"(?:[ ]*[：:=][ ]*|\t+)([\u4e00-\u9fff]{2,12})(?![\u4e00-\u9fff])"
)
_CN_LOCATION_PREFIX = re.compile(
    r"^(?:位于|靠近|附近的|到达|来自|途经|经过|关于|针对|涉及|新建|改建|扩建|包括|和|与|及|在|到|从|由|至|对)?"
    r"(?:\d{4}年(?:\d{1,2}月(?:\d{1,2}日)?)?)?"
)
_CN_PROSE = re.compile(
    r"[的了着过在是有与及或于对把被将从由按等该本此各某不未已应须请如若则而但且也都就只最很]|"
    r"时间|时段|年度|季度|当日|每日|月初|月末|年初|年末|历年|多年|本期|同期|每日|后续|达到|通过|"
    r"动作|调节|泄洪|变化|控制|满足|超过|可能|实际|进行|运行|情况|目标|管理|统计|分析|小时|累计|"
    r"需要|收集|结合|估计|预计|机组|理论|技术|各类|相应|根据|厂家|电网|单位|处理|水位|当期|"
    r"径流|抽水蓄能|引水式|河床式|坝后式|水电|火力|燃煤|光伏|并网|离网|分散式|集中式|水源|"
    r"分布式|中小型|小型|大型|中型|超高压|常规|蓄能|典型|统一|要求|通知|支持|调令|命令|执行|"
    r"达标|各地|达到|要求|本地|地方|减少|改善|指定|经济|所属|统调|示范|试点|参照|出现|选择|"
    r"任意|所有|全省|全区|当地|所在|重点|相关|总计|合计|参考|使用|整个|标准|分区|修建|有关|"
    r"调配|最大|最小|警戒|下达|峰值|平均|阶段|装机|分配|取用|考核|常规|水量|用水|"
    r"日常|指标|以上|以下|工作|安排|主要|设计|建设|水利|施工|预报|预测|计划|任务|要求|过程|"
    r"对应|采用|使用|拟定|期间|设备|相关|增加|减少|计算|调整|数值|记录|安全|检查|调度|实施|工程师|"
    r"重要|增设|现场|固定|设置|沿线|沿江各|联合|梯级|投产|新建|改造|配套|研究|专项|评估|研讨|"
    r"技术|维护|安全|机房|卫星|部门|临时|信息化|基础设施|日均|专题|实验数据|大型|小型|待定|待填|未知|"
    r"^(?:[一二三四五六七八九十百千万两多每数几]+[座处个项家类]|[主副备用]要|待建)"
)
_CN_MEASUREMENT = re.compile(
    r"^(?:[年月日时周季各近原本前后总全]|平均|最大|最小|最高|最低|正常|参考|来水|洪水|"
    r"下泄|入库|出库|蓄水|发电|坝前|坝下|放水|汛|水库|电站|多日|调峰|实时|瞬时|连续|累计|"
    r"对应|校核|特征|相应|控制|当前|计划|多年|全网|报告|流域|新增|统计|同比|环比|坝上|坝下)|"
    r"(?:量|总|初|末|后|前|日|月|年|时|次|期|均|率|值|数|年内|全年|水位|雨量|出力|流量|洪峰|洪|蓄|排|场|区间|全站|供|库|坝上|天气|"
    r"坝前|坝下|入库|出库|站点|水库|水电|发电|泄流|累计|设计|装机|电站|保证|预测|合计|库区|流域|"
    r"闸门|水口|进水口|进口|出口|尾水|溢洪道|渠道|库尾|坝顶|高低坝|闸口|流道|河道|通道|水闸|进出水|排水口)$"
)
_CN_HEADING_END = re.compile(
    r"(?:[ \u3000]*[（(][^()\n（）]{1,14}[)）])?[ \u3000]*(?:$|[\t\n\r,，、;；。|:：/]|[\d])"
)


# A bare metric is ambiguous. Only infer a place from a geographic
# name in an isolated table heading, never from a clause describing a change.
_PLACE_ENDING = re.compile(
    r"[江河湖溪涧谷海岛湾港滩塘沟泉池渡口岸渠峡坡岭峰山岗岩崖坝堰桥镇村庄城乡县市州亭关寺台浦洲滘井德门龙园林田坪寨淀洼营头堡旗墩集店郡巷道街坊路岔沙原川矿尾]$"
)
_FIELD_BOUNDARIES = re.compile(r"[\n\r\t|；;、，,。:：]")


def _cn_candidate(match: re.Match[str], *, metric: bool = False) -> str | None:
    text = match.string
    raw, suffix = match.groups()
    previous = text[match.start()-1] if match.start() else ""
    # Do not silently take the final N characters of a long sentence.
    continuation = raw.startswith(("和", "与", "及")) and bool(
        _RE_CN_HAS_KNOWN_SUFFIX.search(text[max(0,match.start()-10):match.start()])
    )
    if previous.isalnum() and not continuation and not raw.startswith(("位于","来自","到达","途经","经过","关于","针对","涉及")):
        return None
    stem = _CN_LOCATION_PREFIX.sub("", raw, count=1)
    full = stem + suffix
    if stem in _CN_OTHER_GENERIC_STEMS:
        if stem in {"上游","下游","左岸","右岸"} and suffix in {"监测点","观测点","测量点","控制点","采样点"}:
            return full
        return None
    if not re.fullmatch(r"[\u3400-\u9fff]{2,5}",stem):
        return None
    if (full in _CN_OTHER_STOPWORDS or stem in _COMMON_CN_WORDS
            or stem.startswith(_CN_OTHER_GENERIC_PREFIXES) or _CN_PROSE.search(stem)
            or _RE_CN_HAS_KNOWN_SUFFIX.search(stem)):
        return None
    after = text[match.end():match.end()+32]
    if metric:
        if (_CN_MEASUREMENT.search(stem) or not _PLACE_ENDING.search(stem)
                or not _CN_HEADING_END.match(after) or len(stem)>4):
            return None
        if previous and previous not in "\n\r\t|:：【[_":
            return None
    elif suffix in {"工程", "项目", "基地", "标段", "点位", "片区", "库区", "流域"} and not _PLACE_ENDING.search(stem):
        return None
    elif suffix in {"发电厂", "水电站", "电站", "风电场"} and after.startswith(("的","和","与","及")) and not _PLACE_ENDING.search(stem):
        return None
    elif previous and not _FIELD_BOUNDARIES.match(previous) and previous not in " _-【[（(" and stem == raw:
        return None
    elif not _CN_HEADING_END.match(after) and not re.match(
        r"^(?:汛期|枯水期|观测表|日报|月报|年报|数据|水情|水文|站点|工程|项目|发布|通知|资料|统计表|调度表|记录表|[（(]|的|和|与|及)",after
    ):
        return None
    return stem


_CN_OTHER_STOPWORDS: frozenset[str] = frozenset({
    "重点", "特点", "优点", "缺点", "难点", "热点", "考点", "卖点", "亮点",
    "起点", "终点", "节点", "站点", "点位", "网站", "车站", "火车站", "高铁站",
    "地铁站", "公交站", "汽车站", "加油站", "充电站", "收费站", "终点站", "始发站",
    "官方网站", "工作站", "服务站", "监测点", "观测点", "采样点", "控制点", "测量点",
    "水文站", "雨量站", "水位站", "水情站", "气象站", "观测站", "监测站", "变电站", "水电站", "泵站", "电站", "测站", "基站",
    "水库", "水闸", "大坝", "枢纽", "库区", "灌区", "流域", "厂区", "园区", "基地", "片区", "标段", "工程", "项目",
    "实验室", "数据中心", "研发中心", "研究中心", "指挥中心", "调度中心", "运营中心", "产业园", "工业园", "科技园", "物流园",
    "重点项目", "示范项目", "工程项目", "建设项目", "试点项目", "核心项目", "主要项目", "相关项目", "其他项目",
    "重点工程", "示范工程", "建设工程", "主体工程", "附属工程", "相关工程", "主要工程",
})
_CN_OTHER_GENERIC_PREFIXES: tuple[str, ...] = (
    "重点", "重大", "关键", "核心", "主要", "全部", "所有", "相关", "其他", "其它",
    "一般", "普通", "常规", "基本", "基础", "示范", "试点", "在建", "拟建", "原有",
    "现有", "历史", "当前", "本次", "不同", "各类", "各个", "每个", "综合", "专业",
    "国家", "省级", "市级", "县级", "全国", "全省", "全市", "地方", "区域", "国际",
    "智能", "智慧", "数字", "现代", "绿色", "低碳", "生态", "环保", "安全", "应急",
    "消防", "公共", "社会", "企业", "集团", "公司", "生产", "业务", "服务", "客户",
    "用户", "数据", "信息", "网络", "技术", "研发", "测试", "实验", "试验", "标准",
    "规范", "规划", "设计", "施工", "运行", "运维", "管理", "配套", "附属", "主体",
    "总体", "整体", "临时", "备用", "污水", "垃圾", "回收", "中转", "快递",
    "火车", "高铁", "地铁", "公交", "汽车", "客运", "货运", "加油", "充电",
    "收费", "官方", "门户", "终点", "起点", "始发",
)
# Stems that are generic directional/ordinal modifiers rather than proper names;
# keep the full compound (e.g. '上游监测点') instead of stripping down to '上游'.
_CN_OTHER_GENERIC_STEMS: frozenset[str] = frozenset({
    "上游", "下游", "中游", "左岸", "右岸", "东岸", "西岸", "南岸", "北岸",
    "东区", "西区", "南区", "北区", "内部", "外部", "一期", "二期", "三期", "四期",
    "第一", "第二", "第三", "第四", "一号", "二号", "三号", "四号",
    "主坝", "副坝", "前池", "尾水", "自动", "人工", "高新", "经开", "自贸", "保税",
})


class PrivacyDetector:
    """Offline 2-layer privacy entity extractor supporting 6 country ecosystems."""

    def __init__(
        self,
        enabled_types: Iterable[str] | None = None,
        whitelist: Iterable[str] | None = None,
    ) -> None:
        self.enabled_types: set[str] = (
            set(enabled_types) if enabled_types is not None else set(ALL_ENTITY_TYPES)
        )
        self.whitelist: set[str] = {
            contact_key(w) for w in (whitelist or []) if w and w.strip()
        }

    def _is_whitelisted(self, value: str) -> bool:
        return bool(self.whitelist) and contact_key(value) in self.whitelist

    def extract(self, text: str, *, ocr: bool = False, standalone: bool = True) -> list[DetectedEntity]:
        """Extract all validated privacy entities from a text block."""
        if not text:
            return []

        found: list[DetectedEntity] = []
        seen_spans: dict[tuple[str, str], DetectedEntity] = {}

        def _add(etype: str, raw: str, country: str = "global", review_only: bool = False) -> None:
            val = raw.strip()
            # Tabs delimit independent cells. Never join table measurements
            # into a phone number, identifier or other global replacement.
            if not val or "\t" in val or etype not in self.enabled_types or self._is_whitelisted(val):
                return
            key = (etype, val)
            if key in seen_spans:
                if etype != "other":
                    seen_spans[key].review_only &= review_only
                    seen_spans[key].count += 1
                return
            found.append(
                DetectedEntity(
                    entity_type=etype,
                    value=val,
                    suggested_mask=format_partial_mask(val, etype),
                    country=country,
                    review_only=review_only or etype in OPT_IN_ONLY_ENTITY_TYPES,
                )
            )
            seen_spans[key] = found[-1]

        # 1. Email (universal)
        if "email" in self.enabled_types:
            for m in _RE_EMAIL.finditer(text):
                _add("email", m.group(0), "global")

        # 2. ID Numbers (6 countries with checksum validation)
        if "id_number" in self.enabled_types:
            for m in _RE_CN_ID.finditer(text):
                if verify_cn_id(m.group(0)):
                    _add("id_number", m.group(0), "CN")
            for m in _RE_US_SSN.finditer(text):
                if verify_us_ssn(m.group(0)):
                    _add("id_number", m.group(0), "US")
            for m in _RE_KR_RRN.finditer(text):
                if verify_kr_rrn(m.group(0)):
                    _add("id_number", m.group(0), "KR")
            for m in _RE_ES_DNI.finditer(text):
                if verify_es_dni_nie(m.group(0)):
                    _add("id_number", m.group(0), "ES")
            for m in _RE_FR_NIR.finditer(text):
                if verify_fr_nir(m.group(0)):
                    _add("id_number", m.group(0), "FR")
            for m in _RE_JP_MYNUMBER.finditer(text):
                if verify_jp_mynumber(m.group(0)):
                    _add("id_number", m.group(0), "JP")

        # 3. Bank Cards & IBAN (Luhn & Mod-97 validated)
        if "bank_card" in self.enabled_types:
            for m in _RE_BANK_CARD.finditer(text):
                if verify_luhn(m.group(0)):
                    _add("bank_card", m.group(0), "global")
            for m in _RE_IBAN.finditer(text):
                if verify_iban(m.group(0)):
                    _add("bank_card", m.group(0), "EU")

        # Name context is independent of whether phone masking is enabled.
        phones = chinese_phone_spans(text, ocr=ocr) if self.enabled_types & {"person", "phone"} else []
        if "phone" in self.enabled_types:
            for start, end in phones:
                raw = text[start:end]
                _add("phone", raw, "CN", review_only=ocr and bool(re.search("[OoIl]", raw)))
            # The same landline may also look like an overseas number. Keep the
            # complete match (including country code and extension) just once.
            for pattern, country in (
                (_RE_JP_PHONE, "JP"), (_RE_KR_PHONE, "KR"),
                (_RE_FR_PHONE, "FR"), (_RE_US_PHONE, "US"),
            ):
                for m in pattern.finditer(text):
                    if not overlaps_phone(phones, m.start(), m.end()):
                        _add("phone", m.group(), country)

        # 5. Organizations (Layer 2 multi-language suffixes)
        if "org" in self.enabled_types:
            for m in _RE_CN_ORG.finditer(text):
                org = re.split(r"(?:所属单位|所在单位|工作单位|单位名称|公司名称|任职于|就职于|来自|我公司与|我校与|委托|本公司与)", m.group())[-1]
                org = re.sub(r"^(?:由|与|和|在|为)", "", org)
                if len(org) >= 4 and org not in _GENERIC_ORGS and not org.startswith(("各级", "相关", "当地", "指定", "附近", "各类", "联系")):
                    _add("org", org, "CN")
            for m in _RE_JP_ORG.finditer(text):
                _add("org", m.group(0), "JP")
            for m in _RE_KR_ORG.finditer(text):
                _add("org", m.group(0), "KR")
            for m in _RE_WESTERN_ORG.finditer(text):
                _add("org", m.group(0), "global")

        # 6. Labeled Person Names (Layer 2 context anchors)
        if "person" in self.enabled_types:
            for name, review_only in chinese_names(text, phones, standalone=standalone):
                if contact_key(name) not in _COMMON_CN_WORDS:
                    _add("person", name, "CN", review_only=review_only)
            for m in _RE_JP_LABELED_NAME.finditer(text):
                _add("person", m.group(1), "JP")
            for m in _RE_KR_LABELED_NAME.finditer(text):
                _add("person", m.group(1), "KR")
            for m in _RE_WESTERN_LABELED_NAME.finditer(text):
                if re.search(r"(?:product|project|company|file|item|user|sheet|site|table) *$", text[max(0, m.start() - 24):m.start()], re.I):
                    continue
                if not all(w.lower() in _COMMON_LATIN_WORDS for w in m.group(1).split()):
                    _add("person", m.group(1), "global")

        # 7. Addresses (Layer 2 patterns)
        if "address" in self.enabled_types:
            for m in _RE_CN_ADDRESS.finditer(text):
                _add("address", m.group(0), "CN")
            for m in _RE_JP_POSTAL_ADDR.finditer(text):
                _add("address", m.group(0), "JP")

        # 8. Other (Opt-in: sites, monitoring points, facilities, projects, code names)
        if "other" in self.enabled_types:
            for m in _CN_NAME_FIELD.finditer(text):
                value = m[1]
                core = re.sub(rf"{_CN_OTHER_SUFFIXES}$", "", value)
                if "\t" in m[0] and text[m.end():].startswith("\t"):
                    continue
                if core and core not in _COMMON_CN_WORDS and not _CN_PROSE.search(core) and not core.startswith(_CN_OTHER_GENERIC_PREFIXES):
                    _add("other", core, "CN")
            for m in _RE_CN_OTHER_COMPOUND.finditer(text):
                if stem := _cn_candidate(m):
                    _add("other", stem, "CN")
            for m in _RE_CN_OTHER_SHORT_SITE.finditer(text):
                cand = m.group(1).strip()
                if cand and cand not in _CN_OTHER_STOPWORDS:
                    _add("other", cand, "CN")
            # English: short code names (e.g. 'Station D') & proper-name stems (e.g. 'Hoover' from 'Hoover Dam')
            for m in _RE_EN_OTHER_CODE.finditer(text):
                if m[0].split()[-1].lower() not in _COMMON_LATIN_WORDS:
                    _add("other", m.group(0), "global")
            for m in _RE_EN_OTHER_STEM.finditer(text):
                en_stem = m.group(1).strip()
                words = [w.lower() for w in en_stem.split()]
                if (
                    en_stem
                    and not all(w in _COMMON_LATIN_WORDS for w in words)
                    and words[0] not in _EN_OTHER_GENERIC_STEMS
                ):
                    _add("other", en_stem, "EN")
            # Japanese (JP) facility core stems
            for m in _RE_JP_OTHER_COMPOUND.finditer(text):
                jp_stem = m.group(1).strip()
                if (
                    jp_stem
                    and (not m[0].endswith("基地") or re.search(r"[\u3040-\u30ff]",m[0]))
                    and jp_stem not in _JP_OTHER_GENERIC_STEMS
                    and jp_stem not in _CN_OTHER_STOPWORDS
                ):
                    _add("other", jp_stem, "JP")
            # Korean (KR) facility core stems
            for m in _RE_KR_OTHER_COMPOUND.finditer(text):
                kr_stem = m.group(1).strip()
                if kr_stem and kr_stem not in _KR_OTHER_GENERIC_STEMS:
                    _add("other", kr_stem, "KR")
            # Spanish (ES) & French (FR) facility core stems
            for m in _RE_ES_OTHER_STEM.finditer(text):
                es_stem = m.group(1).strip()
                if es_stem and es_stem.lower() not in _ROMANCE_GENERIC_STEMS:
                    _add("other", es_stem, "ES")
            for m in _RE_FR_OTHER_STEM.finditer(text):
                fr_stem = m.group(1).strip()
                if fr_stem and fr_stem.lower() not in _ROMANCE_GENERIC_STEMS:
                    _add("other", fr_stem, "FR")
            # Cross-industry metric headers/cells (e.g. '白鹤滩雨量', '溪洛渡水位(mm)', 'Hoover Rainfall')
            for m in _RE_CN_OTHER_METRIC.finditer(text):
                if stem := _cn_candidate(m, metric=True):
                    _add("other", stem, "CN")
            for m in _RE_EN_OTHER_METRIC.finditer(text):
                en_m = m.group(1).strip()
                if en_m and en_m.lower() not in _EN_METRIC_GENERIC_STEMS:
                    _add("other", en_m, "EN")
            for m in _RE_JP_OTHER_METRIC.finditer(text):
                # Pure Han headings shared with Chinese must pass the same
                # boundaries. Otherwise a rejected clause is rediscovered as JP.
                if not re.search(r"[\u3040-\u30ff発貯産売]", m[0]):
                    continue
                jp_m = m[1].strip()
                if jp_m and jp_m not in _JP_METRIC_GENERIC_STEMS and jp_m not in _COMMON_CN_WORDS:
                    _add("other", jp_m, "JP")
            for m in _RE_KR_OTHER_METRIC.finditer(text):
                kr_m = m.group(1).strip()
                if kr_m and kr_m not in _KR_METRIC_GENERIC_STEMS:
                    _add("other", kr_m, "KR")

        return found


# ---------------------------------------------------------------------------
# Statistical Rare / High-Frequency Candidate Proper Noun Extractor (Opt-In)
# ---------------------------------------------------------------------------

_RE_TOKEN_SPLIT = re.compile(
    r"[\s,，。、；;：:！!？?（）()\[\]【】《》<>\"'“”‘’/\\|—–·\t\r\n]+"
)
_RE_CN_RARE_CAND = re.compile(r"^[\u4e00-\u9fa5]{2,4}$")
_RE_CN_HAS_KNOWN_SUFFIX = re.compile(rf"(?:{_CN_METRIC_SUFFIXES}|{_CN_OTHER_SUFFIXES})$")
_SPLIT_METRIC = re.compile(rf"{_CN_METRIC_SUFFIXES}(?:[（(].{{1,12}}[)）])?")


def is_split_metric(upper: str, lower: str) -> bool:
    return bool(_RE_CN_PURE_STEM.fullmatch(upper.strip()) and _SPLIT_METRIC.fullmatch(lower.strip()))


_RE_EN_TITLE_CAND = re.compile(r"^(?:[A-Z][a-z]{2,16}|[A-Z][a-z]+[A-Z][A-Za-z0-9]+)$")
_RE_CODE_CAND = re.compile(r"^(?:[A-Z]{2,5}[-_]?\d{1,4}|[A-Za-z]\d{1,3})$")
_RE_JP_KATA_CAND = re.compile(r"^[\u30a0-\u30ffー]{3,10}$")

_CN_FUNC_EDGE_CHARS = frozenset(
    "的了着过在是有和与及或为于对把被将从由向到至按经以等该本此其各某不未已可能应须请如若即则而但且还也都就只再又更最很太极"
)

_COMMON_CN_WORDS: frozenset[str] = (
    _CN_OTHER_STOPWORDS
    | _CN_OTHER_GENERIC_STEMS
    | _CN_METRIC_GENERIC_STEMS
    | frozenset({
        "日期", "时间", "序号", "编号", "代号", "代码", "名称", "姓名", "性别", "年龄",
        "学历", "岗位", "职务", "职称", "部门", "单位", "公司", "机构", "地址", "住址",
        "电话", "手机", "邮箱", "账号", "卡号", "备注", "说明", "描述", "详情", "内容",
        "摘要", "标题", "主题", "分类", "类别", "类型", "状态", "等级", "级别", "阶段",
        "数量", "单价", "金额", "费用", "成本", "价格", "税率", "税额", "余额", "总额",
        "占比", "比例", "比率", "增速", "增幅", "降幅", "增长", "下降", "变化", "差异",
        "完成", "未完", "进行", "待办", "已办", "正常", "异常", "合格", "不合格", "通过",
        "驳回", "有效", "无效", "启用", "停用", "开启", "关闭", "成功", "失败", "错误",
        "警告", "提示", "确认", "审核", "审批", "复核", "提交", "发布", "更新", "创建",
        "修改", "删除", "新增", "导入", "导出", "上传", "下载", "查询", "统计", "汇总",
        "分析", "报告", "报表", "台账", "清单", "明细", "记录", "日志", "档案", "资料",
        "文档", "文件", "目录", "附件", "表格", "图表", "图片", "视频", "音频", "链接",
        "版本", "来源", "去向", "原因", "结果", "结论", "建议", "意见", "方案", "措施",
        "方法", "步骤", "流程", "规则", "制度", "政策", "法规", "合同", "协议", "订单",
        "发票", "凭证", "收据", "账单", "付款", "收款", "退款", "结算", "报销", "预算",
        "决算", "收入", "支出", "盈利", "亏损", "资产", "负债", "权益", "现金", "银行",
        "客户", "用户", "员工", "人员", "团队", "领导", "经理", "主管", "专员", "助理",
        "联系人", "负责人", "经办人", "审核人", "审批人", "制表人", "填报人", "汇报人",
        "水文", "水利", "水情", "流速", "水源", "水工", "水平", "水电", "用水", "防汛",
        "雨量", "降雨", "降水", "水位", "流量", "库容", "泄流", "径流", "蒸发", "泥沙",
        "水质", "水温", "气温", "温度", "湿度", "气压", "风速", "风向", "压力", "浓度",
        "电压", "电流", "功率", "频率", "电量", "能耗", "负荷", "产量", "销量", "库存",
        "营收", "利润", "产能", "良率", "效率", "里程", "面积", "体积", "重量", "长度",
        "宽度", "高度", "深度", "厚度", "速度", "密度", "强度", "精度", "误差", "偏差",
        "一月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "十一月", "十二月",
        "周一", "周二", "周三", "周四", "周五", "周六", "周日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日",
        "上午", "下午", "晚上", "凌晨", "春季", "夏季", "秋季", "冬季", "汛期", "枯水期", "平水期",
        "工作", "业务", "运营", "维护", "开发", "测试", "部署", "上线", "培训", "会议",
        "通知", "公告", "纪要", "总结", "计划", "安排", "进度", "周期", "期限", "截止",
        "开始", "结束", "起止", "范围", "区域", "地点", "位置", "坐标", "经度", "纬度",
        "高程", "海拔", "单位名称", "项目名称", "工程名称", "站点名称", "指标名称",
        "数值", "指标", "参数", "系数", "权重", "评分", "得分", "排名", "名次", "序号",
        "是否", "有无", "其他", "其它", "以上", "以下", "其中", "包括", "不含", "共计",
        "人员名单", "员工台账", "普通记录", "公开备注", "测试数据", "实测数据", "逐日雨量",
    })
)

_COMMON_LATIN_WORDS: frozenset[str] = (
    _EN_METRIC_GENERIC_STEMS
    | _ROMANCE_GENERIC_STEMS
    | frozenset({
        "date", "time", "name", "note", "notes", "sheet", "table", "page", "report",
        "summary", "file", "status", "type", "value", "values", "count", "amount",
        "price", "cost", "rate", "ratio", "level", "index", "order", "item", "items",
        "list", "group", "class", "code", "number", "title", "header", "footer",
        "source", "target", "input", "output", "result", "results", "error", "warning",
        "true", "false", "none", "null", "yes", "no", "open", "closed", "active",
        "pending", "done", "pass", "fail", "draft", "final", "version", "update",
        "created", "updated", "author", "owner", "contact", "email", "phone", "address",
        "company", "client", "customer", "user", "staff", "team", "department", "unit",
        "project", "station", "site", "point", "plant", "facility", "center", "centre",
        "office", "branch", "region", "country", "state", "province", "district", "street",
        "january", "february", "march", "april", "may", "june", "july", "august",
        "september", "october", "november", "december", "monday", "tuesday", "wednesday",
        "thursday", "friday", "saturday", "sunday", "quarter", "year", "month", "week", "day",
        "rainfall", "precipitation", "discharge", "inflow", "outflow", "storage", "flow",
        "temperature", "pressure", "humidity", "volume", "weight", "length", "width", "height",
        "fecha", "nombre", "informe", "tabla", "resumen", "estado", "tipo", "valor",
        "rapport", "tableau", "résumé", "statut", "valeur", "mois", "année", "jour",
    })
)

_COMMON_ABBREVS: frozenset[str] = frozenset({
    "PDF", "DOC", "DOCX", "XLS", "XLSX", "PPT", "PPTX", "CSV", "TXT", "PNG", "JPG",
    "JPEG", "TIFF", "GIF", "ZIP", "RAR", "HTTP", "HTTPS", "HTML", "JSON", "XML",
    "UTF", "USD", "CNY", "EUR", "GBP", "JPY", "KRW", "RMB", "ID", "NO", "OK",
    "AM", "PM", "MM", "CM", "KM", "KG", "KW", "MW", "GW", "KWH", "MWH", "Q1", "Q2",
    "Q3", "Q4", "FY", "YTD", "MTD", "AVG", "MAX", "MIN", "SUM", "QTY", "SKU", "VAT",
    "TAX", "CEO", "CFO", "CTO", "HR", "IT", "AI", "API", "URL", "SQL", "GPS", "OCR",
    "WPS", "SSN", "IBAN", "DNI", "NIE", "NIR", "RRN", "EMP", "SHEET1", "SHEET2",
})

_COMMON_JP_KATA: frozenset[str] = frozenset({
    "データ", "リスト", "シート", "ファイル", "レポート", "テスト", "メモ", "チェック",
    "ステータス", "システム", "プロジェクト", "センター", "サービス", "サンプル", "テーブル",
    "ページ", "タイトル", "ヘッダー", "フッター", "エラー", "コード", "ナンバー", "グループ",
})


_CODENAME_CONTEXT = re.compile(
    r"(?:项目代号|内部代号|代号|代称|别名|代碼|代號|code[ -]?name|コードネーム)[ \t:：=为]*"
    r"([^。\n；;，,]{1,60})", re.I,
)


def extract_rare_term_candidates(
    corpus_items: list[tuple[str, str, bool]],
    existing_values: set[str],
    whitelist: Iterable[str] | None = None,
    max_candidates: int = 40,
) -> list[dict[str, Any]]:
    """Only take explicit aliases or distinctive codes. Frequency alone is not evidence."""
    blocked = {contact_key(v) for v in [*existing_values, *(whitelist or [])] if v}
    stats: dict[str, dict[str, Any]] = {}
    for text, path, title in corpus_items:
        if not text:
            continue
        # Restrict ordinary words to named fields, including a second alias e.g. 青龙 与 Hydra.
        aliases: set[str] = set()
        for match in _CODENAME_CONTEXT.finditer(text):
            aliases.update(re.split(r"\s*(?:、|与|和|/|及)\s*", match[1].strip())[:3])
        for raw in _RE_TOKEN_SPLIT.split(text):
            tok = raw.strip("_- ")
            if len(tok) < 2 or tok.upper() in _COMMON_ABBREVS or contact_key(tok) in blocked:
                continue
            code = bool(_RE_CODE_CAND.fullmatch(tok) and re.match(r"[A-Z]{2,5}[-_]", tok))
            explicit = any(a == tok or a.startswith(tok+" ") for a in aliases)
            if not (code or explicit or tok in stats):
                continue
            country = "global"
            if _RE_CN_RARE_CAND.fullmatch(tok):
                if (tok in _COMMON_CN_WORDS or tok[0] in _CN_FUNC_EDGE_CHARS
                        or tok[-1] in _CN_FUNC_EDGE_CHARS or tok.startswith(_CN_OTHER_GENERIC_PREFIXES)
                        or _RE_CN_HAS_KNOWN_SUFFIX.search(tok)):
                    continue
                country = "CN"
            elif _RE_JP_KATA_CAND.fullmatch(tok) and tok not in _COMMON_JP_KATA:
                country = "JP"
            elif not (code or _RE_EN_TITLE_CAND.fullmatch(tok) and tok.lower() not in _COMMON_LATIN_WORDS):
                continue
            info = stats.setdefault(tok, {"count": 0, "files": set(), "explicit": False, "country": country})
            info["count"] += 1
            info["files"].add(path)
            info["explicit"] |= explicit or title and code

    candidates = [
        {"entity_type": "other", "value": tok, "suggested_mask": format_partial_mask(tok, "other"),
         "country": item["country"], "count": item["count"], "file_count": len(item["files"]),
         "review_only": True, "locations": [{"path": path} for path in sorted(item["files"])[:5]]}
        for tok, item in stats.items() if item["explicit"] or item["count"] >= 2
    ]
    candidates.sort(key=lambda x: (-x["file_count"], -x["count"], x["value"]))
    return candidates[:max_candidates]
