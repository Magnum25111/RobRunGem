# Rob Run – Gem/Sælg-hjælper

Viser live på din anden skærm, hvilke items i din vault du skal **gemme** til Collection Table (grøn) og markeret med en grøn ramme. Alt andet er umarkeret.

## Sådan virker det (og hvorfor det er sikkert)
- Programmet tager billeder af din skærm ligesom OBS eller Discord-skærmdeling.
- Det åbner **aldrig** spillets filer, læser ikke spillets hukommelse og sender ingen taster eller klik til spillet.
- Vinduet vises på din **anden skærm**, ikke oven på spillet.

## Første gang
1. Installer Python fra https://www.python.org/downloads/ og sæt flueben i **"Add python.exe to PATH"**.
2. Dobbeltklik på `app\start.bat`. Første gang tager det et minut at installere det nødvendige.

## Brug
- Spil på din venstre skærm. Programmet kører skjult i baggrunden og kigger kun på skærmen 10 gange i sekundet.
- Når du åbner din vault eller inventory, dukker videovinduet op på din anden skærm (uden at tage fokus fra spillet). Når du lukker den igen, forsvinder vinduet efter et øjeblik.
- Luk programmet med **Q** (mens vinduet er fremme) eller dobbeltklik på `app\stop.bat`.
- Åbn vaulten. Det du skal **gemme**, får en grøn ramme. Alt andet er umarkeret.
- Øverst til venstre står fps (videoens hastighed) og optagelsens hastighed.
- Taster i videovinduet: **G** = sortér, **S** = sets, **E** = menu, **F** = vis/skjul fps, **Q** = luk.
- Items, programmet har set før, huskes (fil: `app/seen_cache.json`), så de vises øjeblikkeligt.

## Sortér efter collections (tast G)
Tryk **G** eller på **SORTÉR** øverst i videoen, mens din safe er åben. Tryk igen for at gå tilbage til de grønne rammer.
- **På felterne**: hvert set har sin egen farve og sit eget nummer (B = Basis, R = Rare, U = Unique, samme numre som i menuen). Felter uden farve er ikke med i et af dine valgte sets, eller også kender programmet dem ikke.
- **Til venstre**: dine lilla og guld sets med de færdige øverst, og derefter dem, der mangler færrest items. Rødt er det, du mangler. "AKTIVT" betyder, at spillet viser en lup på et af itemsene, fordi settet ligger på dit Collection Table nu.
- **Til højre**: en fast plan for hver safe. **Lilla** er R1-R10, **Guld** er U1-U10, og **Grøn** er B1-B14 (bruges kun, når du selv vælger den). Programmet ser på farverne, hvilken safe du har åbnet, og viser dens plan. Klik på fanerne for at se en anden. "+4" på en fane betyder, at du har 4 stakke på dig til den safe.
  - Hvert item har plads til 3 stakke, før næste set begynder. Tryk **3** eller **4** for at vælge antal stakke. Pladserne flytter sig aldrig.
  - Hvid ramme: skal flyttes herover fra tasken, bagagerummet eller den anden safe.
  - Svagt ikon: plads til noget, du mangler.
  - Grå ramme nederst: overskud og ting uden for planen.
- **På safens tomme pladser** ser du et svagt ikon af det, der skal ligge der. Mens du ruller, er markeringerne på safen skjult.
- Hold musen over et item i spillet, så lyser dets pladser op i planen.
- **Rul én gang gennem hver safe**, så alt bliver talt med. Programmet husker én lilla, én guld og én grøn safe, til det lukkes.
- Sker der en fejl, står det med rødt nederst, og fejlen gemmes i `fejl.txt`.

Vil du have plads til flere sets, så fravælg dem, du ikke samler på, i menuen (tast S). Programmet flytter ikke noget. Du flytter selv tingene i spillet.
Størrelser og stakke ligger i `data/item_sizes.json` (fra MetaForge, hentet 28. december 2026).

## Ret selv (uden at kode)
**Musen i videoen:** din mus vises som en hvid pil i videoen, når den er på spilskærmen. Programmet spørger kun Windows, hvor musen står, og rører ikke spillet. Slå det fra med `"show_cursor": false` i config.json.

**Nyt ikon:** tryk på knappen **+ NYT IKON** øverst til højre i videoen. Alle felter bliver gule, og du klikker på det felt, du vil lære programmet. Du kan også starte det fra menuen (Items → "Lær ikon i videoen", eller Tilføj nyt → "Lær et ikon fra spillet"). Så går menuen til side, mens du klikker, og kommer frem igen bagefter. Højreklik i videoen annullerer. Mister spillet fokus, står videoen stille med det sidste billede af vaulten, så du stadig kan ramme feltet.

**Klik på et felt i videoen**, hvis programmet tager fejl eller ikke kender et item. Så åbner et lille vindue med feltet forstørret:
- **Det er dette item (gem)**: vælg det rigtige item i listen (søg ved at skrive). Ikonet gemmes, og feltet genkendes rigtigt fra nu af. Sådan lærer du programmet ny grafik efter en opdatering.
- **Ikke collectable (marker aldrig)**: feltet bliver aldrig markeret igen.
- **Nyt item ...**: opret et nyt item og vælg hvilke sets det er med i.

**Menuen** (tast **E** eller **S** i videovinduet) samler alt:
- **Sets**: alle sets med billeder. Sæt flueben ved dem, du samler på. "Ret set" ændrer navn, kasse, værdi og items.
- **Items**: søg i alle items. Gul tekst = programmet mangler et (nyt) ikon. "Ret" ændrer navn og sets.
- **Tilføj nyt**: guide til nyt item, nyt set eller at lære et ikon fra et skærmbillede.
- **Mine ikoner**: se og slet de ikoner, du har lært programmet.
- **Del med alle**: udgiveren deler sine rettelser, og alle andre henter dem automatisk (ved start og hvert 10. minut).

Alt gemmes med det samme i mappen `mine_rettelser`, og programmet indlæser det selv efter et sekund. Mappen bliver ikke overskrevet, når du pakker en ny version ud.

Bemærk: når du klikker i videovinduet, får det fokus. Klik tilbage i spillet bagefter.

## Hvor hurtig kan videoen blive?
- Optagelsen bruger Windows' Desktop Duplication (via `dxcam`, samme teknik som OBS). Den kan levere 144-240 fps ved 1080p.
- Videoen kan aldrig vises hurtigere end din anden skærms opdateringshastighed (Hz). En 60 Hz-skærm viser max 60 fps, en 144 Hz-skærm max 144.
- Standard-loftet er 144 fps (`max_fps` i config.json). Højere fps koster lidt CPU/GPU, som spillet også bruger, så hold øje med din spil-fps.
- Hvis `dxcam` ikke kan installeres, bruges en langsommere metode (ca. 30-60 fps). Der står "dxcam" eller "mss" ved fps-tælleren.

## Indstillinger (`app/config.json`, laves automatisk når du gemmer sets)
- `game_monitor`: `"auto"` = skærmen længst til venstre. Ellers 1, 2, ...
- `window_monitor`: `"auto"` = den anden skærm.
- `max_fps`: loft for videoen (standard 144). Sæt det til din anden skærms Hz.
- `recognize_per_second`: hvor tit vaulten tjekkes (standard 15). Videoen påvirkes ikke.

## Ting at vide
- **Kun det du skal gemme bliver markeret med grønt.** Alt andet er umarkeret.
- Våben, ammo, granater, armor, medicin, decoders, nøgler, værktøj, dokumenter, kontanter og guldbarrer markeres **ikke** (de bliver ikke foreslået solgt). Kategorierne kommer fra ROB RUN Wiki (474 items).
- Efter seneste opdatering har nogle items fået ny grafik. Alcohol, Carabiner Set, Electronics, Costume Jewelry, ALON GIA Necklace og SUGI Earrings er tilføjet. Car Parts, Weapon Parts og Medications mangler stadig: klik på dem i videoen, når du har dem, og vælg det rigtige navn.
- Stak-tal som "0/10" eller "x3" forstyrrer ikke genkendelsen. Collection Table-skærmen bliver markeret på samme måde som vaulten.
- Data: 34 sets og 108 items fra MetaForge, kategorier og ikoner for alle andre items fra ROB RUN Wiki (hentet 19. december 2026).

## Filer
- `app/app.py` – live-videoen
- `app/sorting.py` – optælling, sets og forslag til placering (test: `python build/test_sorting.py`)
- `app/sort_view.py` – tegner sorteringen (tast G)
- `app/sets_dialog.py` – vinduet til at vælge sets (tast S)
- `app/menu.py` – menuen (tast E/S)
- `app/sync.py` – deling af rettelser
- `app/item_dialog.py` – rettevinduet (klik på et felt)
- `mine_rettelser/` – dine egne rettelser og ikoner (laves automatisk)
- `app/recognizer.py` – genkendelsen
- `app/test_screenshot.py` – test på et gemt billede: `python test_screenshot.py billede.png ud.png`
- `data/collections.json`, `data/icons/`, `data/custom_icons/` – item-data og ikoner
