# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec file para SectorFlow ALFA
# Gera um executável Windows (SectorFlow.exe) com todas as dependências
#
# Para usar: pyinstaller SectorFlow.spec
# Executar no Windows com Python 3.10+ e PySide6 instalado

from pathlib import Path
import importlib.util
import sys

block_cipher = None
PROJECT_ROOT = Path(SPECPATH).parent

# Regenera AppIcon.png/Logo.ico/Logo.bmp da fonte única embutida antes
# de coletar dados e embutir o ícone no executável. Assim, mesmo um
# PyInstaller direto (sem build_all.ps1) não usa o ícone antigo que
# estiver na árvore: atalho, exe, instalador, janela, barra de tarefas
# e bandeja saem com a mesma arte escolhida.
_assets_spec = importlib.util.spec_from_file_location(
    "sectorflow_installer_assets",
    PROJECT_ROOT / "build" / "create_installer_assets.py",
)
_assets_module = importlib.util.module_from_spec(_assets_spec)
sys.modules[_assets_spec.name] = _assets_module
_assets_spec.loader.exec_module(_assets_module)
_assets_module.create_installer_assets()

a = Analysis(
    [str(PROJECT_ROOT / 'run.py')],
    pathex=[
        str(PROJECT_ROOT),
        str(PROJECT_ROOT / 'vendor/pyLMUSharedMemory'),
    ],
    binaries=[],
    datas=[
        # Imagens (logos, badges, flags, tempo, logo principal)
        (str(PROJECT_ROOT / 'images'), 'images'),
        # Apenas dados públicos. Cache de mapas, perfis e logs de sessão são
        # locais do usuário e as pastas vazias são criadas pelo build.
        (str(PROJECT_ROOT / 'data/flags'), 'data/flags'),
        (str(PROJECT_ROOT / 'data/vehicle_catalog'), 'data/vehicle_catalog'),
        # Configuração principal
        (str(PROJECT_ROOT / 'src/config/*.json'), 'src/config'),
        (str(PROJECT_ROOT / 'src/i18n/locales/*.json'), 'src/i18n/locales'),
        # Aviso de licença da biblioteca LMU incluída como módulos Python.
        (
            str(PROJECT_ROOT / 'vendor/pyLMUSharedMemory/License.txt'),
            'vendor/pyLMUSharedMemory',
        ),
    ],
    hiddenimports=[
        # PySide6: somente os modulos realmente importados pelo codigo
        # (QtCore/QtGui/QtWidgets/QtNetwork -- conferido por grep em
        # src/ e run.py) mais Svg/PrintSupport/OpenGL, pequenos e
        # ligados a plugins do QtWidgets (icone SVG, dialogo de
        # impressao, paint engine OpenGL). WebEngine/Qml/Quick/
        # Multimedia e companhia tinham ZERO imports e so entravam
        # por esta lista: eram ~205 MB (Qt6WebEngineCore.dll) no
        # pacote. Ver excludes abaixo e build/README_BUILD.md
        # ("Pacote enxuto") para reverter se algo faltar.
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtNetwork',
        'PySide6.QtSvg',
        'PySide6.QtPrintSupport',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'zeroconf',
        # Módulos internos do projeto
        'src',
        'src.telemetry',
        'src.telemetry.lmu_adapter',
        'src.telemetry.lmu_rest_client',
        'src.telemetry.lmu_rest_enrichment',
        'src.telemetry.models',
        'src.ui',
        'src.ui.main_menu_window',
        'src.ui.app_icon',
        'src.ui.app_icon_image',
        'src.ui.overlay_manager',
        'src.ui.edit_mode_manager',
        'src.tools',
        'src.tools.run_sector_flow_lmu',
        'src.config',
        'src.i18n',
        'src.i18n.translator',
        'src.widget',
        'src.widget.base',
        'src.widget.battery',
        'src.widget.delta',
        'src.widget.driver_panel',
        'src.widget.flags',
        'src.widget.map',
        'src.widget.standings',
        'src.widget.tyres',
        'src.widget.weather',
        # Widgets individuais
        'src.widget.battery.battery_widget',
        'src.widget.battery.battery_editor',
        'src.widget.battery.battery_models',
        'src.widget.delta.delta_widget',
        'src.widget.delta.delta_editor',
        'src.widget.delta.delta_models',
        'src.widget.delta.delta_renderer',
        'src.widget.driver_panel.driver_panel_widget',
        'src.widget.driver_panel.driver_panel_editor',
        'src.widget.driver_panel.driver_panel_renderer',
        'src.widget.flags.flags_widget',
        'src.widget.flags.flags_editor',
        'src.widget.flags.flags_logic',
        'src.widget.flags.flags_models',
        'src.widget.flags.flags_renderer',
        'src.widget.map.map_widget',
        'src.widget.map.map_editor',
        'src.widget.map.map_builder',
        'src.widget.map.map_models',
        'src.widget.standings.standings_widget',
        'src.widget.standings.standings_editor',
        'src.widget.standings.standings_logic',
        'src.widget.standings.standings_models',
        'src.widget.standings.standings_online',
        'src.widget.standings.lmu_online_client',
        'src.widget.standings.standings_assets',
        'src.widget.tyres.tyres_widget',
        'src.widget.tyres.tyres_editor',
        'src.widget.tyres.tyres_logic',
        'src.widget.tyres.tyres_models',
        'src.widget.weather.weather_widget',
        'src.widget.weather.weather_editor',
        'src.widget.weather.weather_icons',
        'src.widget.weather.weather_models',
        'src.widget.weather.weather_predictor',
        # Dependências LMU
        'lmu_data',
        'lmu_mmap',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Modulos Qt sem nenhum import no projeto (conferido por grep
        # em src/ e run.py: so QtCore, QtGui, QtWidgets e QtNetwork
        # sao importados). Excluir aqui impede o PyInstaller de
        # arrastar as DLLs/recursos deles para o pacote -- o
        # QtWebEngine sozinho passava de 200 MB. Se um dia algum
        # recurso precisar de um destes, remova a linha dele daqui
        # (e, se o import for dinamico, volte com ele em
        # hiddenimports). Ver build/README_BUILD.md.
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineWidgets',
        'PySide6.QtWebEngineQuick',
        'PySide6.QtWebChannel',
        'PySide6.QtWebSockets',
        'PySide6.QtQml',
        'PySide6.QtQuick',
        'PySide6.QtQuickWidgets',
        'PySide6.QtQuickControls2',
        'PySide6.QtMultimedia',
        'PySide6.QtMultimediaWidgets',
        'PySide6.QtSpatialAudio',
        'PySide6.QtPdf',
        'PySide6.QtPdfWidgets',
        'PySide6.QtPositioning',
        'PySide6.QtLocation',
        'PySide6.QtBluetooth',
        'PySide6.QtNfc',
        'PySide6.QtSensors',
        'PySide6.QtSerialPort',
        'PySide6.QtSql',
        'PySide6.QtTest',
        'PySide6.QtDesigner',
        'PySide6.QtHelp',
        'PySide6.QtCharts',
        'PySide6.QtDataVisualization',
        'PySide6.QtGraphs',
        'PySide6.QtTextToSpeech',
        'PySide6.QtRemoteObjects',
        'PySide6.QtScxml',
        'PySide6.QtStateMachine',
        'PySide6.QtHttpServer',
        'PySide6.QtVirtualKeyboard',
        'PySide6.QtDBus',
        'PySide6.Qt3DCore',
        'PySide6.Qt3DRender',
        'PySide6.Qt3DInput',
        'PySide6.Qt3DLogic',
        'PySide6.Qt3DAnimation',
        'PySide6.Qt3DExtras',
        # Stdlib de desenvolvimento, sem import fora de src/tools
        # (testes nao entram no pacote): nao arrastar para o exe.
        'tkinter', 'idlelib', 'lib2to3', 'test', 'pydoc_data',
    ],
    noarchive=False,
    # optimize=1 remove asserts do bytecode empacotado (menor e sem
    # custo em runtime). Nao usar 2: docstrings podem servir de ajuda
    # em runtime. Reversivel: voltar para 0.
    optimize=1,
)

# Rede de seguranca do enxugamento: mesmo com os excludes acima, os
# hooks do PySide6 podem coletar DLLs/recursos dos modulos excluidos
# (ex.: QtWebEngineProcess.exe, icudtl.dat, *.pak, locales do
# WebEngine, ffmpeg do Multimedia). Remove qualquer binario/dado
# cujo nome de destino case com um modulo excluido. Plugins que o
# programa usa (platforms, imageformats, styles, tls,
# networkinformation, iconengines) nao casam com nenhum padrao e
# ficam intactos.
_EXCLUDED_QT_BINARY_MARKERS = (
    'qt6webengine', 'qtwebengineprocess', 'qt6webchannel',
    'qt6websockets', 'qt6qml', 'qt6quick', 'qt6multimedia',
    'qt6spatialaudio', 'qt6pdf', 'qt6positioning', 'qt6location',
    'qt6bluetooth', 'qt6nfc', 'qt6sensors', 'qt6serialport',
    'qt6sql', 'qt6test', 'qt6designer', 'qt6help', 'qt6charts',
    'qt6datavisualization', 'qt6graphs', 'qt6texttospeech',
    'qt6remoteobjects', 'qt6scxml', 'qt6statemachine',
    'qt6httpserver', 'qt6virtualkeyboard', 'qt63d',
    'qtwebengine', 'icudtl.dat',
    # ffmpeg embarcado do QtMultimedia:
    'avcodec', 'avformat', 'avutil', 'swresample', 'swscale',
    'mediaplugin',
)


def _is_excluded_qt_file(dest_name):
    normalized = dest_name.replace('\\', '/').lower()
    if any(marker in normalized for marker in _EXCLUDED_QT_BINARY_MARKERS):
        return True
    # Recursos do Chromium/WebEngine (*.pak) nao sao usados por
    # nenhum outro modulo do Qt empacotado aqui.
    return normalized.endswith('.pak')


a.binaries = [entry for entry in a.binaries
              if not _is_excluded_qt_file(entry[0])]
a.datas = [entry for entry in a.datas
           if not _is_excluded_qt_file(entry[0])]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SectorFlow',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX desligado de proposito: executavel comprimido com UPX e
    # gatilho classico de falso-positivo de antivirus/SmartScreen e
    # atrapalha a assinatura Authenticode. O pacote fica maior, mas
    # a reputacao do binario (e a assinatura, quando houver
    # certificado) vale mais que os MB economizados.
    upx=False,
    console=False,       # Oculta o console (aplicação GUI)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT_ROOT / 'images/logo/Logo.ico'),
    version=str(PROJECT_ROOT / 'build/version_info.txt'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SectorFlow',
)
