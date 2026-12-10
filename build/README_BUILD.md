# Build Guide - SectorFlow Overley 1.2.1

Este diretório contém o pipeline para gerar o pacote portátil e o instalador do **SectorFlow Overley 1.2.1** para Windows.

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
- `app\SectorFlow_Portable_1.2.1.zip` — pacote para copiar para outro PC;
- `app\SectorFlow_Setup_1.2.1.exe` — instalador profissional.

### 3. Distribuir para Outro PC

**Opção A - Sem instalador (portátil):**
Extraia `app\SectorFlow_Portable_1.2.1.zip` em uma pasta nova no PC destino e execute `SectorFlow.exe`.
Para atualizar, feche o programa, remova a pasta anterior e extraia o ZIP novo.

**Opção B - Com instalador:**
Distribua `app\SectorFlow_Setup_1.2.1.exe`. Em atualizações, o instalador substitui os arquivos do programa e limpa os caches da instalação.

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
├── SectorFlow_Portable_1.2.1.zip  ← Pacote portátil
└── SectorFlow_Setup_1.2.1.exe     ← Instalador
```

---

## Notas Importantes

- Os módulos LMU são incorporados ao executável; o pacote inclui o aviso de licença da biblioteca.
- O executável é específico para **Windows x64** (a aplicação usa memória compartilhada Windows).
- Para builds de outras arquiteturas, execute o build diretamente no PC alvo.
