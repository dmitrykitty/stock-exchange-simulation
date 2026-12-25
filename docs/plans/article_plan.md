# План статьи для PP-RAI 2027 (24.12.2026)

Регулярная статья, 10–12 страниц Springer LNNS вместе с литературой, срок 7 февраля 2027. Статья на английском, поэтому название, аннотация и заголовки ниже даны сразу так. Правила оформления: [article_writing.md](../guides/article_writing.md), литература: [literature_review.md](../literature_review.md), числа: [strategies_protocol.md](strategies_protocol.md).

## Один вопрос

Когда одну и ту же сеть компаний знает всё больше инвесторов, цены становятся **лучше осведомлёнными** или только **быстрее**?

Почему он лучше, чем просто P3: направление (больше знающих, быстрее цены, меньше премия) предсказывает теория. Новое у нас то, что скорость и знание разделены. Старые подсказки ускоряют реакцию на себя почти так же, как сегодняшние (18,5 против 19,8 п.п. на 50 компаниях), но к стоимости цены приближают только сегодняшние. Значит, по одной скорости реакции нельзя судить, что в цену попала информация.

## Название и аннотация (черновик)

**Faster Is Not Better Informed: Crowded Knowledge of Company Links in a Simulated Stock Market**

> Trading signals built from supply-chain networks are usually tested on past prices, which do not react to the trades. We ask what happens when many investors use the same network. We build a discrete-event market with 50 order books, 500 investors and a network of customer–supplier links read from annual reports, and let company values follow real price moves of 2023–2026. As the share of investors who know the network grows from 2 to 38%, prices respond faster to exactly those moves that the network can infer, while the response to other news stays the same and the average gain per investor falls. A placebo group separates knowledge from trading pressure: it uses the same network at the same times, but on moves that everybody has known for weeks. It speeds up the response to its own hints almost as much, yet only current hints bring prices closer to values. The results repeat on 47 other companies. The speed of a price response is therefore not evidence that information has reached the price. Predictions for the placebo test were written down before the runs.

## Разделы

| Раздел | Слов | Что внутри | Ссылки |
|---|---|---|---|
| 1 Introduction | 800 | пример GM и Aptiv; сигналы по сетям поставок проверяют на истории цен; чего не хватает; что делаем; главный результат; чем отличаемся от Novotny и от Di Francesco и Torren-Peraire; чего не утверждаем | Cohen–Frazzini, Menzly–Ozbas, Ali–Hirshleifer, Burt–Hrdlicka, Pinchuk, Grossman–Stiglitz, Kyle, Holden–Subrahmanyam, модели 2025–2026 |
| 2 Market model | 700 | книги заявок, стратегии, кто когда узнаёт новость, как из графа получается подсказка; упрощения названы сразу | ABIDES, Glosten–Milgrom, Hong–Stein, Skrzyński |
| 3 Network and data | 350 | 45 связей и 60 пар; второй набор из 47 компаний; граф что-то знает: 65% против 53% при перемаркировке | SEC EDGAR, Hoberg–Phillips |
| 4 Experiment | 550 | группы, доли, мера E(t), расстояние от стоимости, окно как наблюдение, t-интервал; какие исходы ослабили бы вывод | |
| 5.1 Prices respond faster only to what the network can infer | 400 | 2 → 38%; остаток новостей не меняется; время пика при 2, 5 и 10 сессиях | Holden–Subrahmanyam |
| 5.2 Stale hints speed prices up just as much | 400 | А1–А4 | Novotny (ложный сигнал) |
| 5.3 Only current hints bring prices closer to values | 350 | А5, А6 и разложение вне плана | Grossman–Stiglitz |
| 5.4 The gain per investor falls, with an exception | 300 | премия 7,6 → 3,9; с комиссией и отбором на 47 компаниях не падает | McLean–Pontiff |
| 6 Discussion and limitations | 400 | что это значит для сигналов из графов и нейросетей; слабые места ниже | |

**Рисунки:** 1) устройство модели на примере одной новости; 2) E(t) для сегодняшних и старых подсказок в одном масштабе, два набора (нарисовать); 3) расстояние от стоимости и прибыль групп (нарисовать); 4) премия по доле знающих, с комиссией и без. **Таблицы:** 1) параметры и план; 2) предсказания: ожидание, порог, два набора, сбылось или нет.

## Чего не заявлять

- Что падение премии и ускорение открыли мы: это из теории 1990-х.
- Что так происходит на настоящей бирже: скорость новостей в модели задана нами.
- «Preregistered»: протокол не был закоммичен до запуска. Писать «written down before the runs».
- Что граф лучше истории цен: партнёры, выбранные по пяти годам цен, дают не меньше.

## Слабые места, которые увидит рецензент

- На 47 компаниях разница в расстоянии мала: 0,08 п.п., интервал от 0,01 до 0,16.
- Всего восемь окон, одни и те же годы 2023–2026, мы их видели много раз. Второй набор помогает по компаниям, но не по времени.
- Старые подсказки взяты с одним случайным сдвигом на прогон (20–250 сессий).
- Расстояние от стоимости включает и запрет коротких продаж: сильно переоценённые компании информированным нечем продавать. Назвать прямо и показать, что вывод держится без таких компаний (нужны цены по компаниям в серии `placebo`).
- Рынок не приходит в устойчивое состояние: сплошной прогон на 960 сессий теряет равновесие даже при 5% трендовых. Писать «первые 120 сессий от равного старта».
- Пятидневное распространение новостей предположено, на реальных ценах той же группы реакция происходит в тот же день.

## Что осталось сделать

1. Нарисовать рисунки 2 и 3.
2. Написать текст по-английски в шаблоне LNNS.
3. Решить с командой: авторы и их порядок, кто выступает, можно ли открыть код.
4. Закоммитить протокол, чтобы у следующих проверок была дата.
