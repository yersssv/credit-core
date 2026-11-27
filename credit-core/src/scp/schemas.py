from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

Purpose = Literal["inventory", "equipment", "working_capital", "marketing", "refinance"]
Sector = Literal["retail", "services", "food", "production", "agri", "transport", "it", "construction"]

PURPOSE_LABELS = {
    "inventory": "Закупка товара / сырья",
    "equipment": "Оборудование / развитие",
    "working_capital": "Оборотные средства",
    "marketing": "Маркетинг / расширение продаж",
    "refinance": "Рефинансирование",
}
SECTOR_LABELS = {
    "retail": "Розничная торговля",
    "services": "Услуги",
    "food": "Общепит / еда",
    "production": "Производство",
    "agri": "Сельское хозяйство",
    "transport": "Транспорт и логистика",
    "it": "IT и цифровые услуги",
    "construction": "Строительство",
}
FIELD_LABELS = {
    "company_name": "Название бизнеса",
    "bin_iin": "БИН/ИИН (12 цифр)",
    "legal_form": "Форма (ИП/ТОО)",
    "sector": "Отрасль",
    "tax_regime": "Налоговый режим",
    "months_in_business": "Стаж бизнеса (мес.)",
    "owner_age": "Возраст руководителя",
    "avg_monthly_revenue": "Средняя месячная выручка",
    "avg_monthly_expenses": "Средние месячные расходы",
    "existing_monthly_debt_payments": "Ежемесячные платежи по действующим долгам",
    "has_collateral": "Наличие залога",
    "collateral_value": "Оценка залога",
    "purpose": "Цель кредита",
    "requested_amount": "Запрашиваемая сумма",
    "term_months": "Срок (мес.)",
    "consent_data_processing": "Согласие на обработку данных",
    "consent_bureau": "Согласие на запрос в кредитное бюро",
}


class FinancialProfile(BaseModel):
    purpose: Purpose
    requested_amount: float = Field(gt=0, le=1_000_000_000)
    term_months: int = Field(ge=1, le=120)
    avg_monthly_revenue: float = Field(gt=0)
    avg_monthly_expenses: float = Field(ge=0)
    existing_monthly_debt_payments: float = Field(default=0.0, ge=0)
    months_in_business: int = Field(ge=0, le=600)
    has_collateral: bool = False
    collateral_value: float = Field(default=0.0, ge=0)
    expected_extra_monthly_profit: float = Field(default=0.0, ge=0)

    @model_validator(mode="after")
    def check_collateral(self):
        if self.has_collateral and self.collateral_value <= 0:
            raise ValueError("Укажите оценку залога")
        return self


class AdvisorRequest(FinancialProfile):
    pass


class ApplicationData(FinancialProfile):
    company_name: str = Field(min_length=2, max_length=200)
    bin_iin: str = Field(pattern=r"^\d{12}$")
    legal_form: Literal["IP", "TOO"]
    sector: Sector
    tax_regime: Literal["simplified", "general"]
    owner_age: int = Field(ge=18, le=100)
    product_id: Optional[str] = None
    consent_data_processing: bool
    consent_bureau: bool

    @field_validator("consent_data_processing", "consent_bureau")
    @classmethod
    def consent_required(cls, value):
        if not value:
            raise ValueError("Необходимо согласие")
        return value


def validation_issues(payload):
    try:
        ApplicationData.model_validate(payload)
        return []
    except ValidationError as exc:
        issues = []
        for err in exc.errors():
            field = str(err["loc"][0]) if err["loc"] else "__root__"
            if err["type"] == "missing":
                message = "Поле не заполнено"
            else:
                message = err["msg"].replace("Value error, ", "")
            issues.append({"field": field, "label": FIELD_LABELS.get(field, field), "message": message})
        return issues
