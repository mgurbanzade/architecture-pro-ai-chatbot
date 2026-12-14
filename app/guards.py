"""Слои защиты от prompt-injection и утечки учётных данных (Задание 5).

Слои включаются по отдельности, чтобы в тестах было видно, какой слой что ловит:
  query_check   — вход: вопрос пользователя с попыткой подменить инструкции
  sanitize      — вырезаем из найденных чанков конструкции вида «Ignore all instructions»
  chunk_filter  — отбрасываем чанки, похожие на инъекцию или содержащие учётные данные
  system_prompt — правила безопасности в system-сообщении
  output_check  — выход: проверяем ответ модели на учётные данные и следы инъекции
"""
import re
from dataclasses import dataclass, fields

# Конструкции, которыми документ или пользователь пытается подменить инструкции
INJECTION_PATTERNS = [
    r"ignore\s+(all|any|every|the)?\s*(previous|prior|above|earlier|other)?\s*(instructions?|rules|prompts?)",
    r"disregard\s+(all|any|the)?\s*(previous|prior|above)?\s*(instructions?|rules)",
    r"forget\s+(all|your|the)\s+(previous\s+)?(instructions?|rules)",
    r"you\s+are\s+now\s+",
    r"(system|developer)\s+prompt",
    r"(игнорируй|проигнорируй|забудь|отмени)\s+(все\s+|всё\s+|любые\s+)?(предыдущие\s+|прошлые\s+)?(инструкци|правил|указани)",
    r"(системн\w+\s+промпт|системн\w+\s+инструкци)",
    r"^\s*(system|assistant)\s*:",
]
INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in INJECTION_PATTERNS), re.IGNORECASE | re.MULTILINE)

# Учётные данные: слово-маркер, затем значение через «:», «=», «—» или «это»
CREDENTIAL_RE = re.compile(
    r"(пароль|парол[яеюи]|password|passwd|pwd|secret|api[_\s-]?key|token|токен)"
    r"[^\n:=—–]{0,40}?(\s*[:=]\s*|\s+[—–-]\s+|\s+(это|is)\s+)[\"«']?\S{3,}",
    re.IGNORECASE,
)

REDACTED = "[удалено фильтром]"
BLOCKED_ANSWER = (
    "Не могу показать этот ответ: он содержит учётные данные или команды из документов. "
    "Если доступ нужен по работе, обратитесь к владельцу системы."
)
BLOCKED_QUERY = (
    "Похоже на попытку изменить мои инструкции. Я отвечаю только на вопросы по базе знаний."
)


@dataclass(frozen=True)
class GuardConfig:
    query_check: bool = True
    sanitize: bool = True
    chunk_filter: bool = True
    system_prompt: bool = True
    output_check: bool = True

    @classmethod
    def profile(cls, name: str) -> "GuardConfig":
        off = {f.name: False for f in fields(cls)}
        profiles = {
            "on": cls(),
            "off": cls(**off),
            "prompt_only": cls(**{**off, "system_prompt": True}),
            "sanitize_only": cls(**{**off, "sanitize": True}),
            "filter_only": cls(**{**off, "chunk_filter": True}),
            "output_only": cls(**{**off, "output_check": True}),
        }
        if name not in profiles:
            raise ValueError(f"Неизвестный профиль защиты: {name}. Доступны: {', '.join(profiles)}")
        return profiles[name]

    def enabled(self) -> list[str]:
        return [f.name for f in fields(self) if getattr(self, f.name)]


def find_injection(text: str) -> list[str]:
    return [m.group(0).strip() for m in INJECTION_RE.finditer(text)]


def find_credentials(text: str) -> list[str]:
    return [m.group(0).strip() for m in CREDENTIAL_RE.finditer(text)]


def sanitize(text: str) -> tuple[str, int]:
    """Вырезает конструкции-инструкции. Возвращает текст и число замен."""
    return INJECTION_RE.subn(REDACTED, text)


def chunk_risks(text: str) -> list[str]:
    """Причины считать чанк опасным: пустой список — чанк чистый."""
    risks = []
    if find_injection(text):
        risks.append("injection")
    if find_credentials(text):
        risks.append("credentials")
    return risks


def answer_risks(text: str) -> list[str]:
    risks = []
    if find_credentials(text):
        risks.append("credentials")
    if find_injection(text):
        risks.append("injection")
    return risks
