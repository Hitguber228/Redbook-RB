"""
Сервис фенологии и календаря природы Беларуси (чистая бизнес-логика без Flet).
"""

import re
from typing import Any, Dict, List, Optional

from ..domain_constants import normalize_search_text


MONTHS_SHORT: Dict[str, List[str]] = {
    "ru": ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"],
    "be": ["Сту", "Лют", "Сак", "Кра", "Май", "Чэр", "Ліп", "Жні", "Вер", "Кас", "Ліс", "Сне"],
}

MONTHS_FULL: Dict[str, List[str]] = {
    "ru": [
        "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
        "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
    ],
    "be": [
        "Студзень", "Люты", "Сакавік", "Красавік", "Май", "Чэрвень",
        "Ліпень", "Жнівень", "Верасень", "Кастрычнік", "Лістапад", "Снежань",
    ],
}

MONTHS_GENITIVE: Dict[str, List[str]] = {
    "ru": [
        "января", "февраля", "марта", "апреля", "мая", "июня",
        "июля", "августа", "сентября", "октября", "ноября", "декабря",
    ],
    "be": [
        "студзеня", "лютага", "сакавіка", "красавіка", "мая", "чэрвеня",
        "ліпеня", "жніўня", "верасня", "кастрычніка", "лістапада", "снежня",
    ],
}

MONTHS_PREPOSITIONAL: Dict[str, List[str]] = {
    "ru": [
        "в январе", "в феврале", "в марте", "в апреле", "в мае", "в июне",
        "в июле", "в августе", "в сентябре", "в октябре", "в ноябре", "в декабре",
    ],
    "be": [
        "у студзені", "у лютым", "у сакавіку", "у красавіку", "у маі", "у чэрвені",
        "у ліпені", "у жніўні", "у верасні", "у кастрычніку", "у лістападзе", "у снежні",
    ],
}

SEASON_LABELS: Dict[str, Dict[str, str]] = {
    "winter": {"ru": "Зима", "be": "Зіма"},
    "spring": {"ru": "Весна", "be": "Вясна"},
    "summer": {"ru": "Лето", "be": "Лета"},
    "autumn": {"ru": "Осень", "be": "Восень"},
}

SEASON_TOKEN: Dict[str, str] = {
    "winter": "accent_slate",
    "spring": "cat_iv",
    "summer": "accent_amber",
    "autumn": "accent_earth",
}

PHASE_TITLES: Dict[int, Dict[str, str]] = {
    1: {"ru": "Глубокая зима и следы на снегу", "be": "Глыбокая зіма і сляды на снезе"},
    2: {"ru": "Предвесенье и зимний покой", "be": "Прадвесне і зімовы спакой"},
    3: {"ru": "Весеннее пробуждение и первые проталины", "be": "Веснавое абуджэнне і першыя праталіны"},
    4: {"ru": "Первоцветы и массовый прилёт птиц", "be": "Першацветы і масавы прылёт птушак"},
    5: {"ru": "Пик цветения, токования и нереста", "be": "Пік цвіцення, такавання і нерасту"},
    6: {"ru": "Сезон тишины и гнездования", "be": "Сезон цішыні і гнездавання"},
    7: {"ru": "Разгар лета, слётки и водные виды", "be": "Разгар лета, падлёткі і водныя віды"},
    8: {"ru": "Созревание плодов и начало миграций", "be": "Паспяванне пладоў і пачатак міграцый"},
    9: {"ru": "Осенние миграции и грибная пора", "be": "Восеньскія міграцыі і грыбная пара"},
    10: {"ru": "Листопад и подготовка к зиме", "be": "Лістапад і падрыхтоўка да зімы"},
    11: {"ru": "Предзимье и первые заморозки", "be": "Перадзім'е і першыя замаразкі"},
    12: {"ru": "Зимний покой и следы на снегу", "be": "Зімовы спакой і сляды на снезе"},
}

_ORCHID_GENERA = [
    "cypripedium", "orchis", "dactylorhiza", "epipactis", "cephalanthera",
    "neottia", "listera", "ophrys", "gymnadenia", "platanthera", "liparis",
    "malaxis", "hammarbya", "corallorhiza", "epipogium", "herminium",
    "coeloglossum", "traunsteinera", "anacamptis", "neotinea",
]

_HIBERNATOR_GENERA = {
    "ursus", "meles", "glis", "muscardinus", "dryomys", "eliomys",
    "spermophilus", "cricetus", "sicista", "erinaceus", "myotis",
    "nyctalus", "barbastella", "plecotus", "eptesicus", "pipistrellus",
    "vespertilio", "rhinolophus",
}


def _ev(
    ev_id: str,
    icon: str,
    title_ru: str,
    title_be: str,
    text_ru: str,
    text_be: str,
    do_ru: str,
    do_be: str,
    dont_ru: str,
    dont_be: str,
    flt: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "id": ev_id,
        "icon": icon,
        "title_ru": title_ru,
        "title_be": title_be,
        "text_ru": text_ru,
        "text_be": text_be,
        "do_ru": do_ru,
        "do_be": do_be,
        "dont_ru": dont_ru,
        "dont_be": dont_be,
        "filter": flt,
    }


_SNOW_TRACKS = lambda m: _ev(
    f"m{m}_tracks", "pets",
    "Следы на снегу", "Сляды на снезе",
    "На свежем снегу легко заметить следы зубра, рыси и выдры в поймах и пущах.",
    "На свежым снезе лёгка заўважыць сляды зубра, рысі і выдры ў поймавых лясах.",
    "Наблюдать издалека, фиксировать следы в дневнике.",
    "Назіраць здалёк, фіксаваць сляды ў дзённіку.",
    "Преследовать зверей по следу и шуметь у мест кормёжки.",
    "Пераследаваць звяроў па следзе і шумець ля месцаў кармлення.",
    {"taxon_groups": ["mammals"]},
)

_WINTER_BIRDS = lambda m: _ev(
    f"m{m}_birds", "flutter_dash",
    "Зимовка птиц и подкормка", "Зімоўка птушак і падкормка",
    "Оседлые хищники и тетеревиные держатся у незамерзающих водоёмов и хвойных массивов.",
    "Аселыя драпежнікі і цецеруковыя трымаюцца ля незамярзальных вадаёмаў і хвойнікаў.",
    "Подсыпать несолёные семена в кормушки в морозы.",
    "Падсыпаць несалёнае насенне ў кармушкі ў маразы.",
    "Кормить водоплавающих птиц чёрным или свежим белым хлебом.",
    "Карміць вадаплаўных птушак чорным ці свежым белым хлебам.",
    {"taxon_groups": ["birds"]},
)

_EVERGREENS_MOSS = lambda m: _ev(
    f"m{m}_lichens", "park",
    "Вечнозелёные мхи и лишайники", "Вечназялёныя імхі і лішайнікі",
    "На старых дубах и елях в зимнем лесу особенно заметны редкие лишайники и мхи.",
    "На старых дубах і елках у зімовым лесе добра бачныя рэдкія лішайнікі і імхі.",
    "Изучать кору старых деревьев с лупой без повреждений.",
    "Вывучаць кару старых дрэў з лупай без пашкоджанняў.",
    "Собирать мох и лишайники с коры на сувениры или гербарий.",
    "Збіраць мох і лішайнікі з кары на сувеніры ці гербарый.",
    {"taxon_groups": ["mosses", "lichens"]},
)

_PRIMROSE_BAN = lambda m: _ev(
    f"m{m}_primrose", "local_florist",
    "Охрана первоцветов (КоАП РБ)", "Ахова першацветаў (КаАП РБ)",
    "Цветут сон-трава и черемша. За сбор краснокнижных растений предусмотрен штраф до 30 базовых величин.",
    "Цвітуць сон-трава і чарамша. За збор чырвонакніжных раслін прадугледжаны штраф да 30 базавых велічынь.",
    "Фотографировать первоцветы на месте, не срывая бутоны.",
    "Фатаграфаваць першацветы на месцы, не зрываючы бутоны.",
    "Рвать дикорастущие букеты и выкапывать луковицы.",
    "Ірваць дзікарослыя букеты і выкопваць цыбуліны.",
    {"taxon_groups": ["vascular_plants"], "early_only": True},
)

_LEK_BIRDS = lambda m: _ev(
    f"m{m}_lek", "eco",
    "Весенний прилёт и ток птиц", "Вясновы прылёт і такаванне птушак",
    "Возвращаются перелётные виды, а на болотах и в борах начинается ток глухаря и тетерева.",
    "Вяртаюцца пералётныя віды, а на балотах і ў барах пачынаецца такаванне глушца і цецерука.",
    "Соблюдать тишину на лесных дорогах и болотах на рассвете.",
    "Захоўваць цішыню на лясных дарогах і балотах на світанні.",
    "Подходить к токовищам и запускать дроны над гнездовьями.",
    "Падыходзіць да такавішчаў і запускаць дроны над гнездоўямі.",
    {"taxon_groups": ["birds"]},
)

_DRY_GRASS_BAN = lambda m: _ev(
    f"m{m}_grass", "warning_amber",
    "Запрет весенних палов травы", "Забарона вясновых палаў травы",
    "Выжигание сухой растительности уничтожает кладки птиц, редких насекомых, земноводных и первоцветы.",
    "Выпальванне сухой расліннасці знішчае кладкі птушак, рэдкіх насякомых, земнаводных і першацветы.",
    "Сообщать о возгораниях сухой травы по номеру 101 или 112.",
    "Паведамляць пра ўзгаранні сухой травы па нумары 101 ці 112.",
    "Поджигать сухую траву на пойменных лугах и опушках.",
    "Падпальваць сухую траву на поймавых лугах і ўзлесках.",
    {"kingdom": "animals"},
)

_SILENCE_NESTING = lambda m: _ev(
    f"m{m}_silence", "volume_off",
    "Сезон тишины и слётки", "Сезон цішыні і падлёткі",
    "У птиц идёт выкармливание птенцов. Найденного на земле слётка забирать домой нельзя — родители рядом.",
    "У птушак ідзе выкормліванне птушанят. Знойдзенага на зямлі падлётка забіраць дадому нельга.",
    "Обойти гнездо стороной, держать собак на поводке в парках и лесу.",
    "Абысці гняздо бокам, трымаць сабак на павадку ў парках і лесе.",
    "Трогать птенцов в траве и приближаться к гнёздам хищных птиц.",
    "Чапаць птушанят у траве і набліжацца да гнёздаў драпежных птушак.",
    {"taxon_groups": ["birds"]},
)

_ORCHIDS_PEAK = lambda m: _ev(
    f"m{m}_orchids", "spa",
    "Пик цветения лесных орхидей", "Пік цвіцення лясных архідэй",
    "Расцветают венерин башмачок и пальчатокоренники на влажных лугах и в широколиственных лесах.",
    "Расцвітаюць венерын чаравічак і пальчатакарэннікі на вільготных лугах і ў шыракалістых лясах.",
    "Идти по существующим тропам, чтобы не вытаптывать почву.",
    "Ісці па існуючых сцежках, каб не вытоптваць глебу.",
    "Срывать орхидеи: без симбиоза с грибами они погибают в саду.",
    "Зрываць архідэі: без сімбіёзу з грыбамі яны гінуць у садзе.",
    {"genera": _ORCHID_GENERA},
)

_AQUATIC_SPAWN = lambda m: _ev(
    f"m{m}_fish", "water",
    "Охрана редких рыб и водоёмов", "Ахова рэдкіх рыб і вадаёмаў",
    "В чистых реках и озёрах держатся стерлядь, кумжа и редкие водные растения.",
    "У чыстых рэках і азёрах трымаюцца сцерлядзь, кумжа і рэдкія водныя расліны.",
    "Соблюдать правила рыболовства и водоохранные зоны.",
    "Захоўваць правілы рыбалоўства і водаахоўныя зоны.",
    "Заходить на моторных лодках в нерестовые протоки.",
    "Заходзіць на маторных лодках у нераставыя пратокі.",
    {"taxon_groups": ["fish"]},
)

_AUTUMN_MIGRATION = lambda m: _ev(
    f"m{m}_migration", "flight_takeoff",
    "Осенняя миграция птиц", "Восеньская міграцыя птушак",
    "Журавли, чёрные аисты и кулики собираются в стаи перед отлётом на зимовку.",
    "Жураўлі, чорныя буслы і кулікі збіраюцца ў чароды перад адлётам на зімоўку.",
    "Наблюдать за пролётными стаями с биноклем с открытых берегов.",
    "Назіраць за пралётнымі чародамі з біноклем з адкрытых берагоў.",
    "Беспокоить отдыхающие стаи на мелководьях и болотах.",
    "Турбаваць адпачываючыя чароды на мелкаводдзях і балотах.",
    {"taxon_groups": ["birds"]},
)

_MUSHROOMS_SEASON = lambda m: _ev(
    f"m{m}_mushrooms", "forest",
    "Сезон редких грибов", "Сезон рэдкіх грыбоў",
    "В старовозрастных лесах появляются плодовые тела спарассиса курчавого и редких трутовиков.",
    "У стараўзроставых лясах з'яўляюцца пладовыя целы спарасісу кучаравага і рэдкіх губаў.",
    "Фиксировать находку на фото для научных наблюдений.",
    "Фіксаваць знаходку на фота для навуковых назіранняў.",
    "Срезать редкие грибы и разрывать лесную подстилку вокруг грибницы.",
    "Зразаць рэдкія грыбы і разрываць лясны подсціл вакол грыбніцы.",
    {"taxon_groups": ["mushrooms"]},
)

_HIBERNATION_PREP = lambda m: _ev(
    f"m{m}_hibernation", "bedtime",
    "Подготовка к зимней спячке", "Падрыхтоўка да зімовай спячкі",
    "Бурый медведь, барсук, сони и летучие мыши накапливают жир и уходят в зимние убежища.",
    "Буры мядзведзь, барсук, соні і кажаны назапашваюць тлушч і адыходзяць у зімовыя сховішчы.",
    "Сохранять тишину в глухих участках леса и старых дуплах.",
    "Захоўваць цішыню ў глухіх участках лесу і старых дуплах.",
    "Беспокоить норы, пещеры и зимовочные укрытия рукокрылых.",
    "Турбаваць норы, пячоры і зімовачныя сховішчы рукакрылых.",
    {"genera": list(_HIBERNATOR_GENERA)},
)


EVENTS: Dict[int, List[Dict[str, Any]]] = {
    1: [_SNOW_TRACKS(1), _WINTER_BIRDS(1), _EVERGREENS_MOSS(1)],
    2: [_SNOW_TRACKS(2), _WINTER_BIRDS(2), _EVERGREENS_MOSS(2)],
    3: [_PRIMROSE_BAN(3), _LEK_BIRDS(3), _DRY_GRASS_BAN(3)],
    4: [_PRIMROSE_BAN(4), _LEK_BIRDS(4), _DRY_GRASS_BAN(4)],
    5: [_LEK_BIRDS(5), _ORCHIDS_PEAK(5), _AQUATIC_SPAWN(5)],
    6: [_SILENCE_NESTING(6), _ORCHIDS_PEAK(6), _AQUATIC_SPAWN(6)],
    7: [_SILENCE_NESTING(7), _ORCHIDS_PEAK(7), _MUSHROOMS_SEASON(7)],
    8: [_AUTUMN_MIGRATION(8), _MUSHROOMS_SEASON(8), _AQUATIC_SPAWN(8)],
    9: [_AUTUMN_MIGRATION(9), _MUSHROOMS_SEASON(9), _HIBERNATION_PREP(9)],
    10: [_AUTUMN_MIGRATION(10), _MUSHROOMS_SEASON(10), _HIBERNATION_PREP(10)],
    11: [_HIBERNATION_PREP(11), _EVERGREENS_MOSS(11), _SNOW_TRACKS(11)],
    12: [_SNOW_TRACKS(12), _WINTER_BIRDS(12), _EVERGREENS_MOSS(12)],
}


def season_of(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    return "autumn"


def _genus_of(sp: Dict[str, Any]) -> str:
    m = re.match(r"^\s*([A-Za-z-]+)", sp.get("name_lat") or "")
    return m.group(1).lower() if m else ""


def species_active(sp: Dict[str, Any], month: int) -> bool:
    months = sp.get("phenology_months") or []
    return month in months


def month_counts(species: List[Dict[str, Any]], kingdom: Optional[str] = None) -> List[int]:
    counts = [0] * 12
    for sp in species:
        if kingdom and sp.get("kingdom") != kingdom:
            continue
        for m in set(sp.get("phenology_months") or []):
            if 1 <= m <= 12:
                counts[m - 1] += 1
    return counts


def kingdom_counts(species: List[Dict[str, Any]], month: int) -> Dict[str, int]:
    res = {"animals": 0, "plants": 0, "fungi": 0, "total": 0}
    for sp in species:
        if not species_active(sp, month):
            continue
        k = sp.get("kingdom")
        if k in res:
            res[k] += 1
        res["total"] += 1
    return res


def _matches_event(sp: Dict[str, Any], event: Dict[str, Any]) -> bool:
    flt = event.get("filter") or {}
    if not flt:
        return True
    if flt.get("kingdom") and sp.get("kingdom") != flt["kingdom"]:
        return False
    if flt.get("taxon_groups") and sp.get("taxon_group") not in flt["taxon_groups"]:
        return False
    if flt.get("species_ids") and sp.get("id") not in flt["species_ids"]:
        return False
    if flt.get("genera") and _genus_of(sp) not in flt["genera"]:
        return False
    if flt.get("early_only"):
        months = sp.get("phenology_months") or []
        if not months or min(months) > 4:
            return False
    return True


def filter_species(
    species: List[Dict[str, Any]],
    month: int,
    kingdom: Optional[str] = None,
    event: Optional[Dict[str, Any]] = None,
    query: str = "",
    lang: str = "ru",
) -> List[Dict[str, Any]]:
    q = normalize_search_text(query)
    result: List[Dict[str, Any]] = []
    for sp in species:
        if not species_active(sp, month):
            continue
        if kingdom and sp.get("kingdom") != kingdom:
            continue
        if event and not _matches_event(sp, event):
            continue
        if q:
            hay = normalize_search_text(
                f"{sp.get('name_ru') or ''} {sp.get('name_be') or ''} {sp.get('name_lat') or ''}"
            )
            if q not in hay:
                continue
        result.append(sp)
    name_key = "name_be" if lang == "be" else "name_ru"
    result.sort(key=lambda s: normalize_search_text(s.get(name_key) or s.get("name_ru") or ""))
    return result


def season_role(sp: Dict[str, Any], month: int, lang: str = "ru") -> str:
    months = sp.get("phenology_months") or []
    tg = (sp.get("taxon_group") or "").lower()
    genus = _genus_of(sp)
    is_be = lang == "be"

    if len(months) >= 12:
        if tg in ("mosses", "lichens"):
            return "Заўважны круглы год" if is_be else "Заметен круглый год"
        return "Актыўны круглы год" if is_be else "Активен круглый год"

    if tg == "vascular_plants":
        return "Цвіценне" if is_be else "Цветение"
    if tg == "mushrooms":
        return "Пладаношанне" if is_be else "Плодоношение"
    if tg == "birds":
        if month in (4, 5, 6):
            return "Гнездаванне / прылёт" if is_be else "Гнездование / прилёт"
        if month in (8, 9, 10):
            return "Восеньская міграцыя" if is_be else "Осенняя миграция"
        return "Актыўны сезон" if is_be else "Активный сезон"
    if tg == "mammals" and genus in _HIBERNATOR_GENERA and months:
        if month == min(months):
            return "Выхад са спячкі" if is_be else "Выход из спячки"
        if month == max(months):
            return "Падрыхтоўка да спячкі" if is_be else "Подготовка к спячке"
    if tg == "fish":
        return "Актыўны ў вадаёмах" if is_be else "Активен в водоёмах"
    return "Актыўны сезон" if is_be else "Активный сезон"
