# Харнесс проекта MiniWiki

Схема обвязки вокруг GigaCode: правила → навыки → контекст → проверки.

```mermaid
flowchart TD
    Task[Задача пользователя] --> Rules[Rules<br/>.gigacode/rules]
    Rules --> Skills[Skills<br/>.gigacode/skills]
    Skills --> Agent[GigaCode Agent<br/>Plan / Agent]
    Agent <--> Memory[Контекст<br/>docs/ai: PROJECT, PROGRESS,<br/>DECISIONS, GOTCHAS]
    Agent --> Checks[Проверки<br/>pytest, security-review,<br/>git diff]
    Checks -->|ошибка| Agent
    Checks -->|успех| Done[Рабочий код<br/>+ обновлённый PROGRESS]
```

## Слои и их задачи

| Слой | Где лежит | Какую проблему решает |
|---|---|---|
| **Rules** | `.gigacode/rules/` | Задают стек, безопасность, порядок «Plan → Agent» и Definition of Done. Без них агент каждый раз решает заново, что можно и нельзя. |
| **Skills** | `.gigacode/skills/` | Переиспользуемые процедуры: новый endpoint по конвенции, security-review, session-handoff. Агент видит имя и `description`, полный текст загружает по задаче. |
| **Контекстная память** | `docs/ai/` | `PROJECT.md` — что за продукт; `PROGRESS.md` — что сделано и что дальше; `DECISIONS.md` — почему так; `GOTCHAS.md` — грабли. Новая сессия продолжает работу по `PROGRESS.md`, а не с нуля. |
| **Проверки** | `tests/`, `pytest`, `security-review` | Не дают агенту «сломать и не заметить»: XSS-тесты, права ролей, регрессии; перед коммитом — security-review и `git diff`. |

## Правила проекта

- [stack.md](../.gigacode/rules/stack.md) — стек, структура, запрет новых зависимостей без `DECISIONS.md`.
- [security.md](../.gigacode/rules/security.md) — argon2, `nh3`, параметризованный SQL, секреты из env, проверка ролей.
- [workflow.md](../.gigacode/rules/workflow.md) — сначала Plan, потом Agent; после задачи `pytest`; не коммитить с красными тестами.
- [definition-of-done.md](../.gigacode/rules/definition-of-done.md) — критерии готовности задачи.

## Навыки

- [add-wiki-endpoint](../.gigacode/skills/add-wiki-endpoint/SKILL.md) — новый роут по конвенциям, `references/api-conventions.md`.
- [security-review](../.gigacode/skills/security-review/SKILL.md) — XSS, SQL-инъекции, секреты, роли; `scripts/grep_dangerous.py`.
- [session-handoff](../.gigacode/skills/session-handoff/SKILL.md) — обновление `PROGRESS.md`/`DECISIONS.md` в конце сессии.

## Цикл работы

1. Прочитать `docs/ai/PROGRESS.md` и `docs/ai/PROJECT.md`.
2. Составить план и согласовать его.
3. Реализовать через Agent, при необходимости подключив навык.
4. Запустить `pytest`; при падении — исправить, а не коммитить.
5. Обновить `PROGRESS.md`, при решениях — `DECISIONS.md`, при граблях — `GOTCHAS.md`.
