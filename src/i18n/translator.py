from __future__ import annotations

import json
import os
import re
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QFontComboBox, QGroupBox,
    QLabel, QLineEdit, QMenu, QPlainTextEdit, QTabWidget, QTextEdit, QWidget,
)

LANGUAGES = {
    "pt_BR": "Português (Brasil)", "en": "English", "fr": "Français",
    "es": "Español", "it": "Italiano", "de": "Deutsch",
    "zh_CN": "简体中文", "ko": "한국어", "pl": "Polski",
}

_ALIASES = {
    "brazilianportuguese": "pt_BR", "portuguese": "pt_BR", "english": "en",
    "french": "fr", "spanish": "es", "italian": "it", "german": "de",
    "chinesesimplified": "zh_CN", "chinese": "zh_CN", "korean": "ko",
    "polish": "pl",
}


def _settings_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or Path.home())
    return base / "SectorFlow" / "language.json"


def _catalog_path(language: str) -> Path:
    return Path(__file__).resolve().parent / "locales" / f"{language}.json"


def _normalise(language: str) -> str:
    value = str(language or "").strip()
    return value if value in LANGUAGES else _ALIASES.get(value.lower(), "pt_BR")


def app_language() -> str:
    try:
        data = json.loads(_settings_path().read_text(encoding="utf-8"))
        return _normalise(data.get("language", "pt_BR"))
    except (OSError, ValueError, TypeError):
        return "pt_BR"


def _load_catalog(language: str) -> dict[str, str]:
    catalog: dict[str, str] = {}
    if language != "pt_BR":
        try:
            catalog.update(
                json.loads(_catalog_path(language).read_text(encoding="utf-8"))
            )
        except (OSError, ValueError, TypeError):
            pass
        try:
            supplemental = json.loads(
                (_catalog_path(language).parent / "ui_supplement.json").read_text(
                    encoding="utf-8"
                )
            )
            catalog.update(supplemental.get(language, {}))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    try:
        release_notes = json.loads(
            (_catalog_path(language).parent / "release_notes.json").read_text(
                encoding="utf-8"
            )
        )
        catalog.update(release_notes.get(language, {}))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        lap_archive = json.loads(
            (_catalog_path(language).parent / "lap_archive.json").read_text(
                encoding="utf-8"
            )
        )
        catalog.update(lap_archive.get(language, {}))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return catalog


_language = app_language()
_catalog = _load_catalog(_language)


def _build_reverse_catalog() -> dict[str, str]:
    """Mapeia qualquer tradução conhecida de volta ao texto-base português."""
    reverse: dict[str, str] = {}
    for language in LANGUAGES:
        for source, translated in _load_catalog(language).items():
            if translated and translated != source:
                reverse.setdefault(str(translated), str(source))
    return reverse


# Catalogo reverso (todos os idiomas) so e construido sob demanda:
# em portugues ele nunca e consultado, e carregar os 9 catalogos na
# importacao custava tempo de abertura e ~2 MB retidos sem uso.
_reverse_catalog: dict[str, str] | None = None
_known_sources: set[str] | None = None


def _ensure_reverse_catalog() -> tuple[dict[str, str], set[str]]:
    global _reverse_catalog, _known_sources
    if _reverse_catalog is None or _known_sources is None:
        _reverse_catalog = _build_reverse_catalog()
        _known_sources = set(_reverse_catalog.values())
        for language in LANGUAGES:
            _known_sources.update(_load_catalog(language))
    return _reverse_catalog, _known_sources

# Combos com muitos itens são seletores de fonte (nomes próprios, sem
# tradução); traduzir item a item só custaria tempo a cada troca de idioma.
_FONT_COMBO_MIN_ITEMS = 80


def _source_text(text: str) -> str:
    value = str(text)
    if _language == "pt_BR" and _reverse_catalog is None:
        # Textos-base ja estao em portugues; sem catalogo reverso.
        return value
    reverse, _known = _ensure_reverse_catalog()
    return reverse.get(value, value)


def _is_known_source(text: str) -> bool:
    if _language == "pt_BR" and _known_sources is None:
        return text in _catalog or text == _source_text(text)
    _reverse, known = _ensure_reverse_catalog()
    return text in known


def tr(text: str, **values) -> str:
    source = str(text)
    translated = _catalog.get(source, source)
    if values:
        try:
            return translated.format(**values)
        except (KeyError, ValueError):
            return translated
    return translated


class RuntimeTranslator(QObject):
    language_changed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._translating = False

    def eventFilter(self, watched, event) -> bool:
        # Traduzir em Polish causava reentrada: alterar o texto pode polir o
        # componente novamente e disparar centenas de chamadas encadeadas.
        # Show cobre janelas e editores criados sob demanda sem esse ciclo.
        if (
            event.type() == QEvent.Type.Show
            and isinstance(watched, QWidget)
            and not self._translating
        ):
            self._translating = True
            try:
                self.translate_tree(watched)
            finally:
                self._translating = False
        return False

    @staticmethod
    def _resolve_source(stored, current: str) -> str:
        if stored is None:
            return _source_text(current)
        # Versões anteriores podiam registrar coreano/italiano como texto
        # original se o aplicativo já iniciasse nesse idioma.
        source = _source_text(str(stored))
        current_source = _source_text(current)
        # Texto dinâmico trocado pelo código (ex.: status LMU, botão de
        # atualização): se o texto atual é outra chave conhecida e não é a
        # tradução da fonte guardada, a fonte nova é a que vale.
        if (
            current_source != source
            and _is_known_source(current_source)
            and current != tr(source)
        ):
            return current_source
        return source

    @classmethod
    def _translated(cls, obj: QObject, key: str, current: str) -> str:
        prop = f"_sf_i18n_{key}"
        source = cls._resolve_source(obj.property(prop), current)
        obj.setProperty(prop, source)
        return tr(source)

    def translate_tree(self, root) -> None:
        objects = [root]
        if isinstance(root, QObject):
            objects += root.findChildren(QObject)
        for obj in objects:
            if isinstance(obj, QWidget) and obj.windowTitle():
                obj.setWindowTitle(self._translated(obj, "title", obj.windowTitle()))
            if isinstance(obj, (QLabel, QAbstractButton)) and obj.text():
                obj.setText(self._translated(obj, "text", obj.text()))
            if isinstance(obj, QGroupBox) and obj.title():
                obj.setTitle(self._translated(obj, "group_title", obj.title()))
            if isinstance(obj, QWidget) and obj.toolTip():
                obj.setToolTip(self._translated(obj, "tip", obj.toolTip()))
            if isinstance(obj, (QLineEdit, QPlainTextEdit, QTextEdit)) and obj.placeholderText():
                obj.setPlaceholderText(self._translated(obj, "placeholder", obj.placeholderText()))
            if (
                isinstance(obj, QComboBox)
                and not isinstance(obj, QFontComboBox)
                and obj.count() <= _FONT_COMBO_MIN_ITEMS
                and not obj.property("_sf_i18n_skip")
            ):
                for index in range(obj.count()):
                    key = f"_sf_i18n_item_{index}"
                    source = self._resolve_source(
                        obj.property(key), obj.itemText(index)
                    )
                    obj.setProperty(key, source)
                    obj.setItemText(index, tr(source))
            if isinstance(obj, QTabWidget):
                for index in range(obj.count()):
                    page = obj.widget(index); key = "_sf_i18n_tab"
                    source = page.property(key)
                    if source is None:
                        source = _source_text(obj.tabText(index)); page.setProperty(key, source)
                    else:
                        source = _source_text(str(source)); page.setProperty(key, source)
                    obj.setTabText(index, tr(str(source)))
            if isinstance(obj, QMenu):
                for action in obj.actions():
                    if action.isSeparator():
                        continue
                    source = action.property("_sf_i18n_text")
                    if source is None:
                        source = _source_text(action.text()); action.setProperty("_sf_i18n_text", source)
                    else:
                        source = _source_text(str(source)); action.setProperty("_sf_i18n_text", source)
                    action.setText(tr(str(source)))


_runtime: RuntimeTranslator | None = None


def install_translator(app: QApplication) -> RuntimeTranslator:
    global _runtime
    if _runtime is None:
        _runtime = RuntimeTranslator(app)
        app.installEventFilter(_runtime)
    return _runtime


def set_app_language(language: str) -> None:
    global _language, _catalog
    _language = _normalise(language)
    _catalog = _load_catalog(_language)
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"language": _language}, ensure_ascii=False, indent=2), encoding="utf-8")
    app = QApplication.instance()
    if app is not None and _runtime is not None:
        for widget in app.topLevelWidgets():
            _runtime.translate_tree(widget)
        _runtime.language_changed.emit(_language)
