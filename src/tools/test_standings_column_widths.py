"""Testes puros das larguras manuais do Standings/Relative (sem Qt).

Regressão do bug relatado: no editor, Bandeira 46,50px, Badge 76px,
Nome do piloto 152px, Marca 78px e Pneus 72px não eram respeitados —
alterar a largura só mudava o espaço entre o nome e o restante, porque
o painel tinha largura própria e a diferença era despejada na coluna
do nome. Agora a largura gravada é a largura real da célula vezes a
escala do widget, as automáticas acompanham o texto medido e o painel
acompanha a soma das colunas.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_layout = _load(
    "standings_layout_widths", "src/widget/standings/standings_layout.py"
)
allocate_column_widths = _layout.allocate_column_widths
column_specs = _layout.column_specs
preferred_content_width = _layout.preferred_content_width
preferred_panel_width = _layout.preferred_panel_width
resize_scale = _layout.resize_scale
scaled_dimension = _layout.scaled_dimension

# Mesma ordem/padrões da base do widget (nome 180 = padrão do editor).
BASE_COLUMNS = (
    ("position", 46.0),
    ("change", 60.0),
    ("flag", 62.5),
    ("badge", 60.0),
    ("driver", 180.0),
    ("pit", 124.0),
    ("brand", 72.0),
    ("number", 58.0),
    ("laps", 70.0),
    ("best", 140.0),
    ("last", 140.0),
    ("gap", 100.0),
    ("tyre", 76.0),
    ("energy", 105.0),
)
FLEXIBLE = {"driver", "flag", "tyre", "badge", "brand", "pit"}
FLEXIBLE_MINIMUMS = {
    "driver": 72.0, "flag": 24.0, "tyre": 24.0, "badge": 24.0,
    "brand": 24.0, "pit": 72.0,
}
# Larguras automáticas medidas do texto/altura da linha (exemplo).
MEASURED = {
    "position": 44.0, "change": 58.0, "number": 52.0,
    "laps": 48.0, "best": 118.0, "last": 118.0, "gap": 96.0,
    "energy": 92.0,
}
# Valores do screenshot da Joana.
JOANA_WIDTHS = {
    "flag": 46.5, "badge": 76.0, "driver": 152.0, "brand": 78.0,
    "tyre": 72.0, "pit": 140.0,
}


def _specs(configured):
    return column_specs(
        BASE_COLUMNS,
        configured,
        MEASURED,
        flexible_columns=FLEXIBLE,
        flexible_minimums=FLEXIBLE_MINIMUMS,
    )


def _drawn(configured, scale=1.0, usable=None):
    """Células desenhadas: specs na escala, painel = soma das colunas."""
    specs = _specs(configured)
    scaled = [
        (key, width * scale, minimum * scale, manual)
        for key, width, minimum, manual in specs
    ]
    if usable is None:
        usable = preferred_content_width(specs) * scale
    widths, factor = allocate_column_widths(scaled, usable)
    return dict(zip((key for key, *_ in specs), widths)), factor, usable


class ManualColumnWidthTests(unittest.TestCase):
    def test_editor_value_is_drawn_cell_width_at_any_scale(self) -> None:
        for scale in (0.5, 1.0, 2.0):
            drawn, factor, usable = _drawn(JOANA_WIDTHS, scale=scale)
            self.assertEqual(factor, 1.0)
            for key, configured in JOANA_WIDTHS.items():
                self.assertAlmostEqual(
                    drawn[key], configured * scale, msg=f"{key}@{scale}"
                )
            # Automáticas na largura medida e a soma fecha no painel.
            for key, measured in MEASURED.items():
                self.assertAlmostEqual(drawn[key], measured * scale, key)
            self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_changing_driver_width_changes_only_driver_cell(self) -> None:
        before, _, _ = _drawn(JOANA_WIDTHS)
        wider = dict(JOANA_WIDTHS, driver=220.0)
        after, _, usable = _drawn(wider)
        self.assertAlmostEqual(after["driver"], 220.0)
        for key in before:
            if key != "driver":
                self.assertAlmostEqual(after[key], before[key], key)
        self.assertAlmostEqual(sum(after.values()), usable)

    def test_manual_driver_never_absorbs_panel_surplus(self) -> None:
        # Painel arrastado mais largo que a soma: o nome manual fica
        # exato (antes ele absorvia tudo e a largura configurada não
        # aparecia na célula); a sobra vai para as automáticas.
        specs = _specs(JOANA_WIDTHS)
        usable = preferred_content_width(specs) + 200.0
        drawn, factor, _ = _drawn(JOANA_WIDTHS, usable=usable)
        self.assertEqual(factor, 1.0)
        for key, configured in JOANA_WIDTHS.items():
            self.assertAlmostEqual(drawn[key], configured, key)
        self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_without_manual_widths_surplus_still_goes_to_name(self) -> None:
        specs = _specs({})
        usable = preferred_content_width(specs) + 80.0
        drawn, _, _ = _drawn({}, usable=usable)
        self.assertAlmostEqual(drawn["driver"], 180.0 + 80.0)
        self.assertAlmostEqual(drawn["flag"], 62.5)
        self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_name_truncates_before_numbers_when_panel_is_narrow(self) -> None:
        specs = _specs(JOANA_WIDTHS)
        usable = preferred_content_width(specs) - 40.0
        drawn, factor, _ = _drawn(JOANA_WIDTHS, usable=usable)
        self.assertEqual(factor, 1.0)
        # Só o nome cede (trunca com reticências no desenho).
        self.assertAlmostEqual(drawn["driver"], 152.0 - 40.0)
        for key in ("flag", "badge", "brand", "tyre"):
            self.assertAlmostEqual(drawn[key], JOANA_WIDTHS[key], key)
        for key, measured in MEASURED.items():
            self.assertAlmostEqual(drawn[key], measured, key)
        self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_images_shrink_after_name_minimum_numbers_intact(self) -> None:
        specs = _specs(JOANA_WIDTHS)
        # Nome já no mínimo (72) e ainda faltam 30px: saem das imagens.
        usable = preferred_content_width(specs) - (152.0 - 72.0) - 30.0
        drawn, factor, _ = _drawn(JOANA_WIDTHS, usable=usable)
        self.assertEqual(factor, 1.0)
        self.assertAlmostEqual(drawn["driver"], 72.0)
        self.assertLess(drawn["flag"], JOANA_WIDTHS["flag"])
        for key, measured in MEASURED.items():
            self.assertAlmostEqual(drawn[key], measured, key)
        self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_panel_width_is_column_sum_at_any_scale(self) -> None:
        specs = _specs(JOANA_WIDTHS)
        for scale in (0.5, 1.0, 2.0):
            margin = 6.0 * scale
            reserve = 90.0 * scale
            panel = preferred_panel_width(
                specs, scale=scale, margin=margin, reserve=reserve
            )
            # Conteúdo útil do painel (sem margens/reserva/borda) é a
            # soma das colunas: desenhar nele respeita cada manual.
            usable = panel - 2.0 * margin - reserve - 2.0
            drawn, factor, _ = _drawn(JOANA_WIDTHS, scale=scale, usable=usable)
            self.assertEqual(factor, 1.0)
            for key, configured in JOANA_WIDTHS.items():
                self.assertAlmostEqual(
                    drawn[key], configured * scale, delta=1.0,
                    msg=f"{key}@{scale}",
                )
            self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_specs_mark_only_configured_flexible_as_manual(self) -> None:
        specs = dict(
            (key, (width, minimum, manual))
            for key, width, minimum, manual in _specs(
                dict(JOANA_WIDTHS, best=999.0)
            )
        )
        for key, configured in JOANA_WIDTHS.items():
            self.assertEqual(specs[key][0], configured, key)
            self.assertTrue(specs[key][2], key)
        # Numérica ignora valor gravado: acompanha o texto medido.
        self.assertEqual(specs["best"][0], MEASURED["best"])
        self.assertFalse(specs["best"][2])
        # Sem valor gravado, flexível usa o padrão e não é manual.
        default_specs = dict(
            (key, (width, manual))
            for key, width, _minimum, manual in _specs({})
        )
        self.assertEqual(default_specs["driver"], (180.0, False))
        self.assertEqual(default_specs["flag"], (62.5, False))

    def test_saved_values_from_old_config_are_pixels(self) -> None:
        # Compatibilidade: valores já gravados valem como px da coluna
        # na escala do widget, sem conversão.
        drawn, _, _ = _drawn({"driver": 152.0}, scale=1.0)
        self.assertAlmostEqual(drawn["driver"], 152.0)
        drawn, _, _ = _drawn({"driver": 152.0}, scale=2.0)
        self.assertAlmostEqual(drawn["driver"], 304.0)


class ResizeScaleTests(unittest.TestCase):
    """Arrastar o widget escala fonte/linhas/colunas junto."""

    REFERENCE = 1200.0  # soma das colunas na escala interna 1.0

    def test_factor_is_target_over_reference(self) -> None:
        factor, effective = resize_scale(1800.0, self.REFERENCE)
        self.assertAlmostEqual(factor, 1.5)
        self.assertAlmostEqual(effective, 1.5)
        factor, effective = resize_scale(600.0, self.REFERENCE)
        self.assertAlmostEqual(factor, 0.5)
        self.assertAlmostEqual(effective, 0.5)
        factor, effective = resize_scale(self.REFERENCE, self.REFERENCE)
        self.assertEqual((factor, effective), (1.0, 1.0))

    def test_internal_scale_multiplies_factor(self) -> None:
        # Referência já inclui a escala interna: arrastar para o
        # dobro dela dobra o conteúdo sobre a escala do editor.
        factor, effective = resize_scale(
            2400.0, self.REFERENCE, internal_scale=1.2
        )
        # 1.2 * 2.0 estouraria o teto: escala efetiva para em 2.25 e
        # o fator guardado acompanha (2.25 / 1.2).
        self.assertAlmostEqual(effective, 2.25)
        self.assertAlmostEqual(factor, 2.25 / 1.2)

    def test_scale_limits_clamp_factor_and_effective(self) -> None:
        factor, effective = resize_scale(
            100.0, self.REFERENCE,
            minimum_scale=0.22, maximum_scale=2.25,
        )
        self.assertAlmostEqual(effective, 0.22)
        self.assertAlmostEqual(factor, 0.22)
        factor, effective = resize_scale(
            9000.0, self.REFERENCE,
            minimum_scale=0.22, maximum_scale=2.25,
        )
        self.assertAlmostEqual(effective, 2.25)
        self.assertAlmostEqual(factor, 2.25)

    def test_invalid_reference_keeps_internal_scale(self) -> None:
        for target, reference in ((0.0, self.REFERENCE), (900.0, 0.0)):
            factor, effective = resize_scale(
                target, reference, internal_scale=1.1
            )
            self.assertAlmostEqual(factor, 1.0)
            self.assertAlmostEqual(effective, 1.1)

    def test_font_row_and_manual_column_scale_together(self) -> None:
        _factor, effective = resize_scale(1800.0, self.REFERENCE)
        # Fonte 25, linha 50 e nome manual 152px da referência.
        self.assertAlmostEqual(scaled_dimension(25.0, effective), 37.5)
        self.assertAlmostEqual(scaled_dimension(50.0, effective), 75.0)
        drawn, _f, usable = _drawn(JOANA_WIDTHS, scale=effective)
        for key, configured in JOANA_WIDTHS.items():
            self.assertAlmostEqual(drawn[key], configured * 1.5, key)
        self.assertAlmostEqual(sum(drawn.values()), usable)

    def test_dragged_panel_width_matches_scaled_column_sum(self) -> None:
        # Painel arrastado para 1,5x a referência: a soma das colunas
        # na escala efetiva fecha na largura arrastada (sem sobra
        # despejada no nome nem dado cortado).
        specs = _specs(JOANA_WIDTHS)
        reference = preferred_panel_width(specs, scale=1.0, margin=6.0)
        target = reference * 1.5
        _factor, effective = resize_scale(target, reference)
        panel = preferred_panel_width(
            specs, scale=effective, margin=6.0 * effective
        )
        self.assertAlmostEqual(panel, target, delta=2.0)


if __name__ == "__main__":
    unittest.main()
