# Сессия 3: обезличивание

Экспорт Claude Code (`/export`), только сессия 3. Имя пользователя Windows и email заменены метками.

```text
❯ Сессия 3. Реализуй app/redact.py по разделу 5 PLAN.md: правила для ИИН/БИН (с
  проверкой контрольной суммы), телефонов KZ/RU, email, IBAN KZ, номеров
  документов; Natasha для ФИО и адресов. Одинаковые значения → одна метка вида
  [ФИО_1]. Функция возвращает обезличенный текст и таблицу соответствий;
  таблица нигде не сохраняется и не логируется. Тесты на data/gold: recall по
  каждому типу, отдельный тест, что ИИН с неверной контрольной суммой не
  считается ИИН. Сначала план.

● Прежде чем писать план, проверю, как Natasha справляется с нашими документами:
  от этого зависит подход к именам и адресам.

  Made 1 scratchpad edit +41, ran 1 shell command (ctrl+o to expand)

● План сессии 3 ждёт ваших комментариев в C:\Users\[USER]\AppData\Local\Temp\clau
  de\s\244599853787\scratchpad\plan-for-review.md: в нём три вопроса (английские
  имена, ИИН с опечаткой, лишняя папка в agent-logs/), и до вашей команды я
  ничего не меняю.
✻ Sautéed for 42s · done 11:13

❯ сделай так как считаешь наиболее правильным, главное чтобы все хорошо
  работало

● Принято. Решаю так: английские имена скрываю правилами, без spaCy; ИИН с
  опечаткой — меткой [НОМЕР_1]; файл из лишней папки не удаляю, а переношу в
  agent-logs/all/.

● Write(app\redact.py)
  ⎿  Added 372 lines, removed 1 line
        1  """Обезличивание: правила + Natasha, метки вида [ФИО_1], табли
           ца соответствий.
        2
        3 -Таблица соответствий не сохраняется на сервере и не логируется
          -. Реализация — сессия 3.
        3 +Таблица «метка → значение» возвращается вызывающему коду и отд
          +аётся браузеру один
        4 +раз. Этот модуль ничего не пишет в лог и на диск; таблица искл
          +ючена из repr.
        5 +
        6 +Порядок важен: сначала точные правила (email, IBAN, ИИН…), зат
          +ем адреса, затем имена.
        7 +Фрагменты не пересекаются: занятое более точным правилом имя и
          +ли адрес не перекроет.
        8  """
        9 +
       10 +import re
       11 +from collections.abc import Iterator
       12 +from dataclasses import dataclass, field
       13 +from functools import lru_cache
       14 +
       15 +
       16 +@dataclass(frozen=True)
       17 +class Redaction:
       18 +    text: str
       19 +    mapping: dict[str, str] = field(repr=False)
       20 +
       21 +
       22 +@dataclass(frozen=True)
       23 +class _Span:
       24 +    start: int
       25 +    stop: int
       26 +    label: str
       27 +    key: object  # одинаковый ключ → одна метка
       28 +
       29 +
       30 +def redact(text: str) -> Redaction:
       31 +    """Заменяет персональные данные метками; одинаковые значен
          +ия получают одну метку."""
       32 +    spans: list[_Span] = []
       33 +    for finder in (_find_exact, _find_addresses, _find_names):
       34 +        for span in finder(text):
       35 +            if all(span.stop <= s.start or span.start >= s.sto
          +p for s in spans):
       36 +                spans.append(span)
       37 +    return _replace(text, sorted(spans, key=lambda span: span.
          +start))
       38 +
       39 +
       40 +def _replace(text: str, spans: list[_Span]) -> Redaction:
       41 +    labels: dict[tuple[str, object], str] = {}
       42 +    counters: dict[str, int] = {}
       43 +    mapping: dict[str, str] = {}
       44 +    parts = []
       45 +    position = 0
       46 +    for span in spans:
       47 +        group = (span.label, span.key)
       48 +        if group not in labels:
       49 +            number = counters.get(span.label, 0) + 1
       50 +            # В исходном тексте уже может стоять буквальная «[
          +ФИО_1]».
       51 +            while f"[{span.label}_{number}]" in text:
       52 +                number += 1
       53 +            counters[span.label] = number
       54 +            labels[group] = f"[{span.label}_{number}]"
       55 +        label = labels[group]
       56 +        value = _squash(text[span.start : span.stop])
       57 +        # Для человека показываем самую полную форму: «Иванов
          +И. И.» → «Иванов Иван Иванович».
       58 +        if label not in mapping or (span.label == "ФИО" and _l
          +etters(value) > _letters(mapping[label]) + 3):
       59 +            mapping[label] = value
       60 +        parts += [text[position : span.start], label]
       61 +        position = span.stop
       62 +    parts.append(text[position:])
       63 +    return Redaction("".join(parts), mapping)
       64 +
       65 +
       66 +def _squash(value: str) -> str:
       67 +    return " ".join(value.split())
       68 +
       69 +
       70 +def _letters(value: str) -> int:
       71 +    return sum(char.isalpha() for char in value)
       72 +
       73 +
       74 +# ───────────── Точные правила ─────────────
       75 +
       76 +_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
       77 +_IBAN = re.compile(r"\bKZ\s?\d{2}(?:\s?[A-Z0-9]){16}\b", re.IG
          +NORECASE)
       78 +_TWELVE_DIGITS = re.compile(r"(?<!\d)\d{6}[ \u00a0]?\d{6}(?!\d
          +)")
       79 +# Номер после «ИИН», не прошедший проверку (опечатка), всё рав
          +но нельзя отправлять в LLM.
       80 +_NUMBER_AFTER_IIN = re.compile(r"\b(?:ИИН|БИН|IIN|BIN)\b[\s:№/
          +-]{0,5}(?P<value>\d[\d \u00a0]{6,14}\d)", re.I)
       81 +
       82 +_DASH = r"[\s\u00a0\u2010-\u2013-]"
       83 +_PHONE = re.compile(rf"(?<![\d+])(?:\+?7|8){_DASH}{{0,3}}\(?[3
          +4789]\d\d\)?(?:{_DASH}{{0,3}}\d){{7}}(?!\d)")
       84 +# Городской номер без кода страны узнаётся только по слову «те
          +л.».
       85 +_PHONE_AFTER_WORD = re.compile(
       86 +    rf"\b(?:тел(?:ефон)?|моб(?:ильный)?|phone|tel|mobile)\b[.:
          +\s№]{{0,4}}(?P<value>\+?\(?\d(?:{_DASH}{{0,2}}[()]?{_DASH}{{0,
          +2}}\d){{5,13}})(?!\d)",
       87 +    re.I,
       88 +)
       89 +_ID_DOC = re.compile(
       90 +    r"\b(?:удостоверени\w*|уд\.\s*личн\w*\.?|паспорт\w*|passpo
          +rt|id\s+card|identity\s+card)"
       91 +    r"(?:\s+(?:личности|гражданина|РК|РФ|сери[ияей]+|номер|num
          +ber))*"
       92 +    r"[\s:]*(?:№|No\.)?\s*(?P<value>(?:[A-ZА-Я]{1,2}\s?)?\d{2}
          +\s?\d{2}\s?(?:№\s?)?\d{2,6})(?!\d)",
       93 +    re.I,
       94 +)
       95 +
       96 +
       97 +def _find_exact(text: str) -> Iterator[_Span]:
       98 +    for match in _EMAIL.finditer(text):
       99 +        yield _Span(*match.span(), "EMAIL", match[0].lower())
      100 +    for match in _IBAN.finditer(text):
      101 +        value = _compact(match[0])
      102 +        yield _Span(*match.span(), "IBAN" if _valid_iban(value
          +) else "НОМЕР", value)
      103 +    for match in _TWELVE_DIGITS.finditer(text):
      104 +        value = _compact(match[0])
      105 +        kind = _iin_or_bin(value)
      106 +        if kind:
      107 +            yield _Span(*match.span(), kind, value)
      108 +    for match in _NUMBER_AFTER_IIN.finditer(text):
      109 +        yield _Span(*match.span("value"), "НОМЕР", _compact(ma
          +tch["value"]))
      110 +    for match in _ID_DOC.finditer(text):
      111 +        yield _Span(*match.span("value"), "ДОКУМЕНТ", _compact
          +(match["value"]))
      112 +    for match in _PHONE.finditer(text):
      113 +        yield _Span(*match.span(), "ТЕЛЕФОН", _digits(match[0]
          +)[-10:])
      114 +    for match in _PHONE_AFTER_WORD.finditer(text):
      115 +        yield _Span(*match.span("value"), "ТЕЛЕФОН", _digits(m
          +atch["value"])[-10:])
      116 +
      117 +
      118 +def _compact(value: str) -> str:
      119 +    return "".join(char for char in value if char.isalnum()).u
          +pper()
      120 +
      121 +
      122 +def _digits(value: str) -> str:
      123 +    return re.sub(r"\D", "", value)
      124 +
      125 +
      126 +def _iin_or_bin(value: str) -> str | None:
      127 +    """ИИН начинается с даты рождения ГГММДД, БИН — с ГГММ и т
          +ипа 4–6 на пятом месте."""
      128 +    if not 1 <= int(value[2:4]) <= 12 or not _valid_checksum(v
          +alue):
      129 +        return None
      130 +    if value[4] in "456":
      131 +        return "БИН"
      132 +    return "ИИН" if 1 <= int(value[4:6]) <= 31 else None
      133 +
      134 +
      135 +def _valid_checksum(value: str) -> bool:
      136 +    digits = [int(char) for char in value]
      137 +    # Второй набор весов применяется, только если первый дал о
          +статок 10.
      138 +    for weights in (range(1, 12), (3, 4, 5, 6, 7, 8, 9, 10, 11
          +, 1, 2)):
      139 +        check = sum(digit * weight for digit, weight in zip(di
          +gits, weights)) % 11
      140 +        if check < 10:
      141 +            return check == digits[11]
      142 +    return False
      143 +
      144 +
      145 +def _valid_iban(value: str) -> bool:
      146 +    rearranged = value[4:] + value[:4]
      147 +    return int("".join(str(int(char, 36)) for char in rearrang
          +ed)) % 97 == 1
      148 +
      149 +
      150 +# ───────────── Роли сторон: не имена ─────────────
      151 +
      152 +_ROLE = re.compile(
      153 +    r"(?:арендодател|арендатор|субарендатор|наймодател|нанимат
          +ел|исполнител|заказчик|клиент|абонент"
      154 +    r"|слушател|покупател|продав|поставщик|поклажедател|хранит
          +ел|подрядчик|оператор|агент|принципал"
      155 +    r"|заёмщик|заемщик|займодав|кредитор|должник|плательщик|по
          +лучател|пользовател|правообладател"
      156 +    r"|лицензиар|лицензиат|собственник|владел|представител|дир
          +ектор|сторон|договор)[а-яё]{0,4}"
      157 +    r"|ип|тоо|ао|ооо|гражданин\w*|гражданк\w*|господин\w*|госп
          +ож\w*"
      158 +    r"|landlord|tenant|owner|renter|lessor|lessee|consultant|c
          +lient|customer|supplier|vendor|buyer"
      159 +    r"|seller|provider|subscriber|contractor|borrower|lender|l
          +icensor|licensee|agent|party|parties"
      160 +    r"|agreement|contract|the|this|between|and|mr|mrs|ms|dr|ii
          +n|bin|signed|signature|name|dear",
      161 +    re.IGNORECASE,
      162 +)
      163 +
      164 +# ───────────── Адреса ─────────────
      165 +
      166 +_UP = "А-ЯЁӘҒҚҢӨҰҮҺІ"
      167 +_LOW = "а-яёәғқңөұүһі"
      168 +_RU_WORD = rf"[{_UP}][{_UP}{_LOW}]*(?:-[{_UP}{_LOW}\d]+)*"
      169 +_RU_NAME = (
      170 +    rf"(?:\d+(?:-?[{_LOW}]{{1,2}})?\s+)?{_RU_WORD}\.?"
      171 +    rf"(?:\s+(?:{_RU_WORD}|хана|батыра|би|ата|ана|акына|сал)\b
          +){{0,3}}"
      172 +)
      173 +_SEP = r"\s*,?\s*"
      174 +_RU_CITY = rf"(?:(?i:г|гор|с|пос|п)\.|(?i:город[еа]?|сел[оеа]|
          +пос[её]л(?:ок|ке|ка)|аул[еа]?))\s*{_RU_WORD}(?:\s{_RU_WORD})?"
      175 +_RU_REGION = rf"(?:{_RU_WORD}\s+(?i:область|обл\.|район|р-н)|(
          +?i:республика\s+)?Казахстан|РК)"
      176 +_RU_STREET = (
      177 +    r"(?:(?i:ул|пр|просп|пер|бул|мкр|пл|наб|ш)\.|(?i:пр-т|пр-к
          +т|б-р|мкрн|мкр|ЖК)\b"
      178 +    r"|(?i:улиц[аеуы]|проспект[еау]?|переул(?:ок|ке|ка)|бульва
          +р[еа]?|микрорайон[еа]?|шоссе|площад[ьи]"
      179 +    r"|набережн(?:ая|ой)|тракт[еа]?)\b)"
      180 +    rf"\s*[«\"]?(?:{_RU_NAME}|\d+(?=\s*,))[»\"]?"
      181 +)
      182 +_HOUSE_NUMBER = rf"\d+(?:[{_UP}{_LOW}](?![{_UP}{_LOW}]))?(?:\s
          +?/\s?\d+)?"
      183 +_RU_UNIT = (
      184 +    r"(?:(?i:д|стр|корп|к|кв|оф|ком|комн|пом|уч)\.|(?i:дом[еа]
          +?|строени[ея]|корпус[еа]?|блок[еа]?"
      185 +    r"|квартир[аеуы]|офис[еа]?|комнат[аеуы]|помещени[ея])\b)"
      186 +    rf"\s*№?\s*{_HOUSE_NUMBER}(?!\s*м\b)"
      187 +)
      188 +# Номер дома без «д.»: «ул. Абая, 150». Пробел, а не перенос:
          +иначе захватится номер пункта.
      189 +_RU_BARE_HOUSE = rf",?[ \u00a0]+{_HOUSE_NUMBER}(?![\d.]*\d|\s*
          +(?:тенге|м\b|%))"
      190 +_RU_TAIL = rf"(?:{_RU_BARE_HOUSE})?(?:{_SEP}{_RU_UNIT})*"
      191 +_RU_PREFIX = rf"(?:\d{{6}}\s*,\s*)?(?:{_RU_REGION}\s*,\s*)*"
      192 +_ADDRESS_RU = re.compile(
      193 +    rf"(?<!\w){_RU_PREFIX}(?:"
      194 +    rf"(?:{_RU_CITY}{_SEP})?(?:{_RU_REGION}\s*,\s*)?{_RU_STREE
          +T}(?:\s*,\s*{_RU_STREET})?{_RU_TAIL}"
      195 +    rf"|{_RU_CITY}\s*,\s*(?:{_RU_NAME}{_RU_BARE_HOUSE}(?:{_SEP
          +}{_RU_UNIT})*|{_RU_UNIT}(?:{_SEP}{_RU_UNIT})*)"
      196 +    rf")"
      197 +)
      198 +
      199 +_EN_WORD = r"[A-Z][A-Za-z'’-]+"
      200 +_EN_UNIT = r"(?:(?i:apartment|apt|flat|house|office|suite|unit
          +|room|building|block)\b\.?\s*(?:No\.\s*)?#?\d+[A-Za-z]?)"
      201 +_EN_STREET = (
      202 +    rf"(?:\d+[A-Za-z]?(?:/\d+)?\s*,?\s+)?(?:{_EN_WORD}\s+){{1,
          +3}}"
      203 +    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Driv
          +e|Highway|Microdistrict|Square)\b\.?"
      204 +)
      205 +_ADDRESS_EN = re.compile(
      206 +    rf"\b(?:{_EN_UNIT}\s*,\s*)*{_EN_STREET}(?:\s*,?\s*\d+[A-Za
          +-z]?\b(?!\.\d))?(?:\s*,\s*{_EN_UNIT})*"
      207 +    rf"(?:\s*,\s*(?!(?:{_ROLE.pattern})\b){_EN_WORD})?(?:\s*,\
          +s*\d{{6}})?(?:\s*,\s*Kazakhstan)?"
      208 +)
      209 +
      210 +
      211 +def _find_addresses(text: str) -> Iterator[_Span]:
      212 +    for pattern in (_ADDRESS_RU, _ADDRESS_EN):
      213 +        for match in pattern.finditer(text):
      214 +            value = match[0].rstrip(" ,\n")
      215 +            yield _Span(match.start(), match.start() + len(val
          +ue), "АДРЕС", _squash(value).casefold())
      216 +
      217 +
      218 +# ───────────── Имена ─────────────
      219 +
      220 +_INITIALS_RU = rf"[{_UP}]\.\s?(?:[{_UP}]\.)?"
      221 +_PATRONYMIC = r"(?:ович|евич|ьич|[иы]нич|овн|евн|иничн|ичн|ұлы
          +|улы|[кқ]ызы)[а-яё]{0,3}"
      222 +_NAME_RU = re.compile(
      223 +    # Фамилия Имя Отчество, Имя Отчество Фамилия, Имя Отчество
      224 +    rf"\b(?:{_RU_WORD}\s+){{1,2}}[{_UP}][{_UP}{_LOW}]*(?i:{_PA
          +TRONYMIC})\b"
      225 +    rf"|\b{_RU_WORD}\s+{_INITIALS_RU}"
      226 +    rf"|(?<!\w){_INITIALS_RU}\s?{_RU_WORD}"
      227 +)
      228 +_PATRONYMIC_WORD = re.compile(rf"[{_UP}{_LOW}]+{_PATRONYMIC}",
          + re.IGNORECASE)
      229 +
      230 +_EN_FULL = rf"{_EN_WORD}(?:\s+(?:[A-Z]\.|{_EN_WORD})){{1,3}}+"
      231 +_EN_COMPANY = r"(?!\s+(?:LLP|LLC|Ltd|Inc|JSC|GmbH|Corp|PLC)\b)
          +"
      232 +_NAME_EN = re.compile(
      233 +    # После роли с двоеточием, после «between», после обращени
          +я или перед ИИН/паспортом.
      234 +    rf"(?:\b(?i:{_ROLE.pattern}|signed\s+by|full\s+name)\s*:\s
          +*|\b(?:between|Mr|Mrs|Ms|Dr)\b\.?\s+)"
      235 +    rf"(?P<after>{_EN_FULL}){_EN_COMPANY}"
      236 +    rf"|\b(?P<before>{_EN_FULL})(?=\s*[,(]?\s*(?i:IIN|ИИН|pass
          +port|паспорт|ID\s+card)\b)"
      237 +)
      238 +_TITLE_EN = re.compile(rf"\b(?:Mr|Mrs|Ms|Dr)\b\.?\s+(?P<name>{
          +_EN_WORD})")
      239 +
      240 +_CASE_ENDING = re.compile(r"(?:ого|ому|ыми|ими|ым|им|ом|ем|ой|
          +ей|ую|юю|ая|яя|ий|ый|ою|а|я|у|ю|е|ы|и|й|ь)$")
      241 +
      242 +
      243 +@dataclass(frozen=True)
      244 +class _Person:
      245 +    """Фамилия без падежного окончания и инициалы: по ним сход
          +ятся формы одного имени."""
      246 +
      247 +    surname: str
      248 +    first: str = ""
      249 +    middle: str = ""
      250 +
      251 +    def matches(self, other: "_Person") -> bool:
      252 +        return self.surname == other.surname and all(
      253 +            not a or not b or a == b
      254 +            for a, b in ((self.first, other.first), (self.midd
          +le, other.middle))
      255 +        )
      256 +
      257 +
      258 +def _find_names(text: str) -> Iterator[_Span]:
      259 +    found = {}
      260 +    for start, stop in _name_candidates(text):
      261 +        start, stop = _trim_roles(text, start, stop)
      262 +        if start < stop and not any(start < b and a < stop for
          + a, b in found):
      263 +            found[start, stop] = _parse_person(text[start:stop
          +])
      264 +
      265 +    # Полные формы первыми: краткая «Иванов И.» должна присоед
          +иниться к уже известному человеку.
      266 +    people: list[_Person] = []
      267 +    ordered = sorted(found.items(), key=lambda item: -bool(ite
          +m[1].first) - bool(item[1].middle))
      268 +    for (start, stop), person in ordered:
      269 +        yield _Span(start, stop, "ФИО", _identify(person, peop
          +le))
      270 +
      271 +    # Повторы одной фамилии, которые не распознаны сами по себ
          +е.
      272 +    for surname in {person.surname for person in people}:
      273 +        for match in _surname_pattern(surname).finditer(text):
      274 +            yield _Span(*match.span(), "ФИО", _identify(_parse
          +_person(match[0]), people))
      275 +
      276 +
      277 +def _identify(person: _Person, people: list[_Person]) -> _Pers
          +on:
      278 +    """Известный человек, если совпадение единственное; иначе
          +новый."""
      279 +    if person in people:
      280 +        return person
      281 +    matches = [known for known in people if known.matches(pers
          +on)]
      282 +    if len(matches) == 1:
      283 +        return matches[0]
      284 +    people.append(person)
      285 +    return person
      286 +
      287 +
      288 +def _surname_pattern(surname: str) -> re.Pattern[str]:
      289 +    if re.match(r"[a-z]", surname):
      290 +        return re.compile(rf"\b(?:[A-Z]\.\s?)?(?:{re.escape(su
          +rname.title())}|{re.escape(surname.upper())})\b")
      291 +    ending = rf"[{_LOW}{_UP}]{{0,3}}" if len(surname) > 3 else
          + ""
      292 +    return re.compile(rf"\b(?:{re.escape(surname.capitalize())
          +}|{re.escape(surname.upper())}){ending}\b")
      293 +
      294 +
      295 +def _name_candidates(text: str) -> Iterator[tuple[int, int]]:
      296 +    for match in _NAME_RU.finditer(text):
      297 +        yield match.span()
      298 +    for match in _NAME_EN.finditer(text):
      299 +        yield match.span("after" if match["after"] else "befor
          +e")
      300 +    for match in _TITLE_EN.finditer(text):
      301 +        yield match.span("name")
      302 +    for start, stop in _natasha_people(text):
      303 +        words = re.findall(r"\w+", text[start:stop])
      304 +        # Одиночное слово Natasha часто путает с ролью или заг
          +оловком — сверяем со словарём имён.
      305 +        if len(words) > 1 or (words and _is_known_name(words[0
          +])):
      306 +            yield start, stop
      307 +
      308 +
      309 +def _trim_roles(text: str, start: int, stop: int) -> tuple[int
          +, int]:
      310 +    """Убирает по краям роли: «Арендатор Иванов Иван» → «Ивано
          +в Иван»."""
      311 +    words = [
      312 +        (start + m.start(), start + m.end()) for m in re.findi
          +ter(r"[\w'’-]+\.?", text[start:stop])
      313 +    ]
      314 +    is_role = lambda word: _ROLE.fullmatch(text[word[0] : word
          +[1]].rstrip("."))
      315 +    while words and is_role(words[0]):
      316 +        words.pop(0)
      317 +    while words and is_role(words[-1]):
      318 +        words.pop()
      319 +    if not words or not any(text[a:b].rstrip(".")[1:] for a, b
          + in words):
      320 +        return start, start
      321 +    return words[0][0], words[-1][1]
      322 +
      323 +
      324 +def _parse_person(value: str) -> _Person:
      325 +    words = re.findall(r"[\w'’-]+", value)
      326 +    if re.match(r"[A-Za-z]", words[-1]):
      327 +        first = words[0][0].lower() if len(words) > 1 else ""
      328 +        return _Person(words[-1].lower(), first)
      329 +
      330 +    full = [word for word in words if len(word) > 1]
      331 +    initials = [word.lower() for word in words if len(word) ==
          + 1]
      332 +    if initials:
      333 +        return _Person(_stem(full[0]), *initials[:2])
      334 +    patronymic = next((i for i, word in enumerate(words) if i
          +and _PATRONYMIC_WORD.fullmatch(word)), None)
      335 +    if patronymic == 1 and len(words) == 3:  # Имя Отчество Фа
          +милия
      336 +        return _Person(_stem(words[2]), words[0][0].lower(), w
          +ords[1][0].lower())
      337 +    if len(words) == 2 and patronymic is None and _is_known_na
          +me(words[0], "Name"):
      338 +        return _Person(_stem(words[1]), words[0][0].lower())
      339 +    return _Person(_stem(words[0]), *(word[0].lower() for word
          + in words[1:3]))
      340 +
      341 +
      342 +def _stem(surname: str) -> str:
      343 +    surname = surname.lower()
      344 +    stem = _CASE_ENDING.sub("", surname)
      345 +    return stem if len(stem) > 2 else surname
      346 +
      347 +
      348 +@lru_cache(maxsize=1)
      349 +def _natasha():
      350 +    # Загрузка моделей занимает секунды, поэтому один раз и то
          +лько при первом вызове.
      351 +    from natasha import NewsEmbedding, NewsNERTagger, Segmente
          +r
      352 +    from pymorphy2 import MorphAnalyzer
      353 +
      354 +    return Segmenter(), NewsNERTagger(NewsEmbedding()), MorphA
          +nalyzer()
      355 +
      356 +
      357 +def _natasha_people(text: str) -> Iterator[tuple[int, int]]:
      358 +    from natasha import Doc
      359 +
      360 +    segmenter, tagger, _ = _natasha()
      361 +    doc = Doc(text)
      362 +    doc.segment(segmenter)
      363 +    if not doc.tokens:
      364 +        return
      365 +    doc.tag_ner(tagger)
      366 +    for span in doc.spans:
      367 +        if span.type == "PER":
      368 +            yield span.start, span.stop
      369 +
      370 +
      371 +def _is_known_name(word: str, *kinds: str) -> bool:
      372 +    kinds = kinds or ("Name", "Surn", "Patr")
      373 +    return word[0].isupper() and any(
      374 +        kind in parse.tag for parse in _natasha()[2].parse(wor
          +d) for kind in kinds
      375 +    )

● Write(tests\test_redact.py)
  ⎿  Wrote 245 lines to tests\test_redact.py
      1 import json
      2 import re
      3 from pathlib import Path
      4
      5 import pytest
      6
      7 from app.extract import extract_text
      8 from app.redact import redact
      9 from app.segment import segment
     … +236 lines (ctrl+o to expand)

  Ran 1 shell command (ctrl+o to expand)

● Recall на наших данных уже полный; ошибки остались только на лишних скрытиях и
  двух формах имён. Сейчас правлю код, тесты не трогаю. · summary

  Ran 1 shell command (ctrl+o to expand)

● 160 тестов проходят, но на части фраз утечки остались: английские имена без
  подсказки, «кв 12» без точки и паспорт в формате «серия … номер …». Закрываю
  их и добавляю словарь распространённых имён, включая казахские и русские в
  латинице. · summary

  Ran 2 shell commands (ctrl+o to expand)

● Сессия 3 готова: redact(text) заменяет персональные данные метками и
  возвращает таблицу «метка → значение». Все 167 тестов проходят, коммита ещё
  нет.

  Результат на data/gold
  - Recall 100% по всем 8 типам: ФИО, ИИН, БИН, телефон, email, IBAN, адрес,
    номер документа.
  - Лишнего не скрыто: роли, суммы, даты и названия компаний остались, ID
    пунктов не изменились.
  - Адреса, разорванные переносом строки (invoice_02, service_05), скрываются
    целиком.
  - Таблица не пишется ни в лог, ни на диск и не видна в repr; это проверяет
    отдельный тест.

  100% — оптимистичная цифра: правила я писал по этим же документам. Поэтому
  проверил и другие фразы, нашёл несколько утечек и закрыл их, например «кв 12»
  без точки и «Can Alice Stone…».

  Решения по вопросам из плана
  1. Английские имена: правила и словарь распространённых имён, без spaCy.
  2. ИИН с опечаткой: не считается ИИН, но после слова «ИИН» или «БИН»
     скрывается как [НОМЕР_1].
  3. Лишняя папка в agent-logs/: файл перенёс в agent-logs/all/, пустую папку
     удалил.

  Адреса ищут только мои правила: Natasha находила их кусками. Она осталась для
  русских ФИО.

  Что ещё может уйти в LLM
  - адрес без слова «улица» и без города: «живу на Абая 150»;
  - редкое английское имя, если рядом нет роли, обращения или ИИН;
  - имя без фамилии: «Alice shall pay»;
  - дата рождения и другие типы, которых нет в разделе 5 PLAN.md. Дату рождения
    я бы добавил.

  Иногда скрывается лишнее: в «Landlord: Property Management Office» название
  принято за имя.

  git diff --cached --stat
  app/redact.py        | 411 +
  tests/test_redact.py | 255 +

  Код лучше прочитать до коммита: на защите могут спросить про регулярные
  выражения. Сессия отмечена ★, поэтому потом выполните /export
  agent-logs/all/session-03.md.

  Закоммитить эти два файла в ветку main с сообщением feat: personal data
  redaction?

✻ Crunched for 4m 41s · done 11:21

❯ это уже законченная сессия 3?

● Почти: код и тесты сессии 3 готовы, но по вашим правилам сессия заканчивается
  коммитом, а его ещё нет. app/redact.py и tests/test_redact.py пока только в
  индексе.

  Осталось:
  1. Просмотреть код и подтвердить коммит.
  2. Сохранить лог: /export agent-logs/all/session-03.md. Сессия отмечена ★,
     поэтому нужна и копия в agent-logs/. Её я могу сделать сам и замаскировать
     ваше имя пользователя и email, как для сессии 1.

  Дату рождения можно добавить сейчас или отложить. В разделе 5 PLAN.md её нет,
  поэтому для сессии 3 она не обязательна.

  Для сессии 4 понадобится ключ Gemini в .env (GEMINI_API_KEY), но только для
  ручной проверки: тесты работают на FakeLLM. Ключ впишите в файл сами, в чат
  его не присылайте.

  Закоммитить app/redact.py и tests/test_redact.py в ветку main с сообщением
  feat: personal data redaction?

✻ Cooked for 3s · done 11:21

❯ хорошо, делай коммит

  Ran 1 shell command (ctrl+o to expand)

● Сессия 3 закоммичена в main: e12015b, 2 файла. Рабочее дерево чистое, на
  GitHub ничего не отправлено.

  Перед сессией 4:
  1. Сохраните лог: /export agent-logs/all/session-03.md. Потом напишите мне, и
     я сделаю копию для agent-logs/ с замаскированными именем и email.
  2. Впишите ключ: создайте .env по образцу .env.example и укажите
     GEMINI_API_KEY. Файл закрыт в .gitignore. Код пока не читает .env, загрузку
     нужно добавить в сессии 4.
  3. Начните новую сессию на Opus с промпта сессии 4 из PLAN.md и добавьте к
     нему:
  ▎ Учти: .env пока никто не читает, предложи способ в плане. Добавь в
  app/redact.py дату рождения ([ДАТА_РОЖДЕНИЯ_1]) с тестами.

     Второе предложение уберите, если дата рождения не нужна.

✻ Cogitated for 5s · done 11:22
```
