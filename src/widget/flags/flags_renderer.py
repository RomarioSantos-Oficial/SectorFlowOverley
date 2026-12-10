"""Renderizador antigo do Flags — substituído, mantido só como registro.

O desenho atual do widget de bandeiras vive em ``flags_widget.py``
(cartões amarelo/azul/verde + radar de carros identificados) e a
detecção em ``flags_logic.py``. Este módulo era uma implementação
paralela que importava ``FlagState``/``FlagTarget`` de
``flags_models`` — nomes que não existem mais, ou seja, o arquivo nem
importava. Removido o código morto para não confundir manutenção
futura; nenhum outro módulo o importava.
"""

from __future__ import annotations

__all__: list[str] = []
