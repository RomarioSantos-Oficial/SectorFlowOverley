# Plano de melhorias do SectorFlow

Objetivo: transformar o SectorFlow num overlay profissional sem quebrar o que
já funciona. As fases são executadas **uma de cada vez**, e cada fase só é
considerada concluída quando os critérios de aceite dela forem atendidos.

## Regra de não-regressão (vale para todas as fases)

1. Antes de mexer, registrar a linha de base: `python -m compileall src run.py`
   e o resultado dos testes executáveis sem o LMU aberto.
2. Mudanças pequenas e separadas; nada de reescrever módulos inteiros de uma vez.
3. Depois de cada mudança, rodar a mesma linha de base: **nenhuma falha nova**
   é aceitável. Se surgir, a mudança causadora é revertida.
4. Nenhuma fase muda o formato das configurações do usuário sem migração
   automática e backup.
5. O comportamento em pista (widgets, telemetria, instalador) só muda quando a
   fase prevê isso explicitamente, e com teste no LMU antes de publicar.

## Fase 1 — Limpeza segura (sem mudar comportamento)

- Corrigir referências quebradas na documentação.
- `requirements.txt` em UTF-8 só com dependências de execução;
  `requirements-build.txt` com as de build (PyInstaller, Pillow etc.).
- `LICENSE` (GPL-3.0) e `NOTICE.md` com os avisos de marca e créditos.
- CI no GitHub Actions (Windows): compileall + testes unitários puros.
- `.gitignore` revisado.

**Aceite:** linha de base idêntica antes/depois; nenhum arquivo `.py` de
comportamento alterado; CI verde.

**Pendências anotadas para a fase seguinte (deleções/movimentações):**
scripts descartáveis `fix_*`/`install_*`/`apply_*` em `src/tools`, arquivos de
patch manuais em `src/ui`, bandeiras duplicadas fora de `data/flags` e testes
misturados com ferramentas. Nada disso é apagado sem confirmar que não é
referenciado pelo build nem pelo programa.

## Fase visual — Temas uniformes (concluída localmente)

- Catálogo central de temas (`src/config/themes.json` + `src/ui/theme.py`):
  Alto contraste como tema principal/padrão; SectorFlow Dark, Broadcast e
  Minimalista como alternativas escolhíveis pelo usuário no menu principal.
- Tokens únicos de cor (fundo, painel, borda, texto, destaque, sucesso,
  alerta, perigo, classes Hypercar/LMP2/GT3), fonte única (Segoe UI),
  raio de canto e escala de espaçamento comuns.
- Padrões do repositório alinhados ao Alto contraste; personalizações do
  usuário preservadas nas trocas de tema; cores semânticas de cada widget
  (bandeiras, pneus, freios, badges, mapa) intactas. Ver `docs/THEMES.md`.

**Aceite:** linha de base idêntica antes/depois mais os testes puros de tema
(`src/tools/test_theme.py`) no CI; troca de tema testada no LMU antes de
publicar.

## Fase visual dos widgets — Grupos 1 a 4 (concluída, conferência no Windows pendente)

- Base de estilo compartilhada (`src/widget/base/style.py`): tokens,
  tipografia tabular, painel/cabeçalho/medidor/badge, piso de
  opacidade 0,88 e contorno de texto para legibilidade sobre qualquer
  fundo; cores semânticas preservadas em todos os grupos.
- Grupo 1: Standings/Relative e editores. Grupo 2: Delta com
  cabeçalho em blocos (AIR/TRACK/TIME LEFT/SESSION destacado/DAY
  TIME/STATE/PEN), Lap Timer, Driver Panel, Fuel Time. Grupo 3:
  Weather legível (pano de fundo ligado por padrão), Tyres, Battery,
  Damage. Grupo 4: Radar, Map, Flags e URL/OBS na base; standings
  maior por padrão e sem nenhum dado cortado (largura mínima pelo
  conteúdo, nome trunca antes dos números, cabeçalhos de classe sem
  sobreposição); melhor setor/volta sem fundo colorido, na cor das
  letras, na mesma linha com prioridade do setor; ganho/perda do
  delta opcional (`show_gain_loss`, ligado por padrão); Weather com
  as imagens de `images/tempo`. Ver `docs/THEMES.md`.
- Testes puros da fase em `src/tools/test_widget_style.py`,
  `test_delta_header.py`, `test_visual_group3.py` e
  `test_visual_group4.py`.
- Pendente: conferência visual no Windows/LMU de todos os grupos
  (fundo claro, resoluções/escalas do Windows, OBS/celular na página
  URL) antes de publicar.

## Fase 2 — Distribuição profissional

- Assinatura digital do instalador e do executável (fim do aviso do SmartScreen).
- Atualização automática dentro do programa, com canal estável/beta e
  changelog exibido ao usuário.
- Releases oficiais com hash SHA256 publicado; pacote no winget.
- Relatório de erro opcional e botão "exportar diagnóstico" (logs +
  configuração num zip, sem dados pessoais).
- Logs estruturados com rotação e modo seguro de inicialização.

**Aceite:** instalar e atualizar numa máquina limpa sem avisos do Windows;
atualização preserva layout e configurações; rollback possível.

## Fase 3 — Experiência de uso

- Assistente de primeira abertura (detectar LMU, sugerir layout, ensinar o
  modo edição).
- Presets de layout (treino, corrida, streamer, triple screen) e perfis que
  trocam por carro/pista/sessão, com importar/exportar para compartilhar.
- Atalhos globais (teclado/volante): mostrar/esconder, modo edição, ocultar
  no pit.
- Modo demonstração com telemetria falsa para montar o layout sem abrir o jogo.
- Guias de alinhamento, desfazer/refazer no modo edição, temas prontos e
  paleta acessível para daltonismo.

**Aceite:** usuário novo configura o overlay em menos de 5 minutos sem ler o
README; perfis antigos continuam abrindo.

## Fase 4 — Performance medida

- Tela de diagnóstico: Hz da telemetria, ms de renderização por widget, CPU.
- Orçamento de FPS configurável (30/60/120) e modo leve para PC fraco.
- Repintar só o que mudou (dirty regions) nos widgets mais pesados.
- Enxugar o pacote (assets duplicados) e medir tempo de abertura.

**Aceite:** números publicados no diagnóstico; nenhuma perda mensurável de FPS
do jogo com o layout padrão em PC de referência.

## Fase 5 — Funções novas

- Calculadora de estratégia de pit (combustível, energia virtual, desgaste de
  pneu projetado, volta ideal de parada).
- Spotter por voz (carros ao lado, bandeiras, penalidades).
- Gráfico de inputs, contador de track limits, estimativa de reparo de danos.
- VR (OpenXR) e dashboard em segunda tela/tablet a partir do servidor URL.
- Camada de telemetria aberta a outros simuladores e SDK de widgets.

**Aceite:** cada função atrás de opção desligada por padrão na estreia, com
teste em sessão real antes de virar padrão.

## Fora de escopo até decisão expressa

- Renomear o projeto/repositório e remover o selo "ALFA" (só no lançamento 1.0).
- Qualquer mudança de licença ou de regra de marca.

## Fase A — Correção de erros e fontes de dados (concluída)

- Causa raiz da falha de `test_lap_archive.py`: `_save_scope_if_better`
  gravava `pending_upload=0` fixo, ignorando o registro importado; agora
  respeita `pending_upload`/`upload_after` do registro.
- `test_lap_archive_backend.py` é opcional: sem `fastapi`/módulo `backend`
  (fora deste repositório) o teste é ignorado com mensagem clara.
- `build/build_all.ps1` aponta `requirements-build.txt`.
- Fontes de dados auditadas (shared memory, REST com timeout/backoff/
  circuit breaker, websocket com timeout, penalty log): worker de sessão
  agora registra em log apenas mudanças de estado de erro/reconexão.
- README: clone a partir do repositório principal
  `RomarioSantos-Oficial/SectorFlowOverley`.

## Fase B — Layout profissional e imagens do jogo (concluída)

- Menu principal nos tokens do Alto contraste: fundo preto, painéis
  `#1A1A1A`, bordas brancas, destaque amarelo, fonte Segoe UI, logo no
  cabeçalho e widgets agrupados por categoria (Corrida, Carro, Estratégia,
  Sistema).
- Ícones vetoriais uniformes desenhados em código (`src/ui/icons.py`):
  sol, nublado, chuva, noite, noite nublada, gotas, pista molhada, pista,
  cronômetro, piloto, relógio e bandeira. O widget de clima usa o conjunto
  novo; os PNGs antigos seguem como alternativa.
- Logos de carro auditadas contra o catálogo de veículos do LMU: todas as
  marcas têm logo, exceto Michelin (carro de segurança), que usa o selo
  tipográfico de iniciais (`initials_pixmap`). Alias `mercedes-amg`
  adicionado ao catálogo de logos.
- Pendente: conferência visual no Windows/LMU (menu e ícones de clima).

## Fase C — Distribuição (concluída, exceto certificado)

- Versão centralizada em `src/version.py`; `CHANGELOG.md` criado.
- Verificador de atualização (`src/ui/update_check.py`): consulta a release
  mais recente do repositório principal, falha silenciosa offline, só avisa
  no menu com link — nunca baixa nem instala sozinho. Testes puros em
  `src/tools/test_update_check.py`.
- `docs/RELEASE.md` com o processo completo; workflow de release pronto em
  `.github/workflows/release.yml` aguardando criação pela interface web
  (o aplicativo de integração não tem permissão de workflows).
- Assinatura digital depende de certificado do titular (documentado).

## Fase D — Experiência de uso (concluída)

- Presets de layout (Treino, Corrida, Streamer, Minimalista) no menu:
  ligam/desligam widgets e trocam o tema sem apagar personalizações.
- Atalhos globais no Windows via RegisterHotKey (Ctrl+Shift+E modo edição,
  Ctrl+Shift+H mostrar/esconder menu), silenciosos fora do Windows e
  configuráveis em `src/ui/hotkeys.py`.
- Modo demonstração: telemetria falsa determinística marcada como DEMO
  para montar o layout sem o LMU.
- Boas-vindas na primeira abertura, sem bloquear o uso.
- Pendente: conferência visual/interativa no Windows.

## Fase E — Performance medida (concluída)

- Diagnóstico no rodapé do menu: Hz da telemetria, quadros contados e
  widget mais pesado (`src/ui/performance.py`).
- Orçamento de FPS configurável (30/60/120) aplicado aos intervalos de
  atualização; modo leve reduz à metade a frequência dos widgets caros
  (standings, mapa, relative, delta).
- Testes puros em `src/tools/test_performance.py`.

## Fase F — Funções novas (concluída, lógica + exibição mínima)

- Calculadora de estratégia de pit (`src/widget/strategy.py`): combustível,
  energia e pneus projetados, fator limitante, voltas até o pit e paradas
  necessárias; exibida no widget Fuel Time (linhas PIT EM / PARADAS).
- Spotter (`src/widget/spotter.py`): regras puras de tráfego, bandeiras,
  classe rápida atrás e combustível crítico, com voz TTS do Windows atrás
  de opção desligada por padrão.
- Gráfico de inputs (`src/widget/input_trace.py`): buffer de
  acelerador/freio/embreagem/volante a partir da telemetria existente,
  com métrica de sobreposição de pedais; desenho do widget fica para a
  conferência visual no Windows.

## Correção — Delta contra a melhor volta de referência

- Ganho/perda calculado por distância na pista contra o traço da
  melhor volta válida naquela pista/carro/categoria (conceito do
  TinyPedal), com traço normalizado (origem na linha, escala no tempo
  oficial) e interpolação na mesma posição.
- Com a comparação pessoal ligada, o delta do jogo (mDeltaBest) não
  entra mais como reserva: sem referência válida, o widget mostra
  "--.---". Volta com pit/garagem não vira referência; categoria é
  canonizada (IC, P2E) e layout diferente da mesma pista não mistura.
- Testes em `src/tools/test_delta_reference.py`.
