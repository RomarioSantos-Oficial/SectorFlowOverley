# Temas visuais do SectorFlow

Todos os widgets leem as mesmas cores oficiais de um catálogo central
(`src/config/themes.json`, carregado e validado por `src/ui/theme.py`).
O usuário escolhe o tema que preferir; o **Alto contraste é o tema
principal (padrão)** e os demais são alternativas.

## Temas disponíveis

| Tema | Fundo | Painel | Borda | Texto | Destaque | Sucesso | Alerta | Perigo |
|---|---|---|---|---|---|---|---|---|
| **Alto contraste** (padrão) | `#000000` | `#1A1A1A` | `#FFFFFF` | `#FFFFFF` | `#FFD21F` | `#00FF88` | `#FFD21F` | `#FF3B45` |
| SectorFlow Dark | `#090D12` | `#12171D` | `#26303A` | `#F4F6F8` | `#8B4DFF` | `#55D98A` | `#FFC400` | `#FF5E6B` |
| Broadcast | `#0A101C` | `#16233A` | `#2A3D5E` | `#FFFFFF` | `#00C2FF` | `#2EE6A8` | `#FFD21F` | `#FF5E6B` |
| Minimalista | `#0C0C0E` | `#1C1C20` | `#2E2E34` | `#F5F5F5` | `#FFFFFF` | `#7BE495` | `#FFD479` | `#FF5E6B` |

Tokens completos de cada tema (incluindo texto secundário `muted` e as
cores das classes Hypercar, LMP2 e GT3): `src/config/themes.json`.
Todos os temas usam a mesma fonte padrão (**Segoe UI**, presente em todo
Windows), o mesmo raio de canto (12) e a mesma escala de espaçamento
(4/8/12/16/24).

## Como trocar de tema

No menu principal, barra superior, seletor **Tema:** ao lado do seletor de
idioma. A troca é imediata nos widgets do perfil ativo e a escolha fica
salva na configuração do usuário (`theme` em `widgets.json`, na pasta de
configuração pessoal). Instalações novas já nascem no Alto contraste;
quem já usa o programa mantém o visual atual até escolher um tema no
seletor — nada muda sozinho na atualização.

## Personalização x tema

A personalização do usuário sempre vence o tema:

- Ao aplicar um tema, só são recoloridas as chaves genéricas conhecidas
  (fundo, painel, borda, texto, texto secundário, destaque, sucesso,
  alerta, perigo e cores das classes Hypercar/LMP2/GT3), além da fonte.
- Se o usuário alterou uma cor manualmente depois da última aplicação de
  tema, essa cor é preservada nas trocas seguintes. O programa guarda a
  linha de base do último tema aplicado (`theme_baseline` na configuração)
  justamente para distinguir "cor do tema" de "cor escolhida pelo usuário".
- Cores semânticas específicas de cada widget **não** são alteradas por
  nenhum tema: bandeiras (amarela/azul/verde/vermelha), o roxo da volta
  mais rápida, compostos e
  temperaturas de pneu e freio, badges, cores do mapa e dos veículos,
  fundo de destaque da linha do piloto, linhas de pit/bandeira amarela,
  classes sem token no tema (LMP3, LMGT4, INV) etc. Elas têm significado
  próprio e continuam iguais em todos os temas.
- Restaurar um widget ao padrão volta às cores do tema padrão
  (Alto contraste), que é como os arquivos de padrão do repositório
  (`src/config/widgets.json` e `src/config/*_defaults.json`) estão
  alinhados.

## Limitações conhecidas

- A troca de tema se aplica ao **perfil ativo**. Outros perfis mantêm as
  cores salvas neles até o usuário trocar de tema com aquele perfil ativo.
- O raio de canto segue o tema (12) somente onde o valor ainda é o
  padrão/linha de base; raios alterados manualmente são preservados,
  como qualquer outra personalização.
- A fonte é a Segoe UI do próprio Windows; nenhuma fonte externa é
  baixada ou empacotada nesta fase.

## Base de estilo dos widgets

`src/widget/base/style.py` é a base visual compartilhada da fase visual
dos widgets: uniformiza **moldura, tipografia, espaçamento e hierarquia**
sem tocar em dados nem em cores semânticas. Os próximos grupos devem
consumir esta base em vez de redesenhar cada widget do zero.

- **Tokens**: `resolve_tokens(config)` devolve um `WidgetTokens`
  (background, panel, border, text, muted, accent, success, warning,
  danger, cores de classe, fonte, raio e espaçamento). A cor já presente
  na config do widget vence — inclusive aliases genéricos conhecidos
  (`row_background` → panel, `header_line` → accent etc.), que é como a
  base reconhece o tema já aplicado, já que a config do widget não guarda
  o id do tema. Sem a chave, cai no tema de referência
  (`theme_id`/`config["theme"]`) ou no padrão (Alto contraste).
- **Cores semânticas são preservadas**: temperatura de pneu/freio/pista,
  delta verde/vermelho de ganho/perda, setores, bandeiras, desgaste,
  combustível/energia e as cores de classe configuradas
  (`class_colors`, que vencem o token) continuam exatamente como cada
  widget já desenha. A faixa success → warning → danger de `draw_meter`
  só deve ser usada onde essa já era a semântica; para cor própria, passe
  `fill_color`.
- **Tipografia**: papéis `header_title` (caixa alta com letter-spacing),
  `value` (valor grande), `label`, `secondary` e `numeric`, via
  `font_spec` (puro) e `header_font`/`value_font`/`label_font`/
  `secondary_font`/`numeric_font` (Qt). Números usam algarismos
  tabulares (`tnum`) de forma defensiva — `apply_tabular_numbers(font)`
  também serve para fontes próprias do widget. Widgets com fonte/tamanho
  configuráveis mantêm a config e só recebem os ajustes.
- **Desenho**: `draw_panel` (painel arredondado com borda do token),
  `draw_header` (faixa panel + título + linha de destaque), `draw_meter`,
  `draw_class_badge` (Hypercar/LMP2/GT3; classe sem token usa o neutro
  `muted`, salvo cor semântica configurada), `draw_class_stripe` (faixa
  lateral padronizada) e `pixmap_contain_rect`/`fit_pixmap_rect` (logo
  sem distorção nem corte). Constantes `SPACING_XS..XL` (4/8/12/16/24),
  `PANEL_RADIUS` (12), `PANEL_PADDING`, `CLASS_STRIPE_WIDTH` e
  `BADGE_RADIUS` alinham padding/raio/espaçamento aos tokens.
- **Editores**: `apply_editor_style(dialog, config)` aplica a mesma
  linguagem do menu principal com stylesheet gerada dos tokens
  (`editor_stylesheet`), altura mínima confortável dos controles,
  formulários com espaçamento uniforme e rolagem sem corte em janela
  pequena. `section_label(texto)` cria o rótulo de seção padrão. Combine
  com `editor_layout.build_editor_tabs`/`add_editor_tab` (abas roláveis).
  Não mude chaves nem semântica dos controles ao adotar a base.
- **Legibilidade sobre qualquer fundo**: painel **ligado** nunca fica
  abaixo de `MIN_PANEL_OPACITY` (0,88) — `legible_panel_opacity` /
  `opaque_enough` aplicam o piso sem trocar o matiz; painel desligado
  explicitamente pelo usuário continua desligado. Texto que pode cair
  fora do painel (ou com o fundo desligado) usa `draw_text_legible`,
  que desenha contorno/sombra na cor oposta ao texto
  (`outline_color_for`/`text_outline_offsets`) antes do texto, para não
  sumir sobre asfalto claro/arquibancada. `contrast_ratio` mede o
  contraste WCAG entre duas cores para decidir halos/bordas.
- **Testes**: a parte pura (tokens/fallback, faixa de alerta, classe,
  tipografia/escala, geometria) não importa QtGui — o import de PySide6 é
  defensivo — e é coberta por `src/tools/test_widget_style.py`.

Grupo 1 (Standings/Relative e seus editores) já usa a base: painel
arredondado com borda e recorte no raio, faixas de classe/piloto
padronizadas, números tabulares alinhados à direita, pills (badge,
número, pit, delta, status) arredondadas e editores na linguagem do menu.

Grupo 2 (Delta, Lap Timer, Driver Panel, Fuel Time e seus editores) usa a
base com o piso de opacidade e o contorno de texto: seções do Delta
(inclusive setores) ligadas não lavam sobre fundo claro, a linha central
da barra contrasta com o trilho, valores de RPM/marcha/velocidade/pedais
e tempos usam algarismos tabulares com contorno, o aro do volante ganha
halo quando quase some no painel e os editores seguem a linguagem do
menu. Cores semânticas (ganho/perda, setores, RPM, pedais, combustível)
não mudaram.

Grupo 3 (Tyres, Battery, Damage, Weather, seus editores e o anúncio de
volta mais rápida do Delta) fecha a legibilidade dos widgets de dados:

- **Weather** (bug real: fundo transparente, ícones amarelos e números
  brancos sumindo sobre asfalto claro/arquibancada): os blocos agora têm
  painel com piso de opacidade por padrão (`show_background`, chave nova
  ligada; desligar explicitamente é respeitado e os rótulos ganham
  pílula escura), cartões de previsão com painel/borda, ícones vetoriais
  em tamanho consistente com halo (`icon_pixmap(..., halo=True)`), os
  indicadores de chuva/pista molhada usam o ícone vetorial no padrão
  (imagem própria configurada continua valendo) e temperaturas/minutos
  usam algarismos tabulares. `rgba_css` na base gera o fundo com alfa
  para stylesheet Qt.
- **Tyres**: cores térmicas de pneu/freio e de desgaste intactas; o texto
  sobre o bloco térmico usa a cor mais legível sobre aquela cor (preto no
  amarelo quente, branco nas demais), desgaste/composto/aviso ganham
  pílula escura com o fundo desligado, cartões com piso de opacidade,
  raio do token e números tabulares.
- **Battery/Damage**: medidores uniformes com trilho com piso de
  opacidade, halo/contorno escuro nas silhuetas e nas linhas centrais,
  faixas de alerta como já eram, integridade do Damage com medidor da
  base e texto com contorno, raio do token e números tabulares.
- **Volta mais rápida**: faixa horizontal roxa opaca (cor semântica
  clássica `#6036AE`, contraste ~8:1 com o texto branco), logo da
  montadora à esquerda em chip branco sem distorção (fallback de
  iniciais), nome do piloto e tempo grandes, posição/classe secundários.
  `fastest`/`fastest_panel` saíram da recoloração de tema (são cor
  semântica, como bandeiras); config antiga com o accent do tema na
  chave volta ao roxo no desenho, personalização explícita vence.
  Lógica, tempo de exibição, fade e chaves `fastest_lap_*` não mudaram.
