import pytest
from src.services.quiz_service import quiz_service

def test_quiz_service_initialization():
    quizzes = quiz_service.get_all_quizzes()
    assert len(quizzes) >= 6, "Должно быть загружено минимум 6 образовательных викторин"

def test_quiz_check_answer_correct():
    quiz_service.reset_score()
    all_q = quiz_service.get_all_quizzes()
    target = all_q[0]
    res = quiz_service.check_answer(quiz_id=target["id"], selected_index=target["correct_index"], language="ru")
    assert res["is_correct"] is True
    assert quiz_service.current_score == 1

def test_quiz_check_answer_incorrect():
    quiz_service.reset_score()
    all_q = quiz_service.get_all_quizzes()
    target = all_q[0]
    wrong_index = (target["correct_index"] + 1) % len(target["options_ru"])
    res = quiz_service.check_answer(quiz_id=target["id"], selected_index=wrong_index, language="ru")
    assert res["is_correct"] is False
    assert quiz_service.current_score == 0

def test_quiz_certificate_generation():
    quiz_service.reset_score()
    quiz_service.current_score = 5
    quiz_service.total_answered = 6
    cert = quiz_service.get_certificate_data(user_name="Иван", language="ru")
    assert cert["user_name"] == "Иван"
    assert "score" in cert
    assert "rank" in cert

def test_quiz_categories():
    cats_ru = quiz_service.get_categories("ru")
    assert len(cats_ru) == 6
    assert any(c["id"] == "tournament" for c in cats_ru)
    assert any(c["id"] == "photo" for c in cats_ru)
    assert any(c["id"] == "tracks" for c in cats_ru)
    assert not any(c["id"] == "voice" for c in cats_ru)

    cats_be = quiz_service.get_categories("be")
    assert len(cats_be) == 6

def test_quiz_view_states():
    from src.ui.views.quiz_view import QuizView
    
    selected_species = []
    view = QuizView(
        get_language=lambda: "ru",
        on_select_species=lambda sid: selected_species.append(sid)
    )
    assert view.view_state == "categories"
    assert view.content is not None

    # Запуск категории
    view._start_category("animals")
    assert view.view_state == "question"
    assert len(view.session_quizzes) > 0
    assert view.content is not None
    assert view.answer_checked is False

    # Выбор варианта и проверка ответа
    view._select_option(0)
    assert view.selected_option == 0
    view._handle_action_btn(None)
    assert view.answer_checked is True
    assert view.last_result is not None

    # Переход к сертификату
    view.view_state = "certificate"
    view._build_ui()
    assert view.content is not None

    # Проверка вызова паспорта вида
    view._open_species("bison-bonasus")
    assert "bison-bonasus" in selected_species

    # Возврат к категориям
    view._return_to_categories(None)
    assert view.view_state == "categories"

def test_full_quiz_session():
    from src.ui.views.quiz_view import QuizView
    view = QuizView(get_language=lambda: "ru")
    view._start_category("tournament")
    assert len(view.session_quizzes) == 10
    for _ in range(10):
        assert view.view_state == "question"
        view._select_option(0)
        view._handle_action_btn(None) # check answer
        view._handle_action_btn(None) # next question or finish
    assert view.view_state == "certificate"
    assert view.content is not None

def test_quiz_session_options_shuffled():
    session_q = quiz_service.start_session("tournament", limit=10)
    indices = [q["correct_index"] for q in session_q]
    assert len(set(indices)) > 1, f"Indices should be distributed, got {indices}"
    assert any(q["quiz_type"] == "photo" for q in session_q), "Tournament should mix in photo quizzes"

def test_photo_quiz_generation_and_view():
    import os
    from src.ui.views.quiz_view import QuizView

    session_q = quiz_service.start_session("photo", limit=10)
    assert len(session_q) == 10
    for q in session_q:
        assert q["quiz_type"] == "photo"
        assert q["media_url"] and q["media_url"].startswith("/images/species/")
        assert os.path.exists(os.path.join("assets", q["media_url"].lstrip("/")))
        assert len(q["options_ru"]) == 4
        assert len(set(q["options_ru"])) == 4
        assert len(q["options_be"]) == 4
        assert 0 <= q["correct_index"] < 4
        assert q["related_species_id"]

    # Проверка ответа на сгенерированный фото-вопрос
    first_q = session_q[0]
    res = quiz_service.check_answer(first_q["id"], first_q["correct_index"], language="ru")
    assert res["is_correct"] is True
    assert res["related_species_id"] == first_q["related_species_id"]

    # Проверка рендера в QuizView (RU и BE)
    for lang in ("ru", "be"):
        view = QuizView(get_language=lambda l=lang: l)
        view._start_category("photo")
        assert view.view_state == "question"
        assert view.content is not None
        view._select_option(view.session_quizzes[0]["correct_index"])
        view._handle_action_btn(None)
        assert view.answer_checked is True
        assert view.last_result["is_correct"] is True


def test_concurrent_quiz_sessions_isolated():
    """Две параллельные сессии (например, два ученика в Web-режиме) не влияют друг на друга."""
    from src.ui.views.quiz_view import QuizView

    student_a = QuizView(get_language=lambda: "ru")
    student_b = QuizView(get_language=lambda: "be")

    student_a._start_category("animals")
    student_b._start_category("law")

    # Ученик A отвечает правильно 2 раза
    for _ in range(2):
        corr = student_a.session_quizzes[student_a.current_index]["correct_index"]
        student_a._select_option(corr)
        student_a._handle_action_btn(None)
        student_a._handle_action_btn(None)

    # Ученик B отвечает неправильно
    wrong_b = (student_b.session_quizzes[0]["correct_index"] + 1) % 4
    student_b._select_option(wrong_b)
    student_b._handle_action_btn(None)

    assert student_a.session.current_score == 2
    assert student_a.session.total_answered == 2
    assert student_b.session.current_score == 0
    assert student_b.session.total_answered == 1
    assert student_a.active_category_id == "animals"
    assert student_b.active_category_id == "law"


def test_interactive_game_blitz_flow():
    """Проверка игры 1: «Красная книга или обычный вид?» (10 раундов до сертификата)."""
    import os
    from src.ui.views.quiz_view import QuizView

    games_ru = quiz_service.get_games("ru")
    games_be = quiz_service.get_games("be")
    assert len(games_ru) == 3
    assert len(games_be) == 3

    view = QuizView(get_language=lambda: "ru", is_dark_mode=lambda: False)
    view._start_game("blitz")
    assert view.view_state == "blitz"
    assert len(view.blitz_rounds) == 10
    assert view.session.max_possible_score == 10
    # В наборе должны быть и краснокнижные, и обычные виды с существующими локальными фото
    assert any(r["is_redbook"] for r in view.blitz_rounds)
    assert any(not r["is_redbook"] for r in view.blitz_rounds)
    for r in view.blitz_rounds:
        assert os.path.exists(os.path.join("assets", r["image_url"].lstrip("/")))

    for idx in range(10):
        expected = view.blitz_rounds[idx]["is_redbook"]
        view._answer_blitz(expected)
        assert view.answer_checked is True
        assert view.last_result["is_correct"] is True
        view._next_blitz_round()

    assert view.view_state == "certificate"
    assert view.session.current_score == 10
    cert = view.session.get_certificate_data("Анна", language="ru")
    assert cert["percentage"] == "100%"


def test_interactive_game_eco_pairs_flow():
    """Проверка игры 2: «Экологические пары: Вид ↔ Биотоп и ООПТ» (3 раунда × 4 пары, учёт ошибок)."""
    from src.ui.views.quiz_view import QuizView

    lang_ref = ["ru"]
    dark_ref = [False]
    view = QuizView(get_language=lambda: lang_ref[0], is_dark_mode=lambda: dark_ref[0])
    view._start_game("eco_pairs")
    assert view.view_state == "eco_pairs"
    assert len(view.pairs_rounds) == 3
    assert view.session.max_possible_score == 12

    # В 1-м раунде делаем 1 намеренную ошибку на первой паре, затем собираем все 4 пары
    r0_left = view.pairs_rounds[0]["left_items"]
    first_pid = r0_left[0]["pair_id"]
    wrong_pid = r0_left[1]["pair_id"]

    view._select_left_pair(first_pid)
    view._try_match_eco_pair(wrong_pid)
    assert view.pairs_feedback_error is True
    assert first_pid in view.pairs_failed_once

    # Переключаем язык и тёмную тему прямо посреди раунда — стейт не теряется
    lang_ref[0] = "be"
    dark_ref[0] = True
    view._build_ui()
    assert view.view_state == "eco_pairs"

    for item in r0_left:
        view._select_left_pair(item["pair_id"])
        view._try_match_eco_pair(item["pair_id"])
    assert len(view.pairs_matched) == 4
    # За раунд с 1 промахом должно начислиться ровно 3 балла из 4
    assert view.session.current_score == 3
    view._next_eco_pairs_round()

    # Проходим раунды 2 и 3 безошибочно (+8 баллов)
    for _ in range(2):
        cur_left = view.pairs_rounds[view.current_index]["left_items"]
        for item in cur_left:
            view._select_left_pair(item["pair_id"])
            view._try_match_eco_pair(item["pair_id"])
        view._next_eco_pairs_round()

    assert view.view_state == "certificate"
    assert view.session.current_score == 11
    cert = view.session.get_certificate_data("Мікіта", language="be")
    assert cert["score"] == "11 з 12"


def test_interactive_game_detective_flow():
    """Проверка игры 3: «Полевой детектив: 3 улики» (маскировка имени и система баллов 3 -> 2 -> 1)."""
    from src.ui.views.quiz_view import QuizView

    view = QuizView(get_language=lambda: "ru")
    view._start_game("detective")
    assert view.view_state == "detective"
    assert len(view.detective_cases) == 5
    assert view.session.max_possible_score == 15

    # Убеждаемся, что улики 1 и 2 не содержат прямого названия загаданного вида
    for c in view.detective_cases:
        assert c["name_lat"].lower() not in c["clues_ru"][1].lower()
        assert c["name_ru"].lower() not in c["clues_ru"][1].lower()

    # Дело 1: угадываем сразу с 1-й улики (+3 балла)
    view._select_option(view.detective_cases[0]["correct_index"])
    view._handle_detective_action()
    assert view.detective_earned_points == 3
    view._handle_detective_action()

    # Дело 2: открываем 2-ю улику и угадываем (+2 балла)
    view._reveal_next_clue()
    assert view.detective_revealed_clues == 2
    view._select_option(view.detective_cases[1]["correct_index"])
    view._handle_detective_action()
    assert view.detective_earned_points == 2
    view._handle_detective_action()

    # Дело 3: открываем все 3 улики и угадываем (+1 балл)
    view._reveal_next_clue()
    view._reveal_next_clue()
    assert view.detective_revealed_clues == 3
    view._select_option(view.detective_cases[2]["correct_index"])
    view._handle_detective_action()
    assert view.detective_earned_points == 1
    view._handle_detective_action()

    # Дела 4 и 5: ошибаемся (+0) и угадываем с 1-й улики (+3) -> итого 3+2+1+0+3 = 9 из 15
    wrong_3 = (view.detective_cases[3]["correct_index"] + 1) % 4
    view._select_option(wrong_3)
    view._handle_detective_action()
    assert view.detective_earned_points == 0
    view._handle_detective_action()

    view._select_option(view.detective_cases[4]["correct_index"])
    view._handle_detective_action()
    view._handle_detective_action()

    assert view.view_state == "certificate"
    assert view.session.current_score == 9
    cert = view.session.get_certificate_data("Дарья", language="ru")
    assert cert["score"] == "9 из 15"
    assert cert["percentage"] == "60%"


def test_quiz_view_four_top_tabs_switching_and_state_persistence():
    """Проверяет переключение между 4 верхними вкладками и сохранение прогресса каждой вкладки."""
    from src.ui.views.quiz_view import QuizView

    view = QuizView(get_language=lambda: "ru")
    assert view.active_mode_tab == "tests"
    assert view.view_state == "categories"

    # 1. Запускаем тест на вкладке «Тесты» и отвечаем на 1-й вопрос
    view._start_category("animals")
    assert view.active_mode_tab == "tests"
    assert view.view_state == "question"
    corr_0 = view.session_quizzes[0]["correct_index"]
    view._select_option(corr_0)
    view._handle_action_btn(None)
    view._handle_action_btn(None)
    assert view.current_index == 1
    assert view.session.current_score == 1

    # 2. Переключаемся на вкладку «Полевой детектив» — игра сразу стартует с 1-го дела
    view._switch_mode_tab("detective")
    assert view.active_mode_tab == "detective"
    assert view.view_state == "detective"
    assert view.current_index == 0
    assert view.session.current_score == 0
    view._reveal_next_clue()
    assert view.detective_revealed_clues == 2

    # 3. Переключаемся на вкладку «Экологические пары» — игра сразу стартует
    view._switch_mode_tab("eco_pairs")
    assert view.active_mode_tab == "eco_pairs"
    assert view.view_state == "eco_pairs"
    first_pair = view.pairs_rounds[0]["left_items"][0]["pair_id"]
    view._select_left_pair(first_pair)
    view._try_match_eco_pair(first_pair)
    assert first_pair in view.pairs_matched
    assert view.session.current_score == 1

    # 4. Переключаемся на вкладку «Красная книга / Обычный» — игра сразу стартует
    view._switch_mode_tab("blitz")
    assert view.active_mode_tab == "blitz"
    assert view.view_state == "blitz"
    assert len(view.blitz_rounds) == 10

    # 5. Возвращаемся на «Полевой детектив» и «Тесты» — весь прогресс на месте!
    view._switch_mode_tab("detective")
    assert view.view_state == "detective"
    assert view.detective_revealed_clues == 2

    view._switch_mode_tab("tests")
    assert view.view_state == "question"
    assert view.current_index == 1
    assert view.session.current_score == 1


def test_eco_pairs_derangement_and_expanded_question_bank():
    """Проверяет отсутствие 1-А, 2-Б в Экологических парах и расширенный банк вопросов во всех темах."""
    for _ in range(10):
        rounds = quiz_service.build_eco_pairs_rounds(rounds_count=3)
        for rnd in rounds:
            left = rnd["left_items"]
            right = rnd["right_items"]
            assert len(left) == len(right) == 4
            assert all(l["pair_id"] != r["pair_id"] for l, r in zip(left, right))

    all_static = quiz_service.get_all_quizzes()
    assert len(all_static) >= 50

    for cat_id in ("animals", "plants", "tracks", "law", "photo", "tournament"):
        q_set = quiz_service.build_quiz_set(cat_id, limit=10)
        assert len(q_set) == 10, f"Expected 10 questions for {cat_id}, got {len(q_set)}"





