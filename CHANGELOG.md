# Histórico de versões do SectorFlow

## Não lançado

- Fase B (performance e robustez): clima, pneus e bateria só reaplicam
  layout/estilo quando algo estrutural muda (largura, configuração ou
  blocos visíveis), e o traço de referência do delta é reconstruído uma
  vez por volta de referência, não a cada atualização. Widget
  desativado não consome: sem atualização, sem timers internos e sem
  processo isolado (exceção: publicado no compartilhamento de rede com
  cliente ativo, como o clima oculto localmente). Widget isolado que
  cair religa sozinho com backoff e limite para não entrar em loop, e
  erros do programa vão para um log rotativo
  (`SectorFlow/logs/sectorflow.log`) com o motivo.
- Voltas do cabeçalho do Standings: na categoria do jogador conta pelo
  líder da categoria; se ele estiver 1+ volta à frente do jogador,
  conta pelo próprio jogador. O fim continua definido pelo líder geral,
  volta muito lenta de amarela/incidente não vira ritmo de referência e
  o editor tem a perda prevista no pit para descontar das voltas dentro
  do tempo restante (padrão 0, sem desconto). Fuel Time passa a mostrar
  o fator limitante do pit (combustível/energia/pneus) ao lado das
  voltas, sem mudar nenhum número do cálculo de combustível.
- Animação de troca de posição no Standings/Relative: bloco de posição
  muda para a cor de ganho/perda por alguns segundos com transição
  suave (editor: ligar/desligar e duração), sem animar na primeira
  leitura nem em troca de sessão/perfil.
- Flags: identificação do carro e do setor sob bandeira (cartão e
  radar com ordem de proximidade), anel de bandeira no mapa sem apagar
  a cor da classe, e correção das 5 falhas pré-existentes de flags.
- Radar: preenchimento na cor da classe (como no Standings), estado no
  anel, destaque do jogador e anel crítico para carro lado a lado.

- Grupo 2 da auditoria de editores (Standings/Relative/Delta): defaults
  únicos editor/layout/renderer/fábrica (Split do Delta nasce ligado e
  desenha), controles mortos ligados ou ocultos, fonte de dados única
  Standings/Relative, booleanos em texto respeitados e teste de
  auditoria estática editor -> leitor.

- Fase A: correção do arquivo de voltas (upload pendente), fontes de dados
  auditadas com log de reconexão, clone a partir do repositório principal.
- Fase B: menu profissional em Alto contraste, ícones vetoriais uniformes
  de clima/jogo, logos de carro auditadas com selo de iniciais de reserva.
- Fase C: versão centralizada, verificador de atualização e processo de
  release documentado.

## 1.2.1

- Atualização do pacote do aplicativo para Windows.
- Temas uniformes com Alto contraste como padrão e seletor no menu.
- Limpeza do repositório, licença e testes automáticos (CI).
