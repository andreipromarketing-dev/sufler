"""
Суфлёр — сопоставление распознанной речи с текстом (русский).
Идея взята из открытых проектов:
- muqo16/ghost-prompter (word_matcher.py, MIT)
- martinwoodward/WinPrompter (FuzzyMatcher.cs, MIT)
Адаптировано под русский язык: ё->е, русские стоп-слова.
Объяснение простыми словами:
- Текст режется на слова-токены.
- Курсор current_index показывает, какое слово читаем сейчас.
- Распознанная фраза сравнивается только с ближайшими словами вперёд (окно),
  чтобы не прыгать через абзацы из-за коротких слов типа "и", "в", "на".
"""

import re
from typing import List, Optional, Tuple


def normalize_ru(text: str) -> str:
    if not text:
        return ""
    text = text.lower().replace("ё", "е")
    # оставляем только русские/латинские буквы и цифры
    text = re.sub(r"[^a-zа-я0-9\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def levenshtein_similarity(s1: str, s2: str) -> float:
    if not s1 and not s2:
        return 1.0
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0
    len1, len2 = len(s1), len(s2)
    # маленькая оптимизация: слишком разная длина = не похоже
    if abs(len1 - len2) > 3 and min(len1, len2) < 5:
        return 0.0
    prev = list(range(len2 + 1))
    for i in range(1, len1 + 1):
        cur = [i] + [0] * len2
        for j in range(1, len2 + 1):
            cost = 0 if s1[i - 1] == s2[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    distance = prev[len2]
    return 1.0 - (distance / max(len1, len2))


# Короткие слова, из-за которых нельзя прыгать далеко
RU_STOP_WORDS = {
    "и", "в", "во", "на", "с", "со", "к", "ко", "у", "о", "об", "от",
    "до", "по", "из", "а", "но", "или", "да", "же", "то", "не", "ни",
    "это", "как", "так", "уже", "еще", "ещё", "для", "при", "про",
    "что", "кто", "где", "когда", "весь", "вся", "все", "был", "была",
}


class ScriptToken:
    __slots__ = ("index", "original_text", "clean_text", "line_number")

    def __init__(self, index: int, original_text: str, line_number: int):
        self.index = index
        self.original_text = original_text
        self.clean_text = normalize_ru(original_text)
        self.line_number = line_number


class WordMatcher:
    """Курсор идёт только вперёд. Прыжки ограничены окном."""

    def __init__(self, script_text: str = "", max_single_jump: int = 4, lookahead_window: int = 22):
        self.script_text = script_text
        self.max_single_jump = max_single_jump
        self.lookahead_window = lookahead_window
        self.tokens: List[ScriptToken] = []
        self.current_index: int = 0
        self.load_script(script_text)

    def load_script(self, script_text: str):
        self.script_text = script_text or ""
        self.tokens = []
        self.current_index = 0
        if not self.script_text.strip():
            return
        token_counter = 0
        for line_num, line in enumerate(self.script_text.splitlines()):
            for word in line.split():
                if not word.strip():
                    continue
                self.tokens.append(ScriptToken(token_counter, word, line_num))
                token_counter += 1

    @property
    def total_words(self) -> int:
        return len(self.tokens)

    def reset_progress(self):
        self.current_index = 0

    def set_index(self, index: int):
        if not self.tokens:
            self.current_index = 0
            return
        self.current_index = max(0, min(index, len(self.tokens)))

    def advance_by(self, delta: int = 1):
        self.set_index(self.current_index + delta)

    def _score(self, spoken: str, script: str) -> float:
        if not spoken or not script:
            return 0.0
        if spoken == script:
            return 1.0
        if min(len(spoken), len(script)) >= 3 and (
            spoken.startswith(script) or script.startswith(spoken)
        ):
            return 0.88
        if min(len(spoken), len(script)) >= 4:
            return levenshtein_similarity(spoken, script)
        return 0.0

    def match_spoken_phrase(self, recognized_phrase: str) -> Optional[int]:
        """Главный метод. Возвращает новый current_index или None."""
        if not self.tokens or not recognized_phrase.strip():
            return None
        spoken_words = normalize_ru(recognized_phrase).split()
        if not spoken_words:
            return None
        cur = self.current_index
        total = len(self.tokens)
        if cur >= total:
            return None

        # 1) Фразы из 2-6 слов — основной путь (устойчив к скорости речи)
        max_phrase = min(6, len(spoken_words))
        best: Optional[Tuple[float, int]] = None
        for count in range(max_phrase, 1, -1):
            suffix = spoken_words[-count:]
            first_start = max(0, cur - 3)
            last_start = min(total - count, cur + self.lookahead_window - count + 1)
            for start in range(first_start, last_start + 1):
                end = start + count - 1
                if end < cur:
                    continue
                scores = [
                    self._score(sp, self.tokens[start + off].clean_text)
                    for off, sp in enumerate(suffix)
                ]
                strong = sum(s >= 0.82 for s in scores)
                avg = sum(scores) / count
                need_strong = 2
                threshold = 0.64 if count >= 3 else 0.78
                if strong < need_strong or avg < threshold:
                    continue
                adjusted = avg - max(0, start - cur) * 0.012
                if best is None or adjusted > best[0]:
                    best = (adjusted, end)
        if best is not None:
            # end — индекс последнего совпавшего слова, курсор ставим ПОСЛЕ него
            self.set_index(best[1] + 1)
            return self.current_index

        # 2) Одно слово — только ближайшие слова, осторожно
        latest = spoken_words[-1]
        immediate_end = min(total, cur + self.max_single_jump + 1)
        for i in range(cur, immediate_end):
            clean = self.tokens[i].clean_text
            if not clean:
                continue
            score = self._score(latest, clean)
            if score >= 1.0 or (latest not in RU_STOP_WORDS and score >= 0.76):
                self.set_index(i + 1)
                return self.current_index
        return None

    def resync_search(self, recognized_phrase: str, limit: int = 200) -> Optional[int]:
        """Перезахват: широкий поиск вперёд, когда обычный трекинг отстал
        (паузы, шум, сброс стрима). Ищет конец фразы в следующих `limit`
        словах БЕЗ штрафа за дальность. Вызывать после 3–4 пустых фраз."""
        if not self.tokens or not recognized_phrase.strip():
            return None
        spoken_words = normalize_ru(recognized_phrase).split()
        if len(spoken_words) < 2:
            return None
        cur = self.current_index
        total = len(self.tokens)
        if cur >= total:
            return None
        best = None
        for count in range(min(6, len(spoken_words)), 1, -1):
            suffix = spoken_words[-count:]
            last_start = min(total - count, cur + limit - count + 1)
            for start in range(cur, last_start + 1):
                end = start + count - 1
                scores = [
                    self._score(sp, self.tokens[start + off].clean_text)
                    for off, sp in enumerate(suffix)
                ]
                strong = sum(s >= 0.82 for s in scores)
                avg = sum(scores) / count
                threshold = 0.64 if count >= 3 else 0.78
                if strong < 2 or avg < threshold:
                    continue
                if best is None or avg > best[0]:
                    best = (avg, end)
        if best is not None:
            self.set_index(best[1] + 1)
            return self.current_index
        return None
