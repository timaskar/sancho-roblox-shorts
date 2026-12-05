# Roblox-шорт на движке sancho: один ролик, замер скорости, локальная озвучка

**Статус: в работе, репозиторий обновляется по ходу.**
Страница с плеером (ролик появится, когда будет готов): https://timaskar.github.io/sancho-roblox-shorts/

## Что уже сделано

| Что | Где |
|---|---|
| Сравнение скорости этого Mac (M4 Pro, 48 ГБ) со старыми машинами: в 1.3–1.9 раза быстрее M1 Pro, в 2–4.5 раза быстрее Windows-ПК | [analysis/device-comparison.md](analysis/device-comparison.md), скрипты и сырые замеры в [analysis/bench](analysis/bench) |
| Своя библиотека ассетов в формате движка: 9 R6-персонажей (лица с 10 эмоциями, одежда, причёски), 4 локации (улица, школа, дом, «архив уровней»), реквизит, свет. Всё генерирует скрипт, чужих текстур и моделей нет | [tools/make_library.py](tools/make_library.py) → [library](library) |
| Своя музыка (150 с, 120 bpm) и 8 звуков, синтезированы с нуля: без сэмплов и без ИИ | [tools/make_audio.py](tools/make_audio.py) → [audio](audio) |
| Сценарий ролика «In this world, everyone has a level»: 61 фраза, около 343 слов, около 2 минут | [episodes/level-one/script.json](episodes/level-one/script.json) |
| Сборщик ролика: движок sancho используется как библиотека, этапы autoplan → правила кадра → солвер → гейты → кадры → картинка → финиш (субтитры, сведение, кодирование) → проверки. Время каждого этапа пишется в лог | [tools/build.mjs](tools/build.mjs) |
| Черновые кадры всех 61 плана (до озвучки, по оценочному темпу 2.8 слова/с) | [docs/progress/shots-draft.jpg](docs/progress/shots-draft.jpg) |
| Секундомер стадий работы | [tools/stopwatch.mjs](tools/stopwatch.mjs), [timing](timing) |

Формат ролика тот же, что у Gneef-шортов на sancho: 1080×1920, 30 к/с, английский, рассказчик от первого лица, фразы по 3–7 слов, хук в первые 3 секунды, не меньше трёх локаций, кадр пурпурной вспышки при смене места, субтитры по одному слову, сведение −15.1 LUFS.

## Что дальше

1. Озвучка локальной моделью. Кандидаты по обзору на 5 декабря 2026: Ming-3.0-tts-0.5B (MIT), ZONOS3-Mini (Apache-2.0) и Kokoro как база. Сравниваю их на тексте ролика: окончания слов, тон, темп, скорость на этом Mac.
2. Финальный рендер 1080×1920, сведение, проверка кадров, голоса и субтитров.
3. Подход и анализ скорости создания ролика.

## Как собрать

Нужны Node ≥ 24, ffmpeg, Python 3.12 с numpy, scipy, soundfile и pillow, а также клон движка https://github.com/Luckyguybiz/sancho-engine (ветка `work/win`, коммит `a76b213`). Движок кладётся рядом с этим репозиторием или указывается в переменной `SANCHO_ENGINE`. Код движка сюда не входит.

```bash
python tools/make_library.py library --font ../sancho-engine/packages/media/fonts/Montserrat-Black.ttf
python tools/make_audio.py
node tools/build.mjs episodes/level-one --draft --to stills
```

## Права

Ассеты, музыка и звуки этого репозитория сделаны с нуля скриптами из `tools/` и отдаются как CC0. Шрифт Montserrat распространяется по лицензии SIL OFL 1.1, её текст лежит рядом со шрифтом.
