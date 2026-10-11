# -*- coding: utf-8 -*-
"""
manter_ativo.py — "Robô" que impede o Windows de bloquear a tela,
entrar em suspensão ou ligar a proteção de tela enquanto estiver rodando.

Método principal (recomendado):
    API nativa SetThreadExecutionState com
    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED.

Reforço opcional (para casos em que a API não basta, ex.: alguns
softwares de presença como Teams/Slack que olham a entrada do usuário):
    - micromovimento de mouse (1 pixel para lá e para cá), ou
    - pressionamento de uma tecla inofensiva (F15 ou Scroll Lock).

Uso:
    python manter_ativo.py                      -> abre a janela (Tkinter)
    python manter_ativo.py --cli                -> modo terminal, roda até Ctrl+C
    python manter_ativo.py --cli -i 60 -d 3600 -r mouse
        -i/--intervalo  segundos entre cada "pulso" (padrão 60)
        -d/--duracao    tempo total em segundos (0 = indefinido, padrão 0)
        -r/--reforco    nenhum | mouse | f15 | scrolllock (padrão nenhum)

Não há dependências externas: usa apenas a biblioteca padrão do Python.
"""

import argparse
import atexit
import ctypes
import sys
import threading
import time

# ---------------------------------------------------------------------------
# Constantes da API do Windows
# ---------------------------------------------------------------------------

# Flags de SetThreadExecutionState
ES_CONTINUOUS = 0x80000000        # mantém o estado até nova chamada
ES_SYSTEM_REQUIRED = 0x00000001   # impede a suspensão do sistema
ES_DISPLAY_REQUIRED = 0x00000002  # impede desligar o monitor / bloquear

# Tipos e flags de SendInput
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
KEYEVENTF_KEYUP = 0x0002

# Códigos de tecla virtuais
VK_F15 = 0x7E       # tecla que quase nenhum programa usa
VK_SCROLL = 0x91    # Scroll Lock (pressionado duas vezes para não mudar o LED)

REFORCOS = ("nenhum", "mouse", "f15", "scrolllock")

EH_WINDOWS = sys.platform == "win32"


# ---------------------------------------------------------------------------
# Estruturas para SendInput (simulação de mouse/teclado)
# ---------------------------------------------------------------------------

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


# ---------------------------------------------------------------------------
# Funções de baixo nível
# ---------------------------------------------------------------------------

def _kernel32():
    """Retorna kernel32 ou levanta um erro amigável fora do Windows."""
    if not EH_WINDOWS:
        raise OSError(
            "Este programa funciona apenas no Windows.\n"
            "No macOS use o comando 'caffeinate'; no Linux, "
            "'systemd-inhibit' ou 'xdg-screensaver'."
        )
    return ctypes.windll.kernel32


def definir_estado_execucao(flags):
    """Chama SetThreadExecutionState e verifica se deu certo.

    Atenção: o estado vale para a THREAD que fez a chamada, por isso
    ativar e restaurar devem acontecer na mesma thread.
    """
    k32 = _kernel32()
    k32.SetThreadExecutionState.argtypes = [ctypes.c_uint]
    k32.SetThreadExecutionState.restype = ctypes.c_uint
    anterior = k32.SetThreadExecutionState(flags)
    if anterior == 0:
        raise OSError(
            "O Windows recusou o pedido para manter o sistema ativo "
            "(SetThreadExecutionState retornou 0)."
        )
    return anterior


def _enviar_entradas(*entradas):
    """Envia eventos de entrada ao Windows via SendInput."""
    n = len(entradas)
    arr = (INPUT * n)(*entradas)
    enviados = ctypes.windll.user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    if enviados != n:
        raise PermissionError(
            "Não foi possível simular a entrada (SendInput bloqueado). "
            "Isso costuma acontecer quando outro programa está rodando "
            "como administrador ou a tela já está bloqueada."
        )


def mexer_mouse():
    """Move o mouse 1 pixel para a direita e volta — imperceptível."""
    def mov(dx):
        return INPUT(type=INPUT_MOUSE,
                     u=_INPUTUNION(mi=MOUSEINPUT(dx, 0, 0, MOUSEEVENTF_MOVE, 0, 0)))
    _enviar_entradas(mov(1), mov(-1))


def apertar_tecla(vk):
    """Pressiona e solta a tecla virtual indicada."""
    def tecla(flags):
        return INPUT(type=INPUT_KEYBOARD,
                     u=_INPUTUNION(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))
    _enviar_entradas(tecla(0), tecla(KEYEVENTF_KEYUP))


def executar_reforco(reforco):
    """Executa o reforço escolhido (se houver)."""
    if reforco == "mouse":
        mexer_mouse()
    elif reforco == "f15":
        apertar_tecla(VK_F15)
    elif reforco == "scrolllock":
        # Duas vezes, para o Scroll Lock voltar ao estado original.
        apertar_tecla(VK_SCROLL)
        apertar_tecla(VK_SCROLL)


# ---------------------------------------------------------------------------
# Núcleo: classe que mantém o PC ativo numa thread separada
# ---------------------------------------------------------------------------

class MantenedorAtivo:
    """Mantém o Windows acordado enquanto estiver rodando."""

    def __init__(self):
        self._thread = None
        self._parar = threading.Event()
        self.inicio = None      # momento (time.monotonic) em que começou
        self.duracao = 0        # segundos; 0 = indefinido
        self.erro = None        # mensagem de erro, se a thread falhar
        self.pulsos = 0         # quantos ciclos já foram executados

    @property
    def ativo(self):
        return self._thread is not None and self._thread.is_alive()

    def tempo_decorrido(self):
        return 0 if self.inicio is None else time.monotonic() - self.inicio

    def iniciar(self, intervalo=60, duracao=0, reforco="nenhum"):
        if self.ativo:
            return
        if intervalo <= 0:
            raise ValueError("O intervalo deve ser maior que zero.")
        if duracao < 0:
            raise ValueError("A duração não pode ser negativa.")
        if reforco not in REFORCOS:
            raise ValueError(f"Reforço inválido: {reforco}")
        _kernel32()  # falha cedo, com mensagem amigável, fora do Windows

        self._parar.clear()
        self.erro = None
        self.pulsos = 0
        self.duracao = duracao
        self.inicio = time.monotonic()
        self._thread = threading.Thread(
            target=self._laco, args=(intervalo, duracao, reforco), daemon=True
        )
        self._thread.start()

    def parar(self, esperar=True):
        self._parar.set()
        if esperar and self._thread is not None:
            self._thread.join(timeout=5)

    def _laco(self, intervalo, duracao, reforco):
        """Laço da thread: renova o estado e aplica o reforço a cada ciclo."""
        try:
            fim = self.inicio + duracao if duracao > 0 else None
            while not self._parar.is_set():
                # Renovar periodicamente é inofensivo e garante o estado.
                definir_estado_execucao(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                )
                if self.pulsos > 0:  # não mexe no mouse logo ao iniciar
                    executar_reforco(reforco)
                self.pulsos += 1

                espera = intervalo
                if fim is not None:
                    restante = fim - time.monotonic()
                    if restante <= 0:
                        break
                    espera = min(espera, restante)
                self._parar.wait(espera)
        except Exception as e:  # guarda o erro para a interface mostrar
            self.erro = str(e)
        finally:
            # Restaura o comportamento normal do Windows (mesma thread!).
            try:
                definir_estado_execucao(ES_CONTINUOUS)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def formatar_tempo(segundos):
    s = int(segundos)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


# ---------------------------------------------------------------------------
# Interface de linha de comando
# ---------------------------------------------------------------------------

def rodar_cli(intervalo, duracao, reforco):
    m = MantenedorAtivo()
    atexit.register(m.parar)
    try:
        m.iniciar(intervalo, duracao, reforco)
    except (OSError, ValueError) as e:
        print(f"[ERRO] {e}")
        return 1

    total = "indefinido" if duracao == 0 else formatar_tempo(duracao)
    print("=== Manter Ativo ===")
    print(f"Status: ATIVO | intervalo: {intervalo}s | duração: {total} | reforço: {reforco}")
    print("Pressione Ctrl+C para parar.\n")
    try:
        while m.ativo:
            print(f"\r  Ativo há {formatar_tempo(m.tempo_decorrido())}  "
                  f"(pulsos: {m.pulsos})   ", end="", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\nCtrl+C recebido, encerrando...")
    finally:
        m.parar()

    if m.erro:
        print(f"\n[ERRO] {m.erro}")
        return 1
    print("\nStatus: INATIVO — comportamento normal do Windows restaurado.")
    return 0


# ---------------------------------------------------------------------------
# Interface gráfica (Tkinter)
# ---------------------------------------------------------------------------

def rodar_gui():
    import tkinter as tk
    from tkinter import messagebox, ttk

    m = MantenedorAtivo()
    atexit.register(m.parar)

    janela = tk.Tk()
    janela.title("Manter Ativo")
    janela.resizable(False, False)

    quadro = ttk.Frame(janela, padding=14)
    quadro.grid()

    # --- Configurações ---
    ttk.Label(quadro, text="Intervalo (segundos):").grid(row=0, column=0, sticky="w")
    var_intervalo = tk.StringVar(value="60")
    ttk.Spinbox(quadro, from_=1, to=3600, textvariable=var_intervalo,
                width=10).grid(row=0, column=1, sticky="w", pady=2)

    ttk.Label(quadro, text="Duração (minutos, 0 = sem limite):").grid(row=1, column=0, sticky="w")
    var_duracao = tk.StringVar(value="0")
    ttk.Spinbox(quadro, from_=0, to=10000, textvariable=var_duracao,
                width=10).grid(row=1, column=1, sticky="w", pady=2)

    ttk.Label(quadro, text="Reforço:").grid(row=2, column=0, sticky="w")
    var_reforco = tk.StringVar(value="nenhum")
    ttk.Combobox(quadro, values=REFORCOS, textvariable=var_reforco,
                 state="readonly", width=10).grid(row=2, column=1, sticky="w", pady=2)

    # --- Status ---
    lbl_status = tk.Label(quadro, text="● INATIVO", fg="#b00020",
                          font=("Segoe UI", 14, "bold"))
    lbl_status.grid(row=3, column=0, columnspan=2, pady=(12, 0))
    lbl_tempo = ttk.Label(quadro, text="00:00:00", font=("Consolas", 18))
    lbl_tempo.grid(row=4, column=0, columnspan=2)

    # --- Botões ---
    botoes = ttk.Frame(quadro)
    botoes.grid(row=5, column=0, columnspan=2, pady=(10, 0))
    btn_iniciar = ttk.Button(botoes, text="Iniciar")
    btn_parar = ttk.Button(botoes, text="Parar", state="disabled")
    btn_iniciar.grid(row=0, column=0, padx=4)
    btn_parar.grid(row=0, column=1, padx=4)

    def iniciar():
        try:
            intervalo = float(var_intervalo.get().replace(",", "."))
            duracao = float(var_duracao.get().replace(",", ".")) * 60
        except ValueError:
            messagebox.showerror("Valor inválido", "Digite números válidos.")
            return
        try:
            m.iniciar(intervalo, duracao, var_reforco.get())
        except (ValueError, OSError) as e:
            messagebox.showerror("Erro", str(e))

    def parar():
        m.parar()

    btn_iniciar.config(command=iniciar)
    btn_parar.config(command=parar)

    estava_ativo = [False]

    def atualizar():
        """Atualiza status e cronômetro a cada meio segundo."""
        if m.ativo:
            lbl_status.config(text="● ATIVO", fg="#1b7f2a")
            texto = formatar_tempo(m.tempo_decorrido())
            if m.duracao:
                texto += f" / {formatar_tempo(m.duracao)}"
            lbl_tempo.config(text=texto)
            btn_iniciar.config(state="disabled")
            btn_parar.config(state="normal")
            estava_ativo[0] = True
        else:
            lbl_status.config(text="● INATIVO", fg="#b00020")
            btn_iniciar.config(state="normal")
            btn_parar.config(state="disabled")
            if estava_ativo[0]:
                estava_ativo[0] = False
                if m.erro:
                    messagebox.showerror("Erro", m.erro)
        janela.after(500, atualizar)

    def fechar():
        m.parar()
        janela.destroy()

    janela.protocol("WM_DELETE_WINDOW", fechar)
    atualizar()
    janela.mainloop()
    return 0


# ---------------------------------------------------------------------------
# Ponto de entrada
# ---------------------------------------------------------------------------

def main(argv=None):
    p = argparse.ArgumentParser(
        description="Impede o Windows de bloquear a tela ou suspender."
    )
    p.add_argument("--cli", action="store_true",
                   help="usa o modo terminal em vez da janela")
    p.add_argument("-i", "--intervalo", type=float, default=60,
                   help="segundos entre cada pulso (padrão: 60)")
    p.add_argument("-d", "--duracao", type=float, default=0,
                   help="tempo total em segundos; 0 = até parar (padrão: 0)")
    p.add_argument("-r", "--reforco", choices=REFORCOS, default="nenhum",
                   help="simulação extra de entrada (padrão: nenhum)")
    args = p.parse_args(argv)

    if args.cli:
        return rodar_cli(args.intervalo, args.duracao, args.reforco)
    try:
        return rodar_gui()
    except ImportError:
        print("Tkinter não está disponível; usando o modo terminal.")
        return rodar_cli(args.intervalo, args.duracao, args.reforco)


if __name__ == "__main__":
    sys.exit(main())
