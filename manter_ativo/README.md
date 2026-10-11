# Manter Ativo — impede o Windows de bloquear a tela

Programa em Python (arquivo único: `manter_ativo.py`) que mantém o PC acordado
enquanto estiver rodando: sem bloqueio de tela, sem suspensão e sem proteção de tela.

## Como funciona

1. **Método principal:** chama a API nativa `SetThreadExecutionState` com
   `ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED`. Isso pede ao Windows,
   de forma oficial, que não durma nem apague o monitor, sem simular teclas.
2. **Reforço opcional:** a cada intervalo, um micromovimento de mouse (1 pixel para
   lá e para cá) ou o toque de uma tecla inofensiva (`F15` ou `Scroll Lock`, este
   pressionado duas vezes para o LED não mudar). Use quando algum programa (ex.:
   status "Ausente" do Teams/Slack) olhar a atividade do usuário.
3. Ao parar (botão **Parar**, fechar a janela, Ctrl+C ou fim do tempo), chama
   `SetThreadExecutionState(ES_CONTINUOUS)` para devolver o comportamento normal.
   Se o processo for encerrado à força, o Windows também desfaz o pedido sozinho.

## Requisitos

- Windows 10/11
- Python 3.8 ou superior ([python.org](https://www.python.org/downloads/)); marque
  "Add Python to PATH" e mantenha o Tkinter (`tcl/tk`) marcado na instalação.
- **Nenhuma dependência externa**: só a biblioteca padrão (`ctypes`, `tkinter`).

## Como rodar

Janela (botões Iniciar/Parar, status e cronômetro):

```bat
python manter_ativo.py
```

Linha de comando:

```bat
:: roda até Ctrl+C, só com a API
python manter_ativo.py --cli

:: pulso a cada 30 s, por 2 horas, com micromovimento de mouse
python manter_ativo.py --cli -i 30 -d 7200 -r mouse

:: ajuda
python manter_ativo.py --help
```

| Opção | Significado | Padrão |
|---|---|---|
| `-i`, `--intervalo` | segundos entre cada pulso | `60` |
| `-d`, `--duracao` | tempo total em segundos (`0` = até parar) | `0` |
| `-r`, `--reforco` | `nenhum`, `mouse`, `f15` ou `scrolllock` | `nenhum` |

Na janela, a duração é informada em **minutos**.

## Gerar um `.exe` (rodar sem Python instalado)

```bat
pip install pyinstaller

:: versão com janela (sem console preto atrás)
pyinstaller --onefile --windowed --name ManterAtivo manter_ativo.py

:: versão de linha de comando
pyinstaller --onefile --name ManterAtivoCLI manter_ativo.py
```

O executável fica em `dist\ManterAtivo.exe`. Alguns antivírus desconfiam de `.exe`
gerados pelo PyInstaller. Se isso acontecer, adicione uma exceção ou rode pelo Python.

## Limitações

- **PC corporativo:** se o bloqueio for imposto por política de domínio (GPO, por
  exemplo "bloquear após X minutos" ou um protetor de tela obrigatório), a API não
  passa por cima dela. Contornar isso exige permissão do administrador. Respeite as
  regras da sua empresa.
- A simulação de mouse/teclado não funciona se a tela **já** estiver bloqueada, nem
  sobre janelas abertas como administrador quando o programa não está elevado.
- Só funciona no Windows. No macOS use `caffeinate`; no Linux, `systemd-inhibit`
  ou `xdg-screensaver`.
