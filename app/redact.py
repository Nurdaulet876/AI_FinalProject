"""Обезличивание: правила + Natasha, метки вида [ФИО_1], таблица соответствий.

Таблица «метка → значение» возвращается вызывающему коду и отдаётся браузеру один
раз. Этот модуль ничего не пишет в лог и на диск; таблица исключена из repr.

Порядок важен: сначала точные правила (email, IBAN, ИИН…), затем адреса, затем имена.
Фрагменты не пересекаются: занятое более точным правилом имя или адрес не перекроет.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache


@dataclass(frozen=True)
class Redaction:
    text: str
    mapping: dict[str, str] = field(repr=False)


@dataclass(frozen=True)
class _Span:
    start: int
    stop: int
    label: str
    key: object  # одинаковый ключ → одна метка


def redact(text: str) -> Redaction:
    """Заменяет персональные данные метками; одинаковые значения получают одну метку."""
    return _replace(text, find_spans(text))


# Граница между версиями: \0 не пробел, и правила адресов и имён через неё не переходят.
_BOUNDARY = "\n\n\0\n\n"


def redact_pair(first: str, second: str) -> tuple[str, str, dict[str, str]]:
    """Две версии одного договора с общими метками: один человек — одна метка в обеих."""
    result = redact(first.replace("\0", "") + _BOUNDARY + second.replace("\0", ""))
    parts = result.text.split(_BOUNDARY)
    if len(parts) != 2:
        raise ValueError("граница между версиями повреждена при обезличивании")
    return parts[0], parts[1], result.mapping


def find_spans(text: str) -> list[_Span]:
    """Что будет заменено: непересекающиеся фрагменты по порядку (нужно eval)."""
    spans: list[_Span] = []
    for finder in (_find_exact, _find_addresses, _find_names):
        for span in finder(text):
            if all(span.stop <= s.start or span.start >= s.stop for s in spans):
                spans.append(span)
    return sorted(spans, key=lambda span: span.start)


def _replace(text: str, spans: list[_Span]) -> Redaction:
    labels: dict[tuple[str, object], str] = {}
    counters: dict[str, int] = {}
    mapping: dict[str, str] = {}
    parts = []
    position = 0
    for span in spans:
        group = (span.label, span.key)
        if group not in labels:
            number = counters.get(span.label, 0) + 1
            # В исходном тексте уже может стоять буквальная «[ФИО_1]».
            while f"[{span.label}_{number}]" in text:
                number += 1
            counters[span.label] = number
            labels[group] = f"[{span.label}_{number}]"
        label = labels[group]
        value = _squash(text[span.start : span.stop])
        # Для человека показываем самую полную форму: «Иванов И. И.» → «Иванов Иван Иванович».
        if label not in mapping or (span.label == "ФИО" and _letters(value) > _letters(mapping[label]) + 3):
            mapping[label] = value
        parts += [text[position : span.start], label]
        position = span.stop
    parts.append(text[position:])
    return Redaction("".join(parts), mapping)


def _squash(value: str) -> str:
    return " ".join(value.split())


def _letters(value: str) -> int:
    return sum(char.isalpha() for char in value)


# ───────────── Точные правила ─────────────

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IBAN = re.compile(r"\bKZ\s?\d{2}(?:\s?[A-Z0-9]){16}\b", re.IGNORECASE)
_TWELVE_DIGITS = re.compile(r"(?<!\d)\d{6}[ \u00a0]?\d{6}(?!\d)")
# Номер после «ИИН», не прошедший проверку (опечатка), всё равно нельзя отправлять в LLM.
_NUMBER_AFTER_IIN = re.compile(r"\b(?:ИИН|БИН|IIN|BIN)\b[\s:№/-]{0,5}(?P<value>\d[\d \u00a0]{6,14}\d)", re.I)

_DASH = r"[\s\u00a0\u2010-\u2013-]"
_PHONE = re.compile(rf"(?<![\d+])(?:\+?7|8){_DASH}{{0,3}}\(?[34789]\d\d\)?(?:{_DASH}{{0,3}}\d){{7}}(?!\d)")
# Городской номер без кода страны узнаётся только по слову «тел.».
_PHONE_AFTER_WORD = re.compile(
    rf"\b(?:тел(?:ефон)?|моб(?:ильный)?|phone|tel|mobile)\b[.:\s№]{{0,4}}(?P<value>\+?\(?\d(?:{_DASH}{{0,2}}[()]?{_DASH}{{0,2}}\d){{5,13}})(?!\d)",
    re.I,
)
_ID_DOC = re.compile(
    r"\b(?:удостоверени\w*|уд\.\s*личн\w*\.?|паспорт\w*|passport|id\s+card|identity\s+card)"
    r"(?:\s+(?:личности|гражданина|РК|РФ|сери[ияей]+|номер|number))*"
    r"[\s:]*(?:№|No\.)?\s*(?P<value>(?:[A-ZА-Я]{1,2}\s?)?\d{2}\s?\d{2}\s?(?:(?:№|номер)\s?)?\d{2,6})(?!\d)",
    re.I,
)


def _find_exact(text: str) -> Iterator[_Span]:
    for match in _EMAIL.finditer(text):
        yield _Span(*match.span(), "EMAIL", match[0].lower())
    for match in _IBAN.finditer(text):
        value = _compact(match[0])
        yield _Span(*match.span(), "IBAN" if _valid_iban(value) else "НОМЕР", value)
    for match in _TWELVE_DIGITS.finditer(text):
        value = _compact(match[0])
        kind = _iin_or_bin(value)
        if kind:
            yield _Span(*match.span(), kind, value)
    for match in _NUMBER_AFTER_IIN.finditer(text):
        yield _Span(*match.span("value"), "НОМЕР", _compact(match["value"]))
    for match in _ID_DOC.finditer(text):
        yield _Span(*match.span("value"), "ДОКУМЕНТ", _compact(match["value"]))
    for match in _PHONE.finditer(text):
        yield _Span(*match.span(), "ТЕЛЕФОН", _digits(match[0])[-10:])
    for match in _PHONE_AFTER_WORD.finditer(text):
        yield _Span(*match.span("value"), "ТЕЛЕФОН", _digits(match["value"])[-10:])


def _compact(value: str) -> str:
    return "".join(char for char in value if char.isalnum()).upper()


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _iin_or_bin(value: str) -> str | None:
    """ИИН начинается с даты рождения ГГММДД, БИН — с ГГММ и типа 4–6 на пятом месте."""
    if not 1 <= int(value[2:4]) <= 12 or not _valid_checksum(value):
        return None
    if value[4] in "456":
        return "БИН"
    return "ИИН" if 1 <= int(value[4:6]) <= 31 else None


def _valid_checksum(value: str) -> bool:
    digits = [int(char) for char in value]
    # Второй набор весов применяется, только если первый дал остаток 10.
    for weights in (range(1, 12), (3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2)):
        check = sum(digit * weight for digit, weight in zip(digits, weights)) % 11
        if check < 10:
            return check == digits[11]
    return False


def _valid_iban(value: str) -> bool:
    rearranged = value[4:] + value[:4]
    return int("".join(str(int(char, 36)) for char in rearranged)) % 97 == 1


# ───────────── Роли сторон: не имена ─────────────

_ROLE = re.compile(
    r"(?:арендодател|арендатор|субарендатор|наймодател|нанимател|исполнител|заказчик|клиент|абонент"
    r"|слушател|покупател|продав|поставщик|поклажедател|хранител|подрядчик|оператор|агент|принципал"
    r"|заёмщик|заемщик|займодав|кредитор|должник|плательщик|получател|пользовател|правообладател"
    r"|лицензиар|лицензиат|собственник|владел|представител|директор|сторон|договор)[а-яё]{0,4}"
    r"|ип|тоо|ао|ооо|гражданин\w*|гражданк\w*|господин\w*|госпож\w*"
    r"|landlord|tenant|owner|renter|lessor|lessee|consultant|client|customer|supplier|vendor|buyer"
    r"|seller|provider|subscriber|contractor|borrower|lender|licensor|licensee|agent|party|parties"
    r"|agreement|contract|the|this|between|and|mr|mrs|ms|dr|iin|bin|signed|signature|name|dear",
    re.IGNORECASE,
)

# ───────────── Адреса ─────────────

_UP = "А-ЯЁӘҒҚҢӨҰҮҺІ"
_LOW = "а-яёәғқңөұүһі"
_RU_WORD = rf"[{_UP}][{_UP}{_LOW}]*(?:-[{_UP}{_LOW}\d]+)*"
_RU_NAME = (
    rf"(?:\d+(?:-?[{_LOW}]{{1,2}})?\s+)?{_RU_WORD}\.?"
    rf"(?:\s+(?:{_RU_WORD}|хана|батыра|би|ата|ана|акына|сал)\b){{0,3}}"
)
_SEP = r"\s*,?\s*"
_RU_CITY = rf"(?:(?i:г|гор|с|пос|п)\.|(?i:город[еа]?|сел[оеа]|пос[её]л(?:ок|ке|ка)|аул[еа]?))\s*{_RU_WORD}(?:\s{_RU_WORD})?"
_RU_REGION = rf"(?:{_RU_WORD}\s+(?i:область|обл\.|район|р-н)|(?i:республика\s+)?Казахстан|РК)"
_RU_STREET = (
    r"(?:(?i:ул|пр|просп|пер|бул|мкр|пл|наб|ш)\.|(?i:пр-т|пр-кт|б-р|мкрн|мкр|ЖК)\b"
    r"|(?i:улиц[аеуы]|проспект[еау]?|переул(?:ок|ке|ка)|бульвар[еа]?|микрорайон[еа]?|шоссе|площад[ьи]"
    r"|набережн(?:ая|ой)|тракт[еа]?)\b)"
    rf"\s*[«\"]?(?:{_RU_NAME}|\d+(?=\s*,))[»\"]?"
)
_HOUSE_NUMBER = rf"\d+(?:[{_UP}{_LOW}](?![{_UP}{_LOW}]))?(?:\s?/\s?\d+)?"
_RU_UNIT = (
    r"(?:\b(?i:д|стр|корп|к|кв|оф|ком|комн|пом|уч)\.?(?=\s*№?\s*\d)|(?i:дом[еа]?|строени[ея]|корпус[еа]?|блок[еа]?"
    r"|квартир[аеуы]|офис[еа]?|комнат[аеуы]|помещени[ея])\b)"
    rf"\s*№?\s*{_HOUSE_NUMBER}(?!\s*м\b)"
)
# Номер дома без «д.»: «ул. Абая, 150». Пробел, а не перенос: иначе захватится номер пункта.
_RU_BARE_HOUSE = rf",?[ \u00a0]+{_HOUSE_NUMBER}(?![\d.]*\d|\s*(?:тенге|м\b|%))"
_RU_TAIL = rf"(?:{_RU_BARE_HOUSE})?(?:{_SEP}{_RU_UNIT})*"
_RU_PREFIX = rf"(?:\d{{6}}\s*,\s*)?(?:{_RU_REGION}\s*,\s*)*"
_ADDRESS_RU = re.compile(
    rf"(?<!\w){_RU_PREFIX}(?:"
    rf"(?:{_RU_CITY}{_SEP})?(?:{_RU_REGION}\s*,\s*)?{_RU_STREET}(?:\s*,\s*{_RU_STREET})?{_RU_TAIL}"
    rf"|{_RU_CITY}\s*,\s*(?:{_RU_NAME}{_RU_BARE_HOUSE}(?:{_SEP}{_RU_UNIT})*|{_RU_UNIT}(?:{_SEP}{_RU_UNIT})*)"
    rf")"
)

_EN_WORD = r"[A-Z][A-Za-z'’-]+"
_EN_UNIT = r"(?:(?i:apartment|apt|flat|house|office|suite|unit|room|building|block)\b\.?\s*(?:No\.\s*)?#?\d+[A-Za-z]?)"
_EN_STREET = (
    rf"(?:\d+[A-Za-z]?(?:/\d+)?\s*,?\s+)?(?:{_EN_WORD}\s+){{1,3}}"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Drive|Highway|Microdistrict|Square)\b\.?"
)
_ADDRESS_EN = re.compile(
    rf"\b(?:{_EN_UNIT}\s*,\s*)*{_EN_STREET}(?:\s*,?\s*\d+[A-Za-z]?\b(?!\.\d))?(?:\s*,\s*{_EN_UNIT})*"
    rf"(?:\s*,\s*(?!(?:{_ROLE.pattern})\b){_EN_WORD})?(?:\s*,\s*\d{{6}})?(?:\s*,\s*Kazakhstan)?"
)


def _find_addresses(text: str) -> Iterator[_Span]:
    for pattern in (_ADDRESS_RU, _ADDRESS_EN):
        for match in pattern.finditer(text):
            value = match[0].rstrip(" ,\n")
            yield _Span(match.start(), match.start() + len(value), "АДРЕС", _squash(value).casefold())


# ───────────── Имена ─────────────

_INITIALS_RU = rf"[{_UP}]\.\s?(?:[{_UP}]\.)?"
_PATRONYMIC = r"(?:ович|евич|ьич|[иы]нич|овн|евн|иничн|ичн|ұлы|улы|[кқ]ызы)[а-яё]{0,3}"
_RU_PATRONYMIC = rf"[{_UP}][{_UP}{_LOW}]*(?i:{_PATRONYMIC})\b"
_NAME_RU = re.compile(
    # Фамилия Имя Отчество; Имя Отчество с фамилией после или без неё
    rf"\b(?!(?i:{_ROLE.pattern})\b)(?:{_RU_WORD}\s+){{2}}{_RU_PATRONYMIC}"
    rf"|\b(?!(?i:{_ROLE.pattern})\b){_RU_WORD}\s+{_RU_PATRONYMIC}(?:[ \u00a0]{_RU_WORD})?"
    rf"|\b{_RU_WORD}\s+{_INITIALS_RU}"
    rf"|(?<!\w){_INITIALS_RU}\s?{_RU_WORD}"
)
_PATRONYMIC_WORD = re.compile(rf"[{_UP}{_LOW}]+{_PATRONYMIC}", re.IGNORECASE)

_EN_FULL = rf"{_EN_WORD}(?:\s+(?:[A-Z]\.|{_EN_WORD})){{1,3}}+"
_COMPANY = re.compile(r"\b(?:LLP|LLC|Ltd|Limited|Inc|JSC|GmbH|Corp|PLC)\b")
# Natasha не видит английских имён. Словарь ловит имя там, где рядом нет роли или ИИН.
# Имён, совпадающих с обычными словами договора (Grant, Will, Mark, May), здесь нет намеренно.
_EN_FIRST_NAMES = """
Aaron Adam Adrian Alan Albert Alex Alexander Alexandra Alice Alison Amanda Amelia Amy Andrea Andrew
Angela Anna Anne Anthony Arthur Ashley Barbara Benjamin Brian Carol Caroline Catherine Charles
Charlotte Chloe Christina Christine Christopher Claire Daniel David Deborah Dennis Diana Donald
Dorothy Edward Elena Eleanor Elizabeth Ella Emily Emma Eric Ethan Eva Evelyn Fiona Frank George
Gerald Grace Hannah Harold Harry Heather Helen Henry Isabella Jack Jacob James Jane Janet Jason
Jeffrey Jennifer Jeremy Jessica Joan John Jonathan Joseph Joshua Julia Julie Justin Karen Katherine
Kathleen Keith Kelly Kenneth Kevin Kimberly Larry Laura Lauren Lawrence Leo Liam Linda Lisa Louis
Lucas Lucy Margaret Maria Marcus Marie Martin Mary Matthew Megan Melissa Mia Michael Michelle Natalie
Nathan Nicholas Nicole Noah Nora Oliver Olivia Oscar Pamela Patricia Patrick Paul Peter Philip Rachel
Raymond Rebecca Richard Robert Roger Ronald Ruth Ryan Samantha Samuel Sandra Sarah Scott Sean Sharon
Simon Sophia Sophie Sofia Stephanie Stephen Steven Susan Theresa Thomas Timothy Tyler Victor Victoria
Vincent Walter William Zoe
Abai Adil Aidar Aidos Aigerim Aigul Ainur Akmaral Alia Aliya Alibek Alikhan Alisher Almas Altynai Arman
Arsen Asel Askar Askhat Assel Azamat Bakhyt Bauyrzhan Bekzat Botagoz Dana Daniyar Dauren Dias Dina
Dinara Erlan Galymzhan Gulnara Gulnaz Ilyas Kairat Kamila Karina Madina Maksat Marat Nurlan Nursultan
Olzhas Raushan Ruslan Sabina Saltanat Samat Sanzhar Saule Serik Sultan Talgat Temirlan Timur Togzhan
Yerlan Yernar Zarina Zhanar Zhanna
Aleksandr Aleksey Alexey Anastasia Andrey Anton Artem Boris Denis Dmitry Ekaterina Evgeny Igor Irina
Ivan Kirill Konstantin Ksenia Larisa Lyudmila Maksim Marina Maxim Mikhail Nadezhda Natalia Nikita
Nikolay Oksana Oleg Olga Pavel Polina Roman Sergei Sergey Stanislav Svetlana Tatiana Vadim Valentina
Vasily Viktor Vladimir Vyacheslav Yana Yulia Yuri
""".split()

_NAME_EN = re.compile(
    # После роли с «:» или «,», после обращения, после «between … and» или перед ИИН/паспортом.
    rf"(?:\b(?i:{_ROLE.pattern}|signed\s+by|full\s+name)\s*[:,]\s*|\b(?:between|Mr|Mrs|Ms|Dr)\b\.?\s+)"
    rf"(?P<after>{_EN_FULL}|(?:[A-Z]\.\s?){{1,2}}{_EN_WORD})"
    rf"|\b(?P<before>{_EN_FULL})(?=\s*[,(]?\s*(?i:IIN|ИИН|passport|паспорт|ID\s+card)\b)"
    rf"|\b(?P<known>(?:{'|'.join(_EN_FIRST_NAMES)})\s+(?:[A-Z]\.\s*)?{_EN_WORD}(?:[ ]{_EN_WORD})?)"
)
_NAME_AFTER_AND = re.compile(rf"\bbetween\b[^.;]{{1,200}}?\band\s+(?P<name>{_EN_FULL})")
_TITLE_EN = re.compile(rf"\b(?:Mr|Mrs|Ms|Dr)\b\.?\s+(?P<name>{_EN_WORD})")

_CASE_ENDING = re.compile(r"(?:ого|ому|ыми|ими|ым|им|ом|ем|ой|ей|ую|юю|ая|яя|ий|ый|ою|а|я|у|ю|е|ы|и|й|ь)$")


@dataclass(frozen=True)
class _Person:
    """Фамилия без падежного окончания и инициалы: по ним сходятся формы одного имени."""

    surname: str
    first: str = ""
    middle: str = ""

    def matches(self, other: "_Person") -> bool:
        return self.surname == other.surname and all(
            not a or not b or a == b
            for a, b in ((self.first, other.first), (self.middle, other.middle))
        )


def _find_names(text: str) -> Iterator[_Span]:
    found = {}
    for start, stop in _name_candidates(text):
        start, stop = _trim_roles(text, start, stop)
        if start < stop and not any(start < b and a < stop for a, b in found):
            found[start, stop] = _parse_person(text[start:stop])

    # Полные формы первыми: краткая «Иванов И.» должна присоединиться к уже известному человеку.
    people: list[_Person] = []
    ordered = sorted(found.items(), key=lambda item: -bool(item[1].first) - bool(item[1].middle))
    for (start, stop), person in ordered:
        yield _Span(start, stop, "ФИО", _identify(person, people))

    # Повторы, которые не распознаны сами по себе: сначала имя целиком, потом одна фамилия.
    for (start, stop), person in ordered:
        literal = r"\s+".join(map(re.escape, text[start:stop].split()))
        for match in re.finditer(rf"(?<!\w){literal}(?!\w)", text, re.IGNORECASE):
            yield _Span(*match.span(), "ФИО", _identify(person, people))
    for surname in {person.surname for person in people}:
        for match in _surname_pattern(surname).finditer(text):
            yield _Span(*match.span(), "ФИО", _identify(_parse_person(match[0]), people))


def _identify(person: _Person, people: list[_Person]) -> _Person:
    """Известный человек, если совпадение единственное; иначе новый."""
    if person in people:
        return person
    matches = [known for known in people if known.matches(person)]
    if len(matches) == 1:
        return matches[0]
    people.append(person)
    return person


def _surname_pattern(surname: str) -> re.Pattern[str]:
    if re.match(r"[a-z]", surname):
        return re.compile(rf"\b(?:[A-Z]\.\s?)?(?:{re.escape(surname.title())}|{re.escape(surname.upper())})\b")
    ending = rf"[{_LOW}{_UP}]{{0,3}}" if len(surname) > 3 else ""
    return re.compile(rf"\b(?:{re.escape(surname.capitalize())}|{re.escape(surname.upper())}){ending}\b")


def _name_candidates(text: str) -> Iterator[tuple[int, int]]:
    for match in _NAME_RU.finditer(text):
        yield match.span()
    for match in _NAME_EN.finditer(text):
        if _COMPANY.search(match[0]):
            continue
        yield match.span(match.lastgroup)
    for pattern in (_NAME_AFTER_AND, _TITLE_EN):
        for match in pattern.finditer(text):
            if not _COMPANY.search(match[0]):
                yield match.span("name")
    for start, stop in _natasha_people(text):
        words = re.findall(r"\w+", text[start:stop])
        # Одиночное слово Natasha часто путает с ролью или заголовком — сверяем со словарём имён.
        if len(words) > 1 or (words and _is_known_name(words[0])):
            yield start, stop


def _trim_roles(text: str, start: int, stop: int) -> tuple[int, int]:
    """Убирает по краям роли: «Арендатор Иванов Иван» → «Иванов Иван»."""
    words = [
        (start + m.start(), start + m.end()) for m in re.finditer(r"[\w'’-]+\.?", text[start:stop])
    ]
    is_role = lambda word: _ROLE.fullmatch(text[word[0] : word[1]].rstrip("."))
    while words and is_role(words[0]):
        words.pop(0)
    while words and is_role(words[-1]):
        words.pop()
    if not words or not any(text[a:b].rstrip(".")[1:] for a, b in words):
        return start, start
    return words[0][0], words[-1][1]


def _parse_person(value: str) -> _Person:
    words = re.findall(r"[\w'’-]+", value)
    if re.match(r"[A-Za-z]", words[-1]):
        first = words[0][0].lower() if len(words) > 1 else ""
        return _Person(words[-1].lower(), first)

    full = [word for word in words if len(word) > 1]
    initials = [word.lower() for word in words if len(word) == 1]
    if initials:
        return _Person(_stem(full[0]), *initials[:2])
    patronymic = next((i for i, word in enumerate(words) if i and _PATRONYMIC_WORD.fullmatch(word)), None)
    if patronymic == 1 and len(words) == 3:  # Имя Отчество Фамилия
        return _Person(_stem(words[2]), words[0][0].lower(), words[1][0].lower())
    if len(words) == 2 and patronymic is None and _is_known_name(words[0], "Name"):
        return _Person(_stem(words[1]), words[0][0].lower())
    return _Person(_stem(words[0]), *(word[0].lower() for word in words[1:3]))


def _stem(surname: str) -> str:
    surname = surname.lower()
    stem = _CASE_ENDING.sub("", surname)
    return stem if len(stem) > 2 else surname


@lru_cache(maxsize=1)
def _natasha():
    # Загрузка моделей занимает секунды, поэтому один раз и только при первом вызове.
    from natasha import NewsEmbedding, NewsNERTagger, Segmenter
    from pymorphy2 import MorphAnalyzer

    return Segmenter(), NewsNERTagger(NewsEmbedding()), MorphAnalyzer()


def _natasha_people(text: str) -> Iterator[tuple[int, int]]:
    from natasha import Doc

    segmenter, tagger, _ = _natasha()
    doc = Doc(text)
    doc.segment(segmenter)
    if not doc.tokens:
        return
    doc.tag_ner(tagger)
    for span in doc.spans:
        if span.type == "PER":
            yield span.start, span.stop


def _is_known_name(word: str, *kinds: str) -> bool:
    kinds = kinds or ("Name", "Surn", "Patr")
    return word[0].isupper() and any(
        kind in parse.tag for parse in _natasha()[2].parse(word) for kind in kinds
    )
