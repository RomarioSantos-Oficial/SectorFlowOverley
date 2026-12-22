# Histórico de versões do SectorFlow

## 1.4

Atualização com tudo que foi feito em 22/12/2026:

- Perfis automáticos: preset unido ao perfil, presets próprios e
  regra automática por carro/pista.
- Relatório pós-corrida em aba própria, antes de Voltas.
- Voltas: botão Excluir ao lado de cada volta, sem rolar até o fim.
- Compartilhamento separado por widget: rede (celular/outro PC, até
  30 quadros) e local OBS (mesmo PC, até 120), cada chave junto do
  seu link, com botão de informação e separador entre widgets.
- Widget ativado entra automaticamente no menu de compartilhamento.
- Compartilhamento segue a regra de exibição do widget: Battery em
  carro sem bateria não aparece no OBS/celular.
- Telemetria compartilhada não derruba mais o servidor; se cair,
  ele religa sozinho.
- Senha opcional no compartilhamento; links copiados já levam a
  chave. Ajuda da tela sem expor nome da rede nem dados do usuário.
- Proteção da tela na garagem continua ativa assistindo o
  companheiro pelo monitor (endurance).
- Cronômetro de pit dos outros continua contando enquanto você
  está no box/garagem, sem reiniciar ao voltar.
- Posições atuais dos widgets como padrão de primeira instalação.

## 1.3

Versão de profissionalização completa do programa: visual novo, menu
reorganizado, cálculos e bandeiras mais precisos, compartilhamento de
rede para transmissão, programa mais leve e uma grande rodada de
correções. As configurações e o layout de quem já usa o programa são
preservados na atualização.

### Melhorias

**Visual e temas**

- Visual novo e uniforme em todos os widgets e em todos os editores,
  com o Standings como referência de estilo.
- Temas para escolher no menu: Alto contraste (padrão), SectorFlow
  Dark, Broadcast e Minimalista. Trocar o tema repinta menu, editores
  e widgets na hora, inclusive com editor aberto e com configuração
  antiga salva, sem apagar o layout.
- Ícones vetoriais uniformes, botões de cor nos editores preenchidos
  com a cor atual e interruptores animados (verde ligado, amarelo
  desligado) em todo o programa.
- Cores com significado preservadas: bandeiras, pneus, freios,
  temperaturas, ganho/perda de tempo, setores e categorias.

**Menu inicial**

- Menu reorganizado e responsivo, sem cortar em tela cheia nem com
  escala de tela maior: cabeçalho e rodapé fixos, só o meio rola.
- Overlays da Corrida em grade de 4 por fileira, abas no padrão do
  modo de edição e grupos Perfil, Aparência, Execução e Desempenho.
- Presets Treino, Corrida, Streamer e Minimalista, modo demonstração
  identificado e boas-vindas na primeira abertura.
- Aviso de atualização no rodapé: ao abrir o programa, ele verifica
  as versões novas no GitHub e no Overtake e mostra o aviso em verde
  quando há versão nova. O modo de edição agora é a tecla F11.

**Standings e Relative**

- Larguras de coluna do editor são as larguras reais na tela; arrastar
  a borda redimensiona letras e informações proporcionalmente, sem
  cortar dados. Nome do piloto à esquerda, todo o resto centralizado.
- Legenda das colunas na linha da categoria, a partir de BEST,
  alinhada com os dados de cada coluna.
- Célula do nome da categoria com fundo na cor da categoria e letras
  brancas em todas as categorias.
- Animação de troca de posição: o bloco da posição muda de cor por
  alguns segundos ao ganhar ou perder posição (configurável).
- Aba Pit própria no editor: largura e fonte da célula de pit,
  mostrar a volta da parada alternando com o tempo do pit em corrida
  (tempos e durações configuráveis) e perda prevista no pit.
- Coluna de badges some sozinha em sessão sem acesso às badges e
  volta quando a sessão fornece.
- Categorias corrigidas: Chevrolet Camaro ZL1 da NASCAR é Innovative
  (IC), LMP2 do ELMS é P2E e LMP2 do WEC é LMP2, em todos os widgets.

**Delta**

- Cabeçalho novo: temperaturas do ar e da pista, tempo restante,
  tipo de sessão em destaque (só o tipo, sem título e sem número),
  hora do dia, estado da pista, split e penalidades, com valores
  maiores e em negrito.
- Cada parte do Delta é opcional e independente no editor:
  cabeçalho, barra de ganho/perda, voltas e setores, histórico e
  anúncio de melhor volta. Dá para deixar só o cabeçalho, só as
  voltas ou só a volta mais rápida, sem espaço vazio.
- Anúncio de volta mais rápida no estilo de transmissão, com logo da
  marca em célula preta e visibilidade configurável (desligado, por
  tempo ou sempre visível).
- Bandeira padrão completa, com o fundo original, quando a bandeira
  do país do piloto não está disponível.

**Mapa, flags e radar**

- Mapa com pista pré-renderizada e carros deslizando suaves, sem
  mini travadinhas, marcador do jogador profissional e criação do
  mapa com progresso.
- Bolinha de cada carro sempre na cor da categoria, igual ao
  Standings, para todos da mesma categoria.
- Número dentro da bolinha azul por 2 voltas ao sair do box
  (configurável), e bolinha amarela no carro causador da bandeira
  amarela, em qualquer distância.
- Flags mais profissional, com setor no cartão e identificação do
  causador igual à do Standings.
- Radar com preenchimento na cor da categoria, anel crítico para
  carro lado a lado e destaque do jogador.

**Telemetria**

- Linhas dos pedais visíveis em 0% e 100%.
- Controle de tração ativo pinta de amarelo, mais grosso, o trecho do
  pedal pressionado no histórico; ABS em laranja na linha do freio.
  Os dois são opcionais no editor e o trecho já desenhado fica
  estável, sem piscar nem mudar de grossura.

**Clima, combustível e voltas**

- Clima legível sobre qualquer fundo, com pano de fundo configurável
  em painel único atrás de todos os blocos; desligado, não fica fundo
  nenhum atrás de ícones e textos.
- Cálculo de voltas pelo líder da categoria do jogador, contando o
  pit previsto; se o líder da categoria estiver uma volta ou mais à
  frente, conta pelo próprio jogador; o líder geral entra na conta
  das voltas possíveis.
- Fuel Time mostra o fator limitante do pit (combustível, energia ou
  pneus), sem mudar os números do cálculo de combustível.
- Estratégia de pit no Fuel Time e regras de spotter (voz desligada
  por padrão).

**Compartilhamento de rede e OBS**

- Compartilhar os widgets na mesma rede para outro computador fazer a
  transmissão no OBS, ou abrir no celular: painel com QR code, status
  grande de servidor ligado/desligado, link com o número atual do PC,
  autoteste do servidor e ajuda guiada para rede privada e firewall.
- Link direto de cada widget, com botão de copiar, e lista de widgets
  compartilhados em ordem alfabética.
- Proteção para streamer: na sessão e na garagem, a tela
  compartilhada mostra só uma imagem (padrão do programa ou a que o
  jogador escolher, centralizada em 60% da tela ou tela cheia),
  escondendo o setup da transmissão. Ao sair da garagem ou pegar o
  carro, os widgets voltam. Tem link direto da tela de proteção,
  status ao vivo no editor e botão de copiar diagnóstico.
- Compartilhamento novo nasce desligado, com aviso de que não há
  senha; quem já usa mantém a configuração.

**Idiomas e editores**

- Traduções completas nos 8 idiomas, inclusive editores e página de
  rede; trocar o idioma reaplica sem reiniciar. O idioma escolhido
  continua sendo o padrão ao abrir.
- Auditoria de todos os editores: cada alteração salva, aplica e
  reabre com o valor salvo; controles que não faziam nada foram
  ligados ou removidos.

**Desempenho e distribuição**

- Otimização de CPU e RAM no programa inteiro, sem tirar nenhuma
  funcionalidade: classificação de categoria cerca de 10 vezes mais
  rápida, widgets parados sem redesenhar, histórico com limite de
  memória, só o idioma atual carregado na abertura e caches com teto.
- Widget desativado não usa processo de atualização; widget isolado
  que cair religa sozinho e os erros vão para um log rotativo.
- Instalador enxuto, cerca de 200 MB menor, com licença incluída e
  links corretos. Testes automáticos a cada mudança no GitHub.

### Alterações

- Alto contraste é o tema principal e padrão; os demais são
  alternativas para o usuário escolher.
- Modo de edição mudou de F12 para F11, com o aviso no canto direito
  do rodapé. O rodapé não mostra mais a telemetria em Hz/quadros.
- Coluna STS e opção de mostrar a fonte dos dados removidas do
  Standings e do Relative.
- Delta não usa mais o delta do arquivo do jogo: a comparação é com a
  sua melhor volta na mesma pista, mesmo carro/categoria e mesma
  posição da pista, pelo método do TinyPedal.
- Bandeira azul só aparece com o sinal oficial do jogo; com ele, o
  radar mostra os carros dando volta dentro de 3 segundos. Na
  bandeira amarela, o radar mostra só o causador entre 2 segundos
  atrás e 10 segundos à frente.
- Pontinhos indicadores do mapa removidos de vez; os significados
  ficam na bolinha amarela da amarela, no número azul ao sair do box,
  no anel do jogador e na coroa do líder.
- Verificação de atualização só ao abrir o programa, sem reverificar
  de tempos em tempos.
- Volta da parada na célula de pit só em corrida; em treino e
  classificação aparece só o tempo do pit.

### Correções de erros

- Delta mostrava perda mesmo mais rápido no setor: comparação com a
  volta de referência corrigida e alinhada ao método do TinyPedal,
  sem distorção ao longo da volta.
- Tema não aplicava com configuração antiga salva e menu cortado em
  tela cheia: corrigidos, sem apagar o layout do usuário.
- Mapa travava ao criar e ao atualizar os carros, com marcador em
  formato de emoji: pista pré-renderizada, movimento suave e marcador
  profissional.
- Carros da mesma categoria com cores diferentes no mapa e pontinhos
  roxo/cinza voltando pela configuração antiga: cor sempre da
  categoria e pontinhos removidos do programa.
- Radar das flags às vezes não mostrava o causador já identificado no
  cartão: cartão e radar usam a mesma lista e guardam a última
  posição conhecida.
- Linhas da telemetria escondidas em 0% e 100% e histórico do
  TC/ABS piscando e mudando de grossura: corrigidos.
- Clima do compartilhamento de rede congelava no modo de edição e
  editor de rede com estilo diferente do tema: corrigidos.
- Celular não acessava o compartilhamento: servidor liga de verdade
  pelo editor, endereço correto, autoteste visível e ajuda guiada
  para rede privada e firewall.
- Tela de proteção ficava ativada na pista ou não aparecia na
  garagem: gatilho amarrado à mesma detecção dos widgets, com status
  ao vivo e diagnóstico copiável no editor.
- Opções do pit escondidas e espalhadas no editor e célula de pit sem
  mudar de tamanho: aba Pit própria, com largura real e fonte própria.
- Dados antigos podiam sobrescrever os atuais no mapa, flags,
  relative e radar; arquivo de voltas com upload pendente; troca de
  perfil voltava às cores antigas e zerava históricos no meio da
  corrida: corrigidos.
- Link de suporte do instalador apontava para o repositório errado e
  a licença não acompanhava o pacote: corrigidos.

## 1.2.1

- Atualização do pacote do aplicativo para Windows.
- Temas uniformes com Alto contraste como padrão e seletor no menu.
- Limpeza do repositório, licença e testes automáticos (CI).
