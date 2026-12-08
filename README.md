# Weffy AI 🤖

Telegram-бот с характером, постоянной памятью и поиском по публично индексируемым сайтам.

## Возможности

- Общение в свободной форме и команда `/search`.
- Интернет-поиск через DuckDuckGo.
- AI-ответы через собственный OpenAI-compatible inference endpoint.
- Отдельная история для каждого Telegram-пользователя в Supabase.
- Команды `/memory` и `/forget` для управления памятью.
- Характер и правила общения в `weffy_persona.txt`.
- Фильтр запросов через `banwords.txt`, включая русские словоформы.
- Heartbeat Telegram API каждые 3 минуты (не предотвращает сон Render).

## Настройка модели

Weffy AI отделена от конкретного AI-провайдера. Укажи собственный endpoint, который реализует OpenAI Chat Completions API:

- `AI_BASE_URL` — базовый URL API, обычно заканчивается на `/v1`;
- `AI_MODEL` — имя модели на твоём inference-сервере;
- `AI_API_KEY` — ключ endpoint, если он требуется.

Это подключает твою модель, но не обучает её. Обучение базовой языковой модели требует отдельного датасета, GPU-инфраструктуры и отдельного процесса обучения. Render используется для запуска Telegram-бота, а не для обучения/инференса крупной модели.

## Память Supabase

1. Создай проект Supabase.
2. Открой SQL Editor и выполни содержимое `supabase/schema.sql`.
3. В Render добавь переменные `SUPABASE_URL` и `SUPABASE_SERVICE_ROLE_KEY`.
4. Service role key хранится только в Environment Variables Render. Никогда не публикуй его и не добавляй в Git.
5. Команда `/forget` удаляет сохранённые сообщения текущего Telegram-пользователя.

Память хранит сообщения пользователя и ответы Weffy AI. История разделяется по Telegram user ID.

## Переменные окружения

Смотри `.env.example`. На Render задай переменные в Dashboard → сервис → Environment. Файл `.env` в Git не хранится.

## Локальный запуск

Python 3.10+:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python bot.py
```

## Ограничения

- Поиск охватывает публично индексируемые страницы, а не весь интернет.
- Бот не обходит авторизацию, CAPTCHA или paywall.
- AI endpoint должен быть доступен из Render по сети.
- Бесплатные сервисы Render имеют ограничения и могут засыпать; их файловая система временная. Память поэтому хранится в Supabase, а не в локальном SQLite.
- Ошибки модели возможны — проверяй важные сведения по первоисточникам.


## Telegram Mini App

- Open the bot and use the **Weffy AI** menu button (Mini App URL: `https://weffyai.onrender.com/app`).
- Telegram Web App `initData` is validated on the server with the bot token; the browser never receives the bot token or Supabase service key.
- The Mini App lets users select a model, chat, and see the daily request counter. Default limit: 20 requests/day (`MINIAPP_DAILY_LIMIT`).
- Chat history is shared with the Telegram bot and stored per Telegram user in Supabase.
- Before enabling chat, run `supabase/miniapp.sql` once in the Supabase SQL Editor and set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in Render Environment.
- Set `PUBLIC_BASE_URL` if the public Render URL changes. Render start command remains `python bot.py`.

Model IDs are taken from the current Cloudflare Workers AI text-generation catalog. Some models may require a paid Workers AI plan or may be temporarily unavailable; the app reports provider errors rather than pretending every model is guaranteed.
