# Processo de release do SectorFlow

## Antes de lançar

1. Atualize a versão em `src/version.py` e espelhe em
   `src/config/menu_header.json`, `build/version_info.txt` e
   `build/sectorflow_installer.iss`.
2. Atualize o `CHANGELOG.md` e as notas da versão no `menu_header.json`.
3. Rode a linha de base: `python -m compileall src run.py` e os testes
   puros em `src/tools` (os mesmos do CI).
4. Teste visual no Windows com o LMU aberto (menu, temas, widgets).

## Gerar o pacote

```bat
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File build\build_all.ps1
```

Saídas em `app/`: pasta portátil, `SectorFlow_Portable_<versão>.zip` e
`SectorFlow_Setup_<versão>.exe`. Publique o hash SHA256 do instalador junto
da release:

```bat
powershell -NoProfile -Command "Get-FileHash '.\SectorFlow_Setup_<versão>.exe' -Algorithm SHA256"
```

## Publicar

- Crie a release no repositório principal
  (`RomarioSantos-Oficial/SectorFlowOverley`) com a tag `v<versão>`,
  anexando instalador e ZIP portátil. É essa release que o verificador de
  atualização do programa consulta; ele só avisa o usuário, nunca instala
  sozinho.
- O workflow `.github/workflows/release.yml` (pronto no repositório da
  Joana) automatiza build + hash ao criar uma tag; ele precisa ser criado
  pela interface web do GitHub, pois o aplicativo de integração não tem
  permissão de workflows.

## Assinatura digital (preparada, pendente de certificado)

Hoje o instalador não tem assinatura reconhecida e o Windows pode exibir o
aviso do SmartScreen. O caminho já está pronto: `build/sign.ps1` assina com
`signtool` (SHA-256 + carimbo de tempo) e verifica; `build/build_all.ps1`
assina `SectorFlow.exe` no `dist` antes de portátil/ZIP/instalador e assina
o instalador no fim, quando recebe `-SignWithCert <pfx>` (senha em
`SECTORFLOW_CERT_PASSWORD`) ou `-CertThumbprint <thumbprint>`. Falta só o
certificado de assinatura de código (OV ou EV) em nome do titular do
projeto — compra/validação pelo titular; nenhum código precisa mudar.
UPX fica desligado no `build/SectorFlow.spec` para reduzir
falso-positivo de antivírus/SmartScreen.
