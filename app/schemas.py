"""Pydantic-модели анализа и таксономия рисков (PLAN.md, раздел 4).

`Extraction` — то, что возвращает LLM; `Analysis` — то же после grounding. Поля
`verified` ставит только grounding, поэтому модели они в схеме не показываются.
"""

from typing import Literal, get_args

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

RiskCategory = Literal[
    "non_refundable",
    "hidden_fee",
    "unilateral_change",
    "unequal_termination",
    "auto_renewal",
    "penalty",
    "vague_term",
]
Severity = Literal["high", "med"]

RISK_TAXONOMY: dict[str, str] = {
    "non_refundable": "деньги не возвращаются (например, депозит при досрочном расторжении)",
    "hidden_fee": "платёж сверх основной суммы (комиссия с каждого платежа)",
    "unilateral_change": "одна сторона меняет условия без согласия другой",
    "unequal_termination": "неравные права на расторжение",
    "auto_renewal": "автоматическое продление, если вовремя не уведомить",
    "penalty": "штрафы, пени, неустойки",
    "vague_term": "неопределённая формулировка («в разумный срок», «по усмотрению»)",
}
assert set(RISK_TAXONOMY) == set(get_args(RiskCategory))

# Служебные поля, которых нет в ответе модели.
_GROUNDING_FIELDS = {"verified", "other_verified"}


class Grounded(BaseModel):
    """Элемент анализа всегда ссылается на пункт и приводит из него цитату."""

    clause_id: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    verified: bool = False

    @property
    def is_grounded(self) -> bool:
        return self.verified


class Party(Grounded):
    role: str
    name: str


class Amount(Grounded):
    label: str
    value: float | None
    currency: str | None


class Deadline(Grounded):
    label: str
    value: str


class Obligation(Grounded):
    party: str
    description: str


class Risk(Grounded):
    """Один пункт может нести несколько рисков разных категорий; severity — самая высокая."""

    categories: list[RiskCategory] = Field(min_length=1)
    severity: Severity
    explanation: str

    @model_validator(mode="before")
    @classmethod
    def _from_single_category(cls, data):
        # Анализы, сохранённые в базе до появления списка.
        if isinstance(data, dict) and "category" in data and "categories" not in data:
            data = {**data, "categories": [data["category"]]}
        return data

    @field_validator("categories")
    @classmethod
    def _without_repeats(cls, value):
        return list(dict.fromkeys(value))


class Conflict(Grounded):
    """Противоречие между двумя пунктами: подтверждены должны быть обе цитаты."""

    description: str
    other_clause_id: str = Field(min_length=1)
    other_quote: str = Field(min_length=1)
    other_verified: bool = False

    @property
    def is_grounded(self) -> bool:
        return self.verified and self.other_verified


class Extraction(BaseModel):
    parties: list[Party]
    amounts: list[Amount]
    deadlines: list[Deadline]
    obligations: list[Obligation]
    risks: list[Risk]
    conflicts: list[Conflict]

    def items(self) -> list[Grounded]:
        return [
            *self.parties,
            *self.amounts,
            *self.deadlines,
            *self.obligations,
            *self.risks,
            *self.conflicts,
        ]


class Citation(Grounded):
    """Источник ответа в чате."""


class ChatAnswer(BaseModel):
    """Ответ модели на вопрос по документу."""

    found: bool
    answer: str
    citations: list[Citation]


class Analysis(Extraction):
    @computed_field
    @property
    def risk_score(self) -> int:
        high = sum(risk.severity == "high" for risk in self.risks)
        return min(100, 18 * high + 7 * (len(self.risks) - high))

    @computed_field
    @property
    def grounded_ratio(self) -> float | None:
        """Доля элементов с подтверждённой цитатой; None, если элементов нет."""
        items = self.items()
        return sum(item.is_grounded for item in items) / len(items) if items else None


def llm_json_schema(model: type[BaseModel] = Extraction) -> dict:
    """JSON Schema ответа модели: без служебных полей и с развёрнутыми `$ref`."""
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})

    def expand(node):
        if isinstance(node, list):
            return [expand(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return expand(definitions[node["$ref"].rsplit("/", 1)[-1]])
        result = {key: expand(value) for key, value in node.items()}
        if "properties" in result:
            result["properties"] = {
                name: value
                for name, value in result["properties"].items()
                if name not in _GROUNDING_FIELDS
            }
        return result

    return expand(schema)
