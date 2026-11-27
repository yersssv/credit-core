import json
import re

from scp.config import settings

HEADLINES = {
    "green": "Кредит выглядит посильным.",
    "yellow": "Кредит возможен, но запас прочности небольшой.",
    "red": "Кредит в таком виде слишком рискован для вашего бизнеса.",
}

NUMBER_RE = re.compile(r"\d[\d\u00a0 ]*(?:[.,]\d+)?")


class TemplateExplainer:

    def explain(self, result):
        lines = [HEADLINES[result["level"]], *result["messages"]]
        best = next((p for p in result["products"] if p["recommended"]), None)
        if best:
            lines.append(f"Подходящий вариант: «{best['name']}» (ориентир по ставке "
                         f"{best['indicative_rate_min']:.0%}–{best['indicative_rate_max']:.0%}, "
                         f"срок рассмотрения: {best['speed']}).")
        else:
            lines.append("Среди типовых продуктов нет варианта, который подходит без изменений. "
                         "Попробуйте изменить сумму, срок или цель.")
        return "\n".join(lines)


def normalize(token):
    return token.replace("\u00a0", "").replace(" ", "").replace(",", ".").rstrip(".")


def collect_numbers(value, found):
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        found.update({str(round(value)), f"{value:.1f}", f"{value:.2f}",
                      str(round(value * 100)), f"{value * 100:.1f}", str(round(value / 1_000_000))})
    elif isinstance(value, dict):
        for item in value.values():
            collect_numbers(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            collect_numbers(item, found)
    elif isinstance(value, str):
        found.update(normalize(t) for t in NUMBER_RE.findall(value))


def is_grounded(text, facts):
    allowed = set()
    collect_numbers(facts, allowed)
    for token in NUMBER_RE.findall(text):
        number = normalize(token)
        if len(number.replace(".", "")) <= 2:
            continue
        if number not in allowed:
            return False
    return True


class LLMExplainer:

    PROMPT = (
        "Ты объясняешь владельцу малого бизнеса в Казахстане результат финансового калькулятора. "
        "Пиши по-русски, просто, 4–6 предложений. Используй ТОЛЬКО числа из переданного JSON, "
        "не придумывай новых цифр, не давай инвестиционных советов и не обещай одобрения кредита."
    )

    def __init__(self, client, model, fallback=None):
        self.client = client
        self.model = model
        self.fallback = fallback or TemplateExplainer()

    def explain(self, result):
        facts = {k: v for k, v in result.items() if k != "products"}
        facts["recommended"] = [p for p in result["products"] if p.get("recommended")]
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=500,
                system=self.PROMPT,
                messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False, default=str)}],
            )
            text = "".join(getattr(block, "text", "") for block in response.content).strip()
        except Exception:
            return self.fallback.explain(result)
        if not text or not is_grounded(text, facts):
            return self.fallback.explain(result)
        return text


def get_explainer():
    if settings.anthropic_api_key:
        try:
            import anthropic
        except ImportError:
            return TemplateExplainer()
        return LLMExplainer(anthropic.Anthropic(api_key=settings.anthropic_api_key), settings.anthropic_model)
    return TemplateExplainer()
