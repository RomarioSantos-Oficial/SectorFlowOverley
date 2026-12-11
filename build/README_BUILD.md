# Build Guide - SectorFlow Overley 1.3

Este diretório contém o pipeline para gerar o pacote portátil e o instalador do **SectorFlow Overley 1.3** para Windows.

---

## Requisitos

| Ferramenta | Versão Mínima | Link |
|---|---|---|
| Python | 3.10+ | https://www.python.org/downloads/ |
| PySide6 | (via pip) | `pip install PySide6` |
| PyInstaller | 6.x+ (via pip) | `pip install pyinstaller` |
| Inno Setup | 6.x+ | https://jrsoftware.org/isinfo.php |

---

## Passo a Passo

### 1. Gerar as distribuições

Abra o terminal na raiz do projeto (onde está `run.py`) e execute:

```powershell
powershell -ExecutionPolicy Bypass -File build\build_all.ps1
```

O build completo usa PyInstaller e Inno Setup 6 e gera:
- `app\SectorFlow\` — pasta portátil pronta para executar;
- `app\SectorFlow_Portable_1.3.zip` — pacote para copiar para outro PC;
- `app\SectorFlow_Setup_1.3.exe` — instalador profissional.

### 3. Distribuir para Outro PC

**Opção A - Sem instalador (portátil):**
Extraia `app\SectorFlow_Portable_1.3.zip` em uma pasta nova no PC destino e execute `SectorFlow.exe`.
Para atualizar, feche o programa, remova a pasta anterior e extraia o ZIP novo.

**Opção B - Com instalador:**
Distribua `app\SectorFlow_Setup_1.3.exe`. Em atualizações, o instalador substitui os arquivos do programa e limpa os caches da instalação.

---

## Assinatura de Código (preparada, aguardando certificado)

Hoje ainda não há certificado, então o build padrão sai sem assinatura
e o Windows pode exibir o aviso do SmartScreen. O caminho já está
pronto e testável assim que o certificado existir — nenhum código do
programa muda:

- `build/sign.ps1` assina com `signtool` (Windows SDK), SHA-256 +
  carimbo de tempo RFC 3161, e verifica a assinatura no final.
- `build/build_all.ps1` assina `dist\SectorFlow\SectorFlow.exe`
  **antes** da cópia portátil/ZIP/instalador (o Inno empacota o
  `dist`) e assina o instalador `app\SectorFlow_Setup_*.exe` no fim.
- A senha do PFX vem só da variável de ambiente
  `SECTORFLOW_CERT_PASSWORD`, nunca da linha de comando.

Com certificado PFX:

```powershell
$env:SECTORFLOW_CERT_PASSWORD = "..."
.\build\build_all.ps1 -SignWithCert "C:\caminho\meu_cert.pfx"
```

Com certificado no repositório do Windows (token EV etc.):

```powershell
.\build\build_all.ps1 -CertThumbprint <thumbprint>
```

Assinar um arquivo avulso: `.\build\sign.ps1 -Files <exe> -PfxPath <pfx>`
(ou `-CertThumbprint <thumbprint>`; `-MachineStore` se o certificado
estiver no repositório da máquina).

**UPX desligado de propósito** (`build/SectorFlow.spec`): executável
comprimido com UPX é gatilho clássico de falso-positivo de
antivírus/SmartScreen e atrapalha a assinatura. O pacote fica maior,
mas a reputação do binário vale mais que os MB economizados.

---

## Estrutura Gerada

```
app/
├── SectorFlow/                    ← Executável portável
│   ├── SectorFlow.exe             ← Executável principal
│   ├── _internal/                 ← Dependências internas
│   ├── images/                    ← Imagens empacotadas
│   ├── data/                      ← Dados empacotados
│   └── vendor/                    ← Aviso de licença da biblioteca LMU
│
├── SectorFlow_Portable_1.3.zip  ← Pacote portátil
└── SectorFlow_Setup_1.3.exe     ← Instalador
```

---

## Notas Importantes

- Os módulos LMU são incorporados ao executável; o pacote inclui o aviso de licença da biblioteca.
- O executável é específico para **Windows x64** (a aplicação usa memória compartilhada Windows).
- Para builds de outras arquiteturas, execute o build diretamente no PC alvo.

---

## Pacote enxuto (sem QtWebEngine e companhia)

O código importa somente `QtCore`, `QtGui`, `QtWidgets` e `QtNetwork`
(conferido por grep em `src/` e `run.py`: zero imports de WebEngine,
Qml/Quick, Multimedia, Pdf, Charts etc.). Antes, o
`build/SectorFlow.spec` forçava esses módulos em `hiddenimports`, e o
pacote carregava ~205 MB só do `Qt6WebEngineCore.dll` (mais
`QtWebEngineProcess.exe`, `icudtl.dat`, `*.pak` e locales do Chromium),
sem nenhum uso.

Agora o spec:

- mantém em `hiddenimports` só os módulos usados, mais
  `QtSvg`/`QtPrintSupport`/`QtOpenGL`/`QtOpenGLWidgets` (pequenos e
  ligados a plugins do QtWidgets: ícone SVG, diálogo de impressão,
  paint engine OpenGL);
- lista os módulos Qt não usados em `excludes`;
- depois da análise, filtra de `a.binaries`/`a.datas` qualquer arquivo
  dos módulos excluídos que um hook do PySide6 ainda colete
  (DLLs, `QtWebEngineProcess.exe`, `icudtl.dat`, `*.pak`, ffmpeg do
  Multimedia). Plugins usados (platforms, imageformats, styles, tls,
  networkinformation, iconengines) não são tocados.

### Antes de publicar: build + teste no Windows (obrigatório)

Esta mudança só se confirma com build real no Windows. Antes de
publicar qualquer pacote gerado com o spec enxuto:

1. Gerar o build completo: `powershell -ExecutionPolicy Bypass -File build\build_all.ps1`
2. Conferir o tamanho de `dist\SectorFlow\` (deve cair na casa dos
   ~200 MB) e que não existem `Qt6WebEngineCore.dll`,
   `QtWebEngineProcess.exe` nem `*.pak` dentro de `_internal\`.
3. Abrir o `SectorFlow.exe` do pacote (não pelo código-fonte) e
   conferir: menu inicial abre e troca de tema; todos os widgets
   ativam; editores abrem; compartilhamento de rede liga e o link
   abre no celular/OBS; ícones e imagens (logos, bandeiras, clima)
   aparecem; com o LMU aberto, standings/mapa/flags atualizam.
4. Instalar pelo `SectorFlow_Setup_*.exe` gerado e repetir a abertura
   a partir da pasta instalada, com a configuração existente da
   usuária (nada pode resetar).

Se qualquer tela ficar em branco, ícone sumir ou o programa não abrir,
**não publicar**: reverter conforme abaixo e investigar qual módulo
faltou.

### Como reverter se algo faltar

- Faltou um módulo específico (erro `ModuleNotFoundError:
  PySide6.QtX` ou DLL ausente): remover `'PySide6.QtX'` da lista
  `excludes` em `build/SectorFlow.spec`; se o import for dinâmico,
  voltar com `'PySide6.QtX'` também em `hiddenimports`. Se o arquivo
  que falta for uma DLL/recurso filtrado, remover o marcador dela de
  `_EXCLUDED_QT_BINARY_MARKERS` no mesmo spec.
- Reversão completa (voltar ao pacote antigo, ~205 MB maior):
  restaurar os `hiddenimports` de QtWebEngine/Qml/Quick/Multimedia,
  esvaziar `excludes` e remover o filtro de `a.binaries`/`a.datas`
  no spec (o commit da Fase D mostra exatamente o que mudou).

---

## Auditoria do build (2026-12-10)

Verificado arquivo a arquivo; o que já estava na melhor forma ficou
como estava, e só entrou melhoria segura e reversível:

| Arquivo | Veredito |
|---|---|
| `SectorFlow.spec` | Já bom: onedir (abre rápido, sem extrair a cada execução — onefile foi descartado), UPX desligado, excludes/filtro Qt enxutos, datas só públicas. Melhorado: `optimize=1` (asserts fora do bytecode; reversível para 0) e excludes de stdlib de desenvolvimento (`tkinter`, `idlelib`, `lib2to3`, `test`, `pydoc_data`), sem import fora dos testes. `strip` não se aplica ao Windows. |
| `sectorflow_installer.iss` | Já bom: `lzma2/max` sem sólido (sólido já corrompeu bloco aqui), x64, licença, idioma inicial, limpeza na atualização. Melhorado: atalho no Menu Iniciar e `[UninstallDelete]` do cache de sessão (preferências preservadas). |
| `build_all.ps1` | Já bom: ordem assinar exe → portátil/ZIP → Inno → assinar instalador, bloqueio de dados privados, `--clean`. Melhorado: ZIP com compressão `Optimal` (menor; só o build demora mais), smoke test pós-PyInstaller (exe existe, nenhum WebEngine/.pak voltou, tamanho do `dist` impresso) e `app\SHA256SUMS_1.3.txt` com hash/tamanho do ZIP e do instalador, gerado depois de assinar. |
| `sign.ps1` | Já bom: SHA-256 + timestamp RFC 3161, verificação, senha só por variável de ambiente. Sem mudança. |
| `requirements*.txt` | Já bom: versões fixadas, runtime separado de build. Sem mudança. |

Fica para depois, com motivo:

- **Só `PySide6_Essentials` no ambiente de build** (sem `PySide6_Addons`):
  o código só importa QtCore/QtGui/QtWidgets/QtNetwork, todos do
  Essentials, e isso impediria o WebEngine de existir na máquina de
  build. Não entrou agora porque exige venv novo e build completo de
  prova no Windows; o spec já exclui/filtra esses módulos do pacote.
- **Compressão sólida no Inno**: menor, mas já gerou bloco corrompido
  nesta máquina; só retestar com instalador de prova instalado e
  desinstalado em PC limpo.
- **Certificado de assinatura**: decisão/compra pendente; o caminho já
  está pronto em `sign.ps1`.

Tamanho: as imagens/dados empacotados somam ~4 MB (duplicatas são só
bandeiras de países com a mesma imagem, poucos KB e intencionais); o
peso do pacote é Qt/Python, já enxuto pelos excludes. O ganho desta
rodada é ZIP menor, bytecode sem asserts e prova automática
(smoke test + hashes), não dezenas de MB.
