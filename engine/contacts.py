"""Chinese contact fields. Keep original substrings so every suggestion can be replaced."""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Iterable, Iterator

# One output character per input character. Offsets still refer to the source.
_FOLD = str.maketrans(
    "０１２３４５６７８９＋（）－﹣‐‑‒–—−：\u00a0\u202f\u200b\u2009\u3000",
    "0123456789+()--------:     ",
)
_HAN = r"[\u3400-\u9fff]"
_GAP = r"[ \t]{0,3}"
# Match line breaks in place. Normalizing CRLF to LF would shift review offsets.
_EOL = r"(?:\r\n?|\n)"
_SEP = rf"(?:[ ]{{0,3}}[-·.][ ]{{0,3}}|[ \t]{{1,5}}|[ ]{{0,3}}{_EOL}[ ]{{0,3}})?"
_PREFIX = rf"(?:(?:\+?86|0086|\(\+?86\)){_SEP})?"
_AREA = r"(?:10|2[0-57-9]|[3-9]\d{2})"
_EXT = r"(?: *(?:转(?:分机)?|分机|#|ext\.?|- *分机?) *:? *\d{1,6}| *- *\d{1,5})?"
_TEL = r"(?:(?:联\s*系|办公|工作|固定|移动|住宅|咨询|公司|家庭)?电\s*话|座机|固话|热线|传真|联系方式|手机(?:号码?)?|电话号码?|Tel(?:ephone)?|Phone)"
_MOBILE = rf"1 ?[3-9] ?\d{_SEP}\d(?: ?\d){{3}}{_SEP}\d(?: ?\d){{3}}"
_LOCAL = rf"[1-9](?: ?\d){{2,3}}{_SEP}\d(?: ?\d){{3}}"
# Require a trunk prefix or a country code for a landline without a label.
_CN_NUMBER = re.compile(
    rf"(?<![0-9A-Za-z])(?:{_PREFIX}{_MOBILE}|"
    rf"(?:{_PREFIX}(?:\( *0{_AREA} *\)|0{_AREA})|(?:\+86|0086){_SEP}(?:\({_AREA}\)|{_AREA})){_SEP}{_LOCAL}{_EXT})"
    r"(?![0-9A-Za-z])",
    re.I,
)
_LOCAL_NUMBER = re.compile(rf"{_TEL}\s*[:：]?\s*({_LOCAL}{_EXT})(?!\d)", re.I)
_NUMBER_FIELD = re.compile(
    r"(?:单号|编号|流水号|订单号?|发票号码?|合同号|序列号|工号|账号|证件号码?|身份证号码?|卡号|代码|编码|订单编号|金额|数量|货款|预算|价格|合同价)(?:\([^)]{1,6}\))?\s*[:：=]?\s*$"
)


def contact_key(value: str) -> str:
    """Compare phone/name variants in the allowlist without changing the source."""
    folded = value.translate(_FOLD).strip()
    if re.fullmatch(r"[\d\s+().·-]+", folded):
        digits = re.sub(r"\D", "", folded)
        return re.sub(r"^(?:00)?86(?=1[3-9]\d{9}$)", "", digits)
    if re.fullmatch(rf"{_HAN}(?:\s*{_HAN}){{1,3}}", folded):
        return "".join(folded.split())
    return folded.casefold()


_OCR_DIGITS = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"})
_OCR_TEL_FIELD = re.compile(rf"{_TEL}\s*[:=]?\s*$", re.I)


def chinese_phone_spans(text: str, *, ocr: bool = False) -> list[tuple[int, int]]:
    folded = text.translate(_FOLD)
    spans = []
    # Only consider look-alike letters in OCR with an explicit phone label.
    # Preserve the raw value and require user review before masking it.
    digits = folded.translate(_OCR_DIGITS) if ocr else folded
    for m in _CN_NUMBER.finditer(digits):
        if ocr and m.group() != folded[m.start() : m.end()]:
            if not _OCR_TEL_FIELD.search(folded[max(0, m.start() - 18) : m.start()]):
                continue
        if _NUMBER_FIELD.search(folded[max(0, m.start() - 20) : m.start()]):
            continue
        if len(m.group().splitlines()) > 3:
            continue
        spans.append(m.span())
    local = [m.span(1) for m in _LOCAL_NUMBER.finditer(folded) if not overlaps_phone(spans, *m.span(1))]
    return sorted(spans + local)


def overlaps_phone(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    index = bisect_left(spans, (end,)) - 1
    return index >= 0 and spans[index][1] > start


_SURNAMES = frozenset(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马"
    "苗凤花方俞任袁柳酆鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹姚邵湛汪"
    "祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田"
    "樊胡凌霍虞万支柯管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉龚程嵇邢滑裴陆荣翁荀羊於惠曲家封芮羿储"
    "靳汲邴糜松井段富巫乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘厉戎祖武符刘景詹束龙叶幸司韶黎乔苍双"
    "闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍郤璩桑桂濮牛寿通边扈燕冀郏浦尚农温庄晏柴瞿阎连习艾向易廖庾暨居衡步都耿满"
    "弘匡国文寇广禄阙东欧利师巩聂晁勾敖融冷訾辛阚简饶曾沙养鞠须丰巢关蒯相查后荆红游竺权盖益桓公肖付闫覃白赖蒙"
    "兰尉迟庹岳池涂邝牟邰尧佟代蔺佘漆芦邸苟隋栗蒲甄谌郜張陳劉楊黃趙吳鄭孫許鄧謝羅馮蘇鍾葉蔣呂盧蕭賴賈馬錢龍鄒"
    "韓"
)
_DOUBLE = tuple(
    """
欧阳 司马 上官 诸葛 夏侯 皇甫 公孙 慕容 司徒 东方 南宫 独孤 尉迟 令狐 长孙 宇文 闻人
司空 端木 西门 太史 申屠 百里 仲孙 万俟 濮阳 拓跋 轩辕 东郭 梁丘
""".split()
)
_NAME_LABELS = tuple(
    """
主管 主管人员 主办人 承办人 主审人 签发人 审核人签字 填表人签字 姓名 名字 联系人 联络人
联系人员 负责人 责任人 经办人 委托人 受托人 代理人 法定代表人 法人代表 法人 签字人 签名人
签字 签名 签署人 签收人 申请人 投标人 招标人 收件人 联系人姓名 负责人姓名 申请人姓名
经办人姓名 签字人姓名 发件人 收货人 收款人 客户代表 客户姓名 代表人 汇报人 填表人 制表人
填报人 审核人 审批人 复核人 编制人 校核人 批准人 值班人 值班员 值班人员 项目经理 当事人
记录人 报送人 编写人 证明人 被告人 原告 被告 主持人 参会人员 参会人 出席人员 参加人员
参与人员 签署 申请者 绘图人 制图人 制表者 制图者 检查人 验收人 填表 核对人 校对人 校对 请联系 请咨询 参会名单 成员 组长 副组长 作者
主编 编制 审核 复核 批准 制表 校核 签发 拟稿 甲方代表 乙方代表 聯絡人 聯繫人 負責人
""".split()
)
_LABEL = "|".join(_GAP.join(label) for label in sorted(_NAME_LABELS, key=len, reverse=True))
_TITLE = r"(?:先生|女士|同志|老师|经理|主任|工程师|教授|律师|博士|医生|同学|局长|处长|科长|院长|总监)"
_NAME_TOKEN = rf"{_HAN}(?:[ ]{{0,3}}{_HAN}){{1,3}}?"
_END_FIELD = rf"(?!{_HAN}|[ ]{{1,3}}{_HAN}(?!{_HAN}))|(?={_TEL}|邮箱|身份证|性别|年龄|职务|单位|部门|地址|邮编|微信|联系|工作单位|证件|核实|确认|办理|负责|处理|协助|咨询|参加|沟通|等人|{_TITLE}|{_LABEL})"
_LABELED = re.compile(
    rf"(?P<label>{_LABEL})(?:[（(]?签(?:字|名)[)）]?)?[ ]*(?:[:=﹕]|为|是)?[ \t]*(?:{_EOL}[ \t]*)?"
    rf"(?!(?:{_LABEL})[ :])(?P<name>{_NAME_TOKEN})(?:{_END_FIELD})"
)
_MORE_NAME = re.compile(rf"(?:[ ]*[、,，/和及与][ ]*|[ ]+)({_NAME_TOKEN})(?:{_END_FIELD})")
_BEFORE_PHONE = re.compile(
    rf"(?<!{_HAN})({_NAME_TOKEN})(?:{_TITLE})?(?:[ \t,，|]+[男女])?[ \t,，、;；|:（(_-]*"
    rf"(?:{_TEL}[ \t:（(]*)?(?:{_EOL}[ \t]*)?$",
    re.I,
)
_AFTER_PHONE = re.compile(rf"[ \t,，、;；|()（）_-]+({_NAME_TOKEN})(?:{_END_FIELD})")
_ACTION = r"(?:负责|出席|参加|主持|陪同|签署|表示|担任|签字|发言|编制|审核|批准|起草|校核|复核|填报|执笔|汇报|撰写)"
_PROSE = re.compile(
    rf"(?:(?<!{_HAN})|(?:请联系|请咨询|联系|由|委托|通知|会同|以及|邀请|和|与|及))"
    rf"({_NAME_TOKEN})(?={_TITLE}|{_ACTION}|[和与及]{_NAME_TOKEN}(?:{_TITLE}|{_ACTION}))"
)
# Only use given-name characters for tentative, standalone suggestions. Never
# require this limited set when a form label, phone or table supplies context.
_GIVEN = frozenset(
    "伟芳娜敏静丽强磊军洋勇艳杰娟涛明超秀霞刚桂英华慧巧美兰红玲雪琳飞阳斌宇文辉婷峰莉龙平云东鹏亮俊凯欣志博建"
    "国玉萍梅鑫蕾浩倩帅洁晨婧宁松晓燕波海丹雷毅然春媛冰彬轩振佳睿蕊豪坤颖瑞娅妍怡珊晶瑶凡雨翔帆萌皓成思雅馨一"
    "二三四五六七小清子恒琪茜梦源月辰悦远光林德生君荣宏天康泽丰川新昊良智"
)
# These can be personal names, but also common places, time or technical terms.
# Require a field or nearby phone for such ambiguous strings.
_AMBIGUOUS = frozenset(
    """
东山 光明 单一 国有 夏天 宁夏 安康 常年 平原 平安 广东 文明 文明村 文档 时间 明月 林业
水利 水平 水情 水文 水流 水源 水电 江南 海洋 田野 白云 白天 石林 统一 金华 金山 长江
阳光 高山 高峰 高新 黄山 黄河
""".split()
)
_STANDALONE = re.compile(rf"(?:^|[\r\n])[ \t]*(?:\d{{1,3}}[、. \t]+)?({_NAME_TOKEN})[ \t]*(?=[\r\n]|$)")
_NOT_NAMES = re.compile(
    r"^(?:办公室|项目部|值班室|工作组|岗位|职务|性别|年龄|序号|职称|总工程师|负责人|联系人|经办人|工程师|总经理|总工|技术员|管理员|"
    r"工作人员|相关人员|其他人员|领导|个人|本人|单位|公司|部门|姓名|电话|联系方式|手机号码?|"
    r"身份证号|说明|签字|签名|盖章|签章|日期|时间|见附件|见下表|见上表|同上|同下|详见|另附|"
    r"待.*|未.*|请.*|不.*|暂.*|填写.*|无|匿名|保密|空白|测试|测试人员|示例|未知|无数据|"
    r"[及与和栏].*|信息|电子|甲方|乙方|.*[部处科室组姓]|无.*|同.*|签名栏|职工|临时工|编写|民族|性别|地址|手机|邮箱|"
    r"全体|全员|集体|简介|简况|概况|一览|组成|方案|成果|同意|职责|分工|任务|全体成员|具体|组织|领导|所在|单位|有关|会同|职员|"
    r"张力|华东|华北|华中|华南|明天|周[一二三四五六日天]|星期.|单位|项目|公司|"
    r"材料|文件|资料|系统|网络|工程|建设|设计|施工|合同|管理|公司名称|客户名称|所属单位|"
    r"统一|固定|移动|公共|联系|正常|一般|其他|高温|高压|高程|周末|周一|星期|年度|本月|"
    r"水位|水文|水库|水质|水量|河道|流量|降雨|安全|安监|安排|时间|费用|金额|金属|任务|"
    r".*(?:办公室|部门|中心|委员会|办事处|分公司|小组|项目|工程|公司|单位|银行|医院|学校|大学|"
    r"机构|部门|科室|支队|大队|专线|自填|填写|填报|人员|号码|名单|说明|要求|联系|提供|负责))$"
)


def looks_like_name(value: str, *, labeled: bool = False) -> bool:
    s = "".join(value.split())
    if not re.fullmatch(rf"{_HAN}{{2,4}}", s) or _NOT_NAMES.fullmatch(s) or len(set(s)) == 1:
        return False
    if s.startswith(_DOUBLE):
        return len(s) >= 3
    return len(s) <= 3 and (s[0] in _SURNAMES or labeled)


def has_given_name_signal(value: str) -> bool:
    return value.startswith(_DOUBLE) or any(c in _GIVEN for c in value[1:])


# These words are also common actions in prose. Require a field separator
# before using them to extract a value, unlike an unambiguous label like 姓名.
_ACTION_LABELS = frozenset(
    "签字 签名 签署 成员 编制 审核 复核 批准 制表 校核 签发 核对 校对 填表 拟稿".split()
)


def chinese_names(
    text: str, phones: Iterable[tuple[int, int]], *, standalone: bool = True
) -> Iterator[tuple[str, bool]]:
    """Return source spellings and whether an inference needs explicit review."""
    folded = text.translate(_FOLD)
    claimed: set[int] = set()

    def candidate(
        start: int, end: int, *, explicit: bool = False, weak: bool = False
    ) -> Iterator[tuple[str, bool]]:
        name = text[start:end]
        if (
            start in claimed
            or (weak and contact_key(name) in _AMBIGUOUS)
            or not looks_like_name(name, labeled=explicit)
        ):
            return
        claimed.add(start)
        yield name, weak or not looks_like_name(name)

    for m in _LABELED.finditer(folded):
        start, end = m.span("name")
        label = re.sub(r"\s+", "", m["label"])
        separator = folded[m.end("label") : start]
        if label in _ACTION_LABELS and not separator:
            continue
        explicit = ":" in separator
        if not looks_like_name(text[start:end], labeled=explicit):
            continue
        yield from candidate(start, end, explicit=explicit)
        while more := _MORE_NAME.match(folded, end):
            start, end = more.span(1)
            if not looks_like_name(text[start:end]):
                break
            yield from candidate(start, end)

    for a, b in phones:
        base = max(0, a - 32)
        m = _BEFORE_PHONE.search(folded[base:a])
        if m:
            yield from candidate(base + m.start(1), base + m.end(1))
        m = _AFTER_PHONE.match(folded, b)
        if m:
            yield from candidate(*m.span(1))
    for m in _PROSE.finditer(folded):
        if (
            m.start() < m.start(1)
            or has_given_name_signal(m[1])
            or re.match(_TITLE, folded[m.end() : m.end() + 5])
        ):
            yield from candidate(*m.span(1))

    # An isolated roster may be worth showing. Lists embedded in prose are
    # usually enumerations of ordinary nouns, especially technical vocabulary.
    for m in re.finditer(
        rf"(?:^|[\r\n\t])[ ]*({_HAN}{{2,4}}(?:(?:[、，,和与及]| +){_HAN}{{2,4}})+)[ ]*(?=[\r\n\t]|$)",
        folded,
    ):
        names = list(re.finditer(r"[^\s、，,和与及]+", m[1]))
        if (
            len(names) >= 2
            and all(looks_like_name(n[0]) for n in names)
            and any(has_given_name_signal(n[0]) for n in names)
        ):
            for n in names:
                yield from candidate(m.start(1) + n.start(), m.start(1) + n.end(), weak=True)

    # A name column is meaningful even if the phone is two columns away.
    # Two spaces separate columns, one may be letter spacing inside a name.
    column: int | None = None
    offset = 0
    for row in folded.splitlines(keepends=True):
        cells = list(re.finditer(r"[^ \t|,，\r\n]+(?: [^ \t|,，\r\n]+)*", row))
        header = next((i for i, c in enumerate(cells) if c[0].replace(" ", "") in _NAME_LABELS), None)
        if header is not None:
            column = header
        elif not cells or (column is not None and column >= len(cells)):
            column = None
        elif column is not None:
            c = cells[column]
            if looks_like_name(c[0]):
                yield from candidate(offset + c.start(), offset + c.end())
            elif len(cells) == 1:
                column = None
        offset += len(row)

    if not standalone:
        return
    for m in _STANDALONE.finditer(folded):
        value = contact_key(m[1])
        if value.startswith(_DOUBLE) or all(c in _GIVEN for c in value[1:]):
            yield from candidate(*m.span(1), weak=True)
