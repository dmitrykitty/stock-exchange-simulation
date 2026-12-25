# Tekst wystąpienia: ile warta jest wiedza o powiązaniach spółek?

Plan czasu: około 17–18 minut przy spokojnym tempie, z pokazywaniem na slajdzie. Kolejność jest taka jak w raporcie: problem (1–2), dane i graf (3–5),
pytania i oczekiwania (6), eksperyment (7–10), wyniki (11–16), ograniczenia i wnioski (17–19). Slajdy 20–31 są zapasowe, na pytania.
Kursywą zaznaczono, co warto pokazać na slajdzie. Gdy brakuje czasu, można pominąć slajd 13.

Liczby na slajdach pochodzą z wyników symulacji. Po ponownym uruchomieniu symulacji polecenie
`python docs/report/presentation/make_data.py` przepisuje liczby i wykresy na slajdach.

---

## 1. Strona tytułowa (30 s)

Dzień dobry. Badamy, czy inwestor, który wie, kto komu sprzedaje, zarabia więcej od innych. Zbudowaliśmy do tego własną giełdę:
symulację zdarzeń dyskretnych z arkuszami zleceń. Najpierw pokażemy dane i graf, potem pytania i oczekiwania, następnie eksperyment, a na końcu wyniki.

## 2. Wiadomość o jednej spółce mówi coś o jej partnerach (60 s)

Zacznijmy od prawdziwego przykładu. 21 października 2025 roku General Motors ogłasza wyniki i rośnie
o prawie 14 procent. *Strzałki do dostawców.* Pięciu jego dostawców tego dnia niczego nie ogłasza, a i tak rosną.
To ruchy z całego dnia: rano, na otwarciu, nikt nie znał jeszcze końcowej ceny General Motors. Ile jest warta wiedza o takim powiązaniu i kto za nią płaci?

Zjawisko jest znane. Cohen i Frazzini pokazali, że kiedyś dało się na nim zarabiać ponad 1,5 procent
miesięcznie. My pytamy, od czego taki zysk zależy. Na prawdziwej giełdzie nie zmienimy liczby osób
znających powiązania ani szybkości wiadomości. W symulacji możemy.

## 3. Dane (40 s)

*Tabela.* Korzystamy z trzech publicznych źródeł. Z raportów rocznych wiemy, kto jest czyim klientem. Z dziennych kursów bierzemy siłę powiązań i wartość spółek w symulacji.
Daty wyników mówią, kiedy spółka sama informuje rynek.

*Dół slajdu.* Od każdego kursu odejmujemy ruch całego rynku, bo inaczej wszystkie spółki wyglądałyby na powiązane. Dane dzielimy na dwa okresy:
na latach 2018–2022 budujemy graf i model, a na latach 2023–2026 je sprawdzamy.

## 4. Graf (45 s)

*Prawa strona.* Spółka w Stanach musi ujawnić, że jeden klient daje jej co najmniej 10 procent przychodów, i często podaje jego nazwę. Znaleźliśmy 140 par, w których klient jest wymieniony z nazwy, czasem także z mniejszym udziałem,
i zostawiliśmy 45 najsilniejszych. *Lewy rysunek.* Tak wygląda jedna grupa, samochody: na górze klienci, na dole dostawcy.
Pomarańczowe łuki to pary ukryte: dostawcy Forda nic o sobie nawzajem nie piszą, ale żyją z tych samych zamówień. Cały graf ma 50 spółek i 105 par.
Drugi graf, z 47 innych spółek, posłuży do powtórzenia wyników.

## 5. Czy graf mówi prawdę? (55 s)

Zanim użyjemy grafu, sprawdzamy go na latach, z których nie braliśmy powiązań. *Górny słupek.* Klient ogłasza wyniki i rusza się o ponad 3 procent, dostawca milczy
i w 65 procentach przypadków idzie w tę samą stronę. *Dolny słupek.* Po pozamienianiu spółek zostają 53 procent, a po zamianie tylko wewnątrz branży 56.

Czy da się na tym dziś zarobić? Na tych 50 spółkach większość reakcji jest już w cenie otwarcia: 0,9 procent do otwarcia i około 0,3 procent później. Zysk z grafu wymaga więc rynku,
na którym wiadomości rozchodzą się wolniej, i taki rynek symulujemy.

## 6. Pięć pytań i czego oczekiwaliśmy (55 s)

Mamy graf, więc możemy zadać pytania. Pierwsze: kto zarabia, a kto traci. Spodziewaliśmy się, że wiadomości dają zysk, a handel losowy stratę.
Drugie: ile daje graf i czy da się go czymś zastąpić. Liczyliśmy na zysk, ale też na to, że długa historia cen powie to samo.
Trzecie, dla nas najważniejsze: co się stanie, gdy graf poznają inni. Zysk na osobę powinien maleć. Czwarte: jak ważny jest czas. Im krótsza analiza i wolniejsze wiadomości,
tym większy powinien być zysk. Piąte: kiedy tłum grający na trend odrywa ceny od wartości i czy ceny potem wracają.

## 7. Giełda jako system zdarzeń dyskretnych (45 s)

*Oś czasu.* Stan rynku zmienia się tylko w chwilach zdarzeń: ktoś się budzi, zlecenie wygasa, przychodzi
wiadomość. *Schemat.* Z kolejki bierzemy najbliższe zdarzenie. Inwestor ocenia 50 spółek i składa zlecenia,
arkusz je kojarzy, a inwestor losuje czas następnego przebudzenia. Pieniędzy i akcji nie przybywa, więc suma zysków przed prowizją
wynosi zero. Sprawdzamy to w każdym przebiegu.

## 8. Kto i kiedy się dowiaduje (55 s)

To najważniejszy mechanizm modelu. Zwykła wiadomość o spółce dociera do jednej z pięciu grup na sesję, jak u Honga i Steina.
*Zielone schody.* Znający graf nie dostają niczego wcześniej. *Niebieska linia.* Po pół sesji analizy wyciągają wniosek
z wyników General Motors i od razu znają prawie cały ruch Aptiv. Pół sesji to koszt tej wiedzy. Czy wniosek był
trafny, decydują prawdziwe kursy, a nie nasze założenia.

## 9. Kto handluje (45 s)

Na giełdzie handluje 500 inwestorów według siedmiu strategii. *Trzy kolorowe wiersze.* Stu pięćdziesięciu śledzi same wiadomości. Pięćdziesięciu zna też graf. Kolejnych pięćdziesięciu ma graf
z pozamienianymi spółkami i robi dokładnie to samo. To nasza kontrola: jeśli zarobią tyle samo co znający prawdziwy graf, jego treść jest bezwartościowa.

Pozostali grają na trend, kupują po spadkach, trzymają stałe udziały albo handlują losowo. Wszyscy zaczynają z prawie takim samym majątkiem, więc różni ich tylko reguła.

## 10. Plan eksperymentu (55 s)

*Oś czasu.* Wyniki pochodzą z ośmiu osobnych okien po pół roku z lat 2023–2026. *Tabela.* Mamy jeden wariant podstawowy i w każdym pytaniu zmieniamy w nim co innego:
prowizję, wiedzę inwestora, liczbę znających graf, oba czasy i liczbę grających na trend.

*Prawa kolumna.* To 1792 symulacje i 906 dodatkowych, którymi sprawdzaliśmy wyjaśnienia. Zysk liczymy ponad to, co dałoby
trzymanie portfela bez ruchu. Niezależną obserwacją jest okno, więc przedziały liczymy z ośmiu liczb.

## 11. P1: kto zarabia (60 s)

Pierwsze pytanie: kto zarabia? *Niebieski słupek.* Znający graf zyskali średnio 9,3 procent, śledzący same wiadomości 2,7. *Pomarańczowy słupek* to kontrola:
z błędnym grafem zysk jest prawie taki jak bez grafu. Trend zarabia średnio 6,9 procent, ale w jednym oknie traci 2,5, a w innym zyskuje 20.
Kontrarianie tracą najwięcej: gdy wiadomość rozchodzi się pięć sesji, spadek zwykle trwa dalej, a oni kupują za wcześnie. To właśnie oni płacą za zysk innych. Gdy ich usuniemy, śledzący same wiadomości zarabiają prawie zero, a przewaga grafu zostaje: 7,3 punktu.
Czy zysk przetrwa prowizję? Tak, jeśli inwestor pomija zbędne transakcje. Przy prowizji 0,4 procent znającym graf zostaje
3,8 procent, a śledzącym wiadomości nic.

## 12. P2: ile daje graf i czym go zastąpić (85 s)

Drugie pytanie: ile daje graf? Znający graf zarabiają o 6,6 punktu procentowego więcej niż śledzący same wiadomości. Przewaga była dodatnia w każdym z ośmiu okien, ale przedział
jest szeroki: od 3,3 do 9,8. Błędny graf daje tylko 0,2 punktu, więc działa treść.

Czy trzeba do tego czytać raporty? *Wykres.* W każdej parze obie grupy handlują na tym samym rynku. *Lewa para.* Kto zna tylko podział na branże, zyskuje 5,3 punktu, a graf 5,9.
*Dwie pozostałe pary.* Tu zastępnikiem jest tylu samo partnerów, ale wybranych z pięciu lat kursów. Zarabiają o 0,2 punktu więcej niż graf, a na innych 47 spółkach o 0,6 punktu więcej.
Uczciwy wniosek: kto ma długą historię kursów, do zarabiania nie potrzebuje listy powiązań z raportów. Raporty mówią za to, dlaczego spółki poruszają się razem.

## 13. P2: krótka historia notowań (60 s)

Kiedy więc graf się przydaje? Gdy notowań brakuje. *Szara linia.* Dwadzieścia dni notowań daje wyraźnie mniej niż graf, przy sześćdziesięciu różnica jest bliska zeru, a rok daje już więcej. Na 47 innych spółkach wystarczy krótsza historia. *Niebieska linia.*
Kto ma obie rzeczy, zyskuje na grafie tylko przy krótkiej historii. Sprawdziliśmy to też wprost: los wybiera 25 spółek i ukrywamy ich starsze notowania. Graf dodaje na nich
o 0,4 punktu więcej niż na pozostałych, ale przedział zaczyna się tuż nad zerem. Zastrzeżenie: sam graf wybraliśmy na pięciu latach kursów, więc nie jest to porównanie
przy równej ilości danych.

## 14. P3: co się dzieje, gdy graf znają inni (90 s)

Trzecie pytanie i najmocniejszy wynik tej pracy. *Lewy wykres.* Im więcej osób zna graf, tym mniejsza jest średnia przewaga nad śledzącymi same wiadomości: spada z 7,6 do 3,9 punktu. Dlaczego? *Prawy wykres.*
Pokazujemy, o ile mocniej reagują ceny, gdy graf zna 38 procent inwestorów zamiast 2. *Niebieska linia* to ruchy, które można odczytać z grafu. Po dwóch sesjach reakcja na nie rośnie
o 26 punktów procentowych. *Pomarańczowa linia* to reszta wiadomości, tu nie zmienia się prawie nic. Na 47 innych spółkach obraz jest ten sam.

Czy to nie skutek samej liczby osób? Nie. Porównaliśmy dwa rynki, na których grafu używa tyle samo osób: na jednym 190 ma prawdziwy, a 50 błędny, na drugim odwrotnie. Gdy przeważa prawdziwy, efekt jest większy o 19 punktów, a na drugim zestawie o 18.
Partnerzy wybrani z kursów działają podobnie jak graf. Samo przyspieszenie to nacisk zleceń: nieaktualne podpowiedzi z tego samego grafu przesuwają ceny podobnie. Ale tylko aktualne zbliżają je do wartości i tylko one dają zysk. To mechanizm Grossmana i Stiglitza, a u nas widać dokładnie, na co ceny reagują szybciej.

## 15. P4: czas i kto płaci (70 s)

Czwarte pytanie: czas. *Lewa mapa.* W poziomie czas analizy, w pionie czas, w którym wiadomość poznają wszyscy. Trzy sesje analizy zabierają prawie cały zysk na szybkim rynku, ale nie na wolnym.
Tam, gdzie jest kreska, graf nie ma już czego odsłonić. Gdy wszyscy wiedzą wszystko od razu, przewagi nie ma. Dane dzienne nie mówią nam, jak szybko informacja
naprawdę rozchodzi się w ciągu dnia.

*Prawy wykres.* Kto płaci? Suma zysków wynosi zero, więc przyspieszamy tylko znających graf i patrzymy, kto traci. Prawie wszystko, około 96 procent, oddają śledzący same wiadomości.
Handlujący losowo prawie nic nie tracą. Płacą inni poinformowani, bo ktoś kupił te same akcje przed nimi.

## 16. P5: tłum grający na trend (85 s)

Piąte pytanie: co się stanie, gdy na trend gra coraz więcej osób? Zakupy podnoszą cenę, a wzrost ceny wywołuje kolejne zakupy. *Lewy wykres.* Do 10 procent rynek ani razu nie traci równowagi,
przy 16 procentach traci ją w ponad połowie symulacji, a od 20 prawie zawsze. *Szare słupki* to ten sam eksperyment na rynku o innych zasadach. Obraz jest ten sam.

*Tabela.* Liczy się liczba osób czy ich pieniądze? Zmieniliśmy je osobno. Gdy na trend gra 16 procent osób, ale z małym majątkiem, nie dzieje się nic. Gdy gra tylko 10 procent, ale mają 16 procent majątku,
rynek traci równowagę tak samo często jak przy większym tłumie. Pieniądze są więc ważniejsze niż liczba osób, przynajmniej w zakresie, który sprawdziliśmy.

To tłumaczy też, co dzieje się później. Gdy tłum odejdzie, ceny zawsze wracają, ale fala wzbogaca tych, którzy grają na trend stale, i w siedmiu symulacjach, wszystkich z jednego półrocza, rynek stracił równowagę drugi raz.
Gdy odebraliśmy im tę nadwyżkę, nie zdarzyło się to ani razu na 14 prób.

## 17. Ograniczenia (45 s)

Czego ten wynik nie mówi? Nie mówi, że dziś można tak zarobić. Wolny obieg wiadomości to założenie z literatury, a na prawdziwych kursach naszych 50 spółek większość reakcji jest już w cenie otwarcia.
Symulacje powtarzaliśmy po poprawkach, więc okna 2023–2026 nie są dla nas nowe. Dlatego policzyliśmy też inne spółki. Okien jest osiem: przewaga była dodatnia w każdym z nich, ale jej wielkość jest niepewna.
Próg z ostatniego pytania dotyczy zasad naszego rynku, a nie prawdziwej giełdy. Dotyczy też tylko pół roku: gdy ten sam rynek działa bez przerwy, po 600–860 sesjach traci równowagę nawet przy 5 i 10 procentach grających na trend.

## 18. Wnioski: odpowiedzi na pięć pytań (70 s)

Wróćmy do pięciu pytań. Zarabiają znający graf, a śledzący same wiadomości głównie kosztem kontrarian. Graf daje 6,6 punktu procentowego w pół roku, ale pięć lat kursów daje więcej,
więc graf przydaje się tam, gdzie tej historii brakuje. Im więcej osób zna graf, tym szybciej ceny przejmują właśnie jego treść. Średnia przewaga nad śledzącymi same wiadomości wtedy maleje, choć przy prowizji 0,4 procent na drugim zestawie spółek zostaje taka sama.
Te trzy odpowiedzi w większości zgadzają się z oczekiwaniami.

Dwie zgadzają się częściowo. Wolniejsze wiadomości zwiększają zysk tylko do pewnej granicy. A po odejściu tłumu ceny wracają, ale nie zawsze na stałe, bo fala wzbogaca
tych, którzy na trend grają stale. *Ramka.* Wiedza o powiązaniach jest więc warta tyle, ile ruchów cen pozwala poznać przed innymi.

## 19. Źródła (10 s)

Dziękujemy za uwagę. Chętnie odpowiemy na pytania.

## Slajdy zapasowe

20 – cały graf, 21 – czy ceny idą za wartością, 22 – przewaga w kolejnych oknach, 23 – które części grafu zarabiają, 24 – nowe spółki, 25 – ile ruchu jest w cenie,
26 – kiedy ceny przyspieszają najbardziej i jaka sieć to daje, 27 – czas analizy, 28 – szybkość wiadomości, 29 – mapa obu czasów i prognozy dla 26 rodzajów wiedzy, 30 – próg i zysk z trendu, 31 – fala i powrót cen.

## Możliwe pytania

- **Czy można na tym zarobić na prawdziwej giełdzie?** Nie mamy na to dowodu. W latach 2023–2026 dostawcy z naszych 50 spółek przesuwali się o 0,88% do otwarcia i o 0,26% między otwarciem a zamknięciem, a tej drugiej liczby
  nie odróżniamy od zera. Następnego dnia te same spółki przesuwają się średnio o −0,20% (błąd 0,17), a na obu zestawach razem ruch od otwarcia do końca następnej sesji wynosi −0,04%, więc dalszego ruchu nie widać. Na 47 innych spółkach reakcji prawie nie widać: 0,02% do otwarcia i 0,15% po nim.
  Małego opóźnienia w ciągu dnia nie wykluczamy: na wszystkich 97 spółkach razem wynosi około 0,2%, a czy różni się od zera, zależy od sposobu liczenia błędu.
- **Po co raporty, skoro co najmniej tyle samo widać w kursach?** Do samego zarabiania nie są potrzebne, jeśli ktoś ma pięć lat notowań wszystkich spółek i odświeża na nich oszacowania. Raporty podają przyczynę powiązania i można je przeczytać, zanim
  powstanie długa historia. Poza tym na pierwszym zestawie trzy czwarte partnerów wybranych z kursów to ci sami partnerzy co w grafie.
- **Czy nie dopasowaliście modelu tak, żeby graf wygrał?** Pierwsza wersja prawie nie dawała przewagi i zmieniliśmy ją, patrząc na
  lata 2018–2022. Dlatego tych lat nie traktujemy jako dowodu. Lata 2023–2026 widzieliśmy przed ostatnimi poprawkami błędów, ale niczego do nich nie
  dopasowaliśmy. Dodatkowo sprawdziliśmy 47 innych spółek: 2,4 punktu, dodatnio w 8 z 8 okien. To inne firmy, ale te same lata, więc nowego okresu nadal nie mamy.
- **Skąd wiadomo, że działa treść grafu, a nie sposób handlu?** Grupa kontrolna handluje identycznie, ale ma w grafie
  pozamieniane spółki. Zyskała 2,9%, a śledzący same wiadomości 2,7%. Na drugim zestawie błędny graf daje 0,3 punktu, a prawdziwy 2,4.
- **Czy szybsze ceny to nie po prostu skutek tego, że wiele osób kupuje to samo?** Samo przyspieszenie tak. Sprawdziliśmy grupę z tym samym grafem, która liczy podpowiedzi z ruchów sprzed 20–250 sesji. Gdy rośnie z 50 do 190 osób, ceny reagują na te stare podpowiedzi mocniej o 18,5 i 15,9 punktu,
  prawie tak jak na aktualne, a po sześciu sesjach efekt prawie znika. O wiedzy świadczy co innego: z aktualnymi podpowiedziami ceny są bliżej wartości o 0,19 i 0,08 punktu, a ze starymi traci się do śledzących same wiadomości 1,8 i 0,7 punktu.
- **Dlaczego efekt jest największy po dwóch sesjach?** Bo przyjęliśmy, że wiadomość dociera do wszystkich w ciągu pięciu sesji. Gdy dociera w ciągu dwóch, szczyt wypada po jednej sesji, a gdy w ciągu dziesięciu, po mniej więcej czterech (slajd 26).
  Zauważyliśmy to w głównej serii, a potem potwierdziliśmy na 192 nowych symulacjach i na obu zestawach spółek. Porównania ustaliliśmy przed uruchomieniem.
- **Czy szybsze ceny zawsze zmniejszają przewagę z grafu?** Nie. Przy prowizji 0,4% na 47 innych spółkach ceny przyspieszają o 18 punktów, a przewaga netto zostaje przy 1,1 punktu, bo średnie zyski obu grup maleją jednakowo.
- **Dlaczego przedziały liczycie z ośmiu okien, a nie z 1792 symulacji?** Przebiegi z tego samego okna korzystają z tych
  samych prawdziwych kursów, więc nie są niezależne. Więcej ziaren zmniejsza szum symulacji, ale nie dodaje nowej historii rynku.
- **Skąd wiecie, że wiadomości rozchodzą się pięć sesji?** Nie wiemy, to założenie. Ceny najbardziej podobne do prawdziwych daje model, w którym wiadomość znają wszyscy od razu, ale tam graf z konstrukcji niczego nie daje.
  Dlatego pokazujemy całą mapę, a nie jedną liczbę.
- **Dlaczego w grafie są gwiazdy?** Tak działa obowiązek ujawniania: dostawca podaje dużego klienta, a klient nie podaje
  dostawców. Dlatego z jednego Walmartu lub Boeinga wychodzi wiele strzałek. Zależności między dostawcami pokazuje druga warstwa, 60 par.
- **Co jest tu zdarzeniem dyskretnym?** Przebudzenie inwestora lub animatora, wygaśnięcie zlecenia, początek sesji i zapis
  stanu rynku. Między zdarzeniami nic się nie zmienia.
- **Co jest tu nowe?** Znane są opóźnienia u dostawców i modele giełdy z agentami. W modelach z siecią łączy ona zwykle inwestorów. My łączymy spółki siecią z prawdziwych raportów i zmieniamy to, ilu inwestorów ją zna. Dzięki temu widać, że ceny
  przyspieszają właśnie tam, gdzie sięga graf. Że wspólna wiedza trafia do cen tym szybciej, im więcej osób na niej handluje, wiadomo z teorii (Holden i Subrahmanyam 1992). Modelu, który łączy te elementy, nie znaleźliśmy w przeglądzie OpenAlex, arXiv i sieci, ale większość prac znamy tylko ze streszczeń.
- **Czym jest drugi scenariusz rynku?** Zmieniamy trzy rzeczy naraz: gdy brakuje jednej strony arkusza, ceną jest ostatnia transakcja, spread jest szerszy, a animatorzy mają 200 razy więcej gotówki. Sprawdzamy, czy wynik się utrzymuje, a nie która z nich działa.
- **Czy trend naprawdę zarabia, gdy gra na nim więcej osób?** Nie wiemy. Na rynku podstawowym przy 20% grających zysk według cen wynosi 28%, a według prawdziwej wartości jest to 3% straty. W drugim scenariuszu trend zarabia także według wartości, bo dopłacają mu
  animatorzy z dużą gotówką.
- **Czy próg 12–20% dotyczy prawdziwej giełdy?** Nie. Zależy od zasad modelu: nie ma krótkiej sprzedaży, a inwestor nie dostanie więcej gotówki. Gdy grający na trend mają różne horyzonty, próg przesuwa się tylko trochę.
- **Skąd wiadomo, że chodzi o majątek grających na trend?** Z dwóch testów. Zmieniliśmy osobno liczbę i majątek od początku symulacji: większe znaczenie ma majątek. Sprawdziliśmy tylko dwa udziały, 10 i 16%. A po fali odebraliśmy im w sesji 90 nadwyżkę: druga utrata
  równowagi zniknęła, 0 z 14 wobec 12 z 14. Samo wycofanie zleceń nie wystarcza (9 z 14), a odebranie tyle samo handlującym losowo też nie (8 z 14).
