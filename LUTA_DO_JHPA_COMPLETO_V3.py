import os
os.environ["SDL_HINT_ORIENTATIONS"] = "LandscapeLeft LandscapeRight"  # tenta travar na horizontal
import pygame
import math
import json
import time
import random
from array import array

# ---------- AUDIO (precisa ser configurado antes do init) ----------
SR_PEDIDO = 11025
try:
    pygame.mixer.pre_init(SR_PEDIDO, -16, 1, 512)
except Exception:
    pass
pygame.init()

# ---------- TELA CHEIA ----------
tela_real = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
LR, AR = tela_real.get_size()
ALTURA = 400
LARGURA = max(800, int(ALTURA * LR / AR))
OX = (LARGURA - 800) // 2          # margem pra centralizar os menus
tela = pygame.Surface((LARGURA, ALTURA))

relogio = pygame.time.Clock()
fonte = pygame.font.SysFont(None, 60)
fonte_media = pygame.font.SysFont(None, 36)
fonte_pequena = pygame.font.SysFont(None, 30)
fonte_botao = pygame.font.SysFont(None, 22)

CHAO = 330
PELE = (240, 200, 160)

def converter(p):
    return (int(p[0] * LARGURA / LR), int(p[1] * ALTURA / AR))

# =========================================================
#                SONS E MUSICA (sem arquivos!)
# Tudo e gerado pelo proprio codigo, nao precisa baixar nada.
# =========================================================
audio_ok = False
SR = SR_PEDIDO
CANAIS = 1
try:
    if not pygame.mixer.get_init():
        pygame.mixer.init(SR_PEDIDO, -16, 1, 512)
    info = pygame.mixer.get_init()
    if info:
        SR, _fmt, CANAIS = info
        audio_ok = (_fmt == -16)
    pygame.mixer.set_num_channels(16)
    pygame.mixer.set_reserved(1)
except Exception:
    audio_ok = False

SONS = {}
MUSICAS = {}
canal_musica = None
MUS_VOL = 0.35
musica_atual = None
som_ligado = True

def nota(n):
    # n = semitons a partir do LA central (A4 = 0)
    return 440.0 * (2 ** (n / 12.0))

def onda(tipo, ph):
    if tipo == "q":
        return 1.0 if ph < 0.5 else -1.0
    if tipo == "t":
        return 4.0 * abs(ph - 0.5) - 1.0
    return math.sin(ph * 6.2831853)

def tom(freq, dur, tipo="q", vol=0.5, fim_freq=None):
    n = max(1, int(SR * dur))
    if fim_freq is None:
        fim_freq = freq
    out = [0.0] * n
    ph = 0.0
    na = max(1, int(SR * 0.004))
    for i in range(n):
        f = freq + (fim_freq - freq) * i / n
        ph += f / SR
        ph -= int(ph)
        env = 1.0 - i / n
        if i < na:
            env *= i / na
        out[i] = onda(tipo, ph) * vol * env
    return out

def ruido(dur, vol=0.5):
    n = max(1, int(SR * dur))
    return [random.uniform(-1, 1) * vol * (1 - i / n) ** 2 for i in range(n)]

def misturar(*bufs):
    n = max(len(b) for b in bufs)
    out = [0.0] * n
    for b in bufs:
        for i, v in enumerate(b):
            out[i] += v
    return out

def seq(*bufs):
    out = []
    for b in bufs:
        out.extend(b)
    return out

def somar(base, buf, off=0):
    tam = len(base)
    for i, v in enumerate(buf):
        j = off + i
        if j >= tam:
            break
        base[j] += v

def fazer_som(lista):
    a = array("h")
    for v in lista:
        x = int(max(-1.0, min(1.0, v)) * 30000)
        a.append(x)
        if CANAIS == 2:
            a.append(x)
    return pygame.mixer.Sound(buffer=a.tobytes())

def criar_sons():
    S = {}
    S["whoosh"] = fazer_som(ruido(0.12, 0.3))
    S["soco"] = fazer_som(misturar(ruido(0.08, 0.6), tom(150, 0.1, "s", 0.6, 60)))
    S["chute"] = fazer_som(misturar(ruido(0.14, 0.7), tom(110, 0.18, "s", 0.8, 40)))
    S["defesa"] = fazer_som(misturar(tom(1200, 0.12, "q", 0.22, 900), ruido(0.05, 0.3)))
    S["quebrar"] = fazer_som(misturar(ruido(0.4, 0.7), tom(500, 0.4, "q", 0.3, 80)))
    S["pulo"] = fazer_som(tom(250, 0.15, "q", 0.22, 600))
    S["pouso"] = fazer_som(tom(100, 0.06, "s", 0.4, 60))
    S["clique"] = fazer_som(tom(800, 0.04, "q", 0.22))
    S["voz"] = fazer_som(tom(200, 0.035, "q", 0.12))
    S["perfeito"] = fazer_som(seq(tom(1400, 0.07, "q", 0.22), tom(1900, 0.14, "q", 0.22)))
    S["alerta"] = fazer_som(tom(110, 0.5, "q", 0.4, 70))
    S["vitoria"] = fazer_som(seq(*[tom(nota(n), 0.13, "q", 0.28) for n in (3, 7, 10, 15)],
                                 tom(nota(15), 0.4, "q", 0.28)))
    S["derrota"] = fazer_som(seq(*[tom(nota(n), 0.22, "t", 0.4) for n in (0, -2, -4, -9)]))
    return S

ACORDES = {"Am": (-24, [0, 3, 7]), "F": (-28, [-4, 0, 3]), "G": (-26, [-2, 2, 5]),
           "E": (-29, [-5, -1, 2]), "C": (-21, [-9, -5, -2])}
FAIXAS = {
    "menu": dict(prog=["Am", "F", "C", "G"], passo=0.24, lead=[0, None, 1, None, 2, None, 1, None],
                 baixo=[0, None, None, None, 7, None, None, None], bat=False, onda="t",
                 vl=0.30, vb=0.30, oit=12),
    "luta": dict(prog=["Am", "F", "G", "E"], passo=0.13, lead=[0, 1, 2, 1, 3, 2, 1, 2],
                 baixo=[0, 0, 12, 0, 0, 12, 0, 7], bat=True, onda="q", vl=0.15, vb=0.35, oit=0),
    "chefao": dict(prog=["Am", "Am", "F", "E"], passo=0.105, lead=[0, 2, 3, 2, 0, 2, 4, 2],
                   baixo=[0, 0, 0, 12, 0, 0, 12, 0], bat=True, onda="q", vl=0.14, vb=0.38, oit=12),
}

def criar_musicas():
    kick = tom(140, 0.12, "s", 0.5, 45)
    snare = misturar(ruido(0.09, 0.3), tom(200, 0.06, "s", 0.2, 120))
    hat = ruido(0.03, 0.15)
    res = {}
    for nome, c in FAIXAS.items():
        n = int(SR * c["passo"])
        total = n * 8 * len(c["prog"])
        mix = [0.0] * total
        for b, ac in enumerate(c["prog"]):
            raiz, tons = ACORDES[ac]
            for s in range(8):
                off = (b * 8 + s) * n
                idx = c["lead"][s]
                if idx is not None:
                    semi = tons[idx % 3] + 12 * (idx // 3) + c["oit"]
                    somar(mix, tom(nota(semi), c["passo"] * 0.85, c["onda"], c["vl"]), off)
                add = c["baixo"][s]
                if add is not None:
                    somar(mix, tom(nota(raiz + add), c["passo"] * 0.95, "t", c["vb"]), off)
                if c["bat"]:
                    if s in (0, 4):
                        somar(mix, kick, off)
                    if s in (2, 6):
                        somar(mix, snare, off)
                    if s % 2 == 1:
                        somar(mix, hat, off)
        pico = max(abs(v) for v in mix) or 1.0
        if pico > 0.9:
            mix = [v * 0.9 / pico for v in mix]
        res[nome] = fazer_som(mix)
    return res

if audio_ok:
    try:
        tela_real.fill((0, 0, 0))
        _t = fonte_media.render("Carregando...", True, (255, 255, 255))
        tela_real.blit(_t, _t.get_rect(center=(LR // 2, AR // 2)))
        pygame.display.flip()
        SONS = criar_sons()
        MUSICAS = criar_musicas()
        canal_musica = pygame.mixer.Channel(0)
    except Exception:
        audio_ok = False

def tocar(nome, vol=1.0):
    if not (audio_ok and som_ligado):
        return
    s = SONS.get(nome)
    if s:
        try:
            s.set_volume(min(1.0, 0.8 * vol))
            s.play()
        except Exception:
            pass

def aplicar_volume_musica(f=1.0):
    if audio_ok and canal_musica:
        try:
            canal_musica.set_volume(MUS_VOL * f if som_ligado else 0.0)
        except Exception:
            pass

def tocar_musica(nome):
    global musica_atual
    if not audio_ok or musica_atual == nome or nome not in MUSICAS:
        return
    musica_atual = nome
    try:
        canal_musica.stop()
        aplicar_volume_musica(1.0)
        canal_musica.play(MUSICAS[nome], loops=-1)
    except Exception:
        pass

# ---------- ARQUIVOS SALVOS ----------
try:
    PASTA = os.path.dirname(os.path.abspath(__file__))
except NameError:
    PASTA = os.getcwd()
ARQ_RANKING = os.path.join(PASTA, "ranking_luta.json")
ARQ_PERSONAGEM = os.path.join(PASTA, "personagem_luta.json")
ARQ_HAB = os.path.join(PASTA, "habilidades_luta.json")
ARQ_HIST = os.path.join(PASTA, "historia_luta.json")

# ---------- SEU PERSONAGEM (cores e estilos) ----------
CORES_CAMISA = [(220, 50, 50), (60, 120, 230), (60, 180, 90), (240, 200, 40), (240, 140, 40),
                (160, 80, 200), (240, 240, 240), (40, 40, 45), (240, 110, 170)]
CORES_CALCA = [(40, 60, 160), (30, 30, 30), (120, 80, 40), (200, 50, 50), (60, 120, 70),
               (200, 200, 200), (120, 60, 160)]
CORES_FAIXA = [(255, 255, 255), (220, 40, 40), (40, 40, 40), (255, 220, 0), (60, 160, 255),
               (80, 220, 100), (255, 140, 200)]
TONS_PELE = [(240, 200, 160), (255, 224, 189), (198, 134, 66), (141, 85, 36), (90, 56, 37)]
ESTILOS = [("NORMAL", "normal"), ("NINJA", "ninja"), ("ROBO", "robo"),
           ("REI", "rei"), ("DRAGAO", "dragao"), ("SUMO", "sumo")]

OPCOES = [("CAMISA", CORES_CAMISA), ("CALCA", CORES_CALCA), ("FAIXA", CORES_FAIXA),
          ("PELE", TONS_PELE), ("ESTILO", ESTILOS)]

escolha = [0, 0, 0, 0, 0]

nome_jogador = "JHPA"
nome_definido = False

def carregar_personagem():
    global nome_jogador, nome_definido, som_ligado
    try:
        with open(ARQ_PERSONAGEM) as f:
            d = json.load(f)
    except Exception:
        return
    try:
        dados = d["escolha"]
        if len(dados) == len(OPCOES):
            for i, v in enumerate(dados):
                if isinstance(v, int) and 0 <= v < len(OPCOES[i][1]):
                    escolha[i] = v
    except Exception:
        pass
    n = d.get("nome")
    if isinstance(n, str) and n.strip():
        nome_jogador = n.strip()[:10].upper()
        nome_definido = True
    som_ligado = bool(d.get("som", True))

def salvar_personagem():
    try:
        with open(ARQ_PERSONAGEM, "w") as f:
            json.dump({"escolha": escolha, "nome": nome_jogador if nome_definido else "",
                       "som": som_ligado}, f)
    except Exception:
        pass

carregar_personagem()

def cor_de(i):
    return OPCOES[i][1][escolha[i]]

def alternar_som():
    global som_ligado
    som_ligado = not som_ligado
    aplicar_volume_musica(1.0)
    salvar_personagem()
    tocar("clique")

# ---------- MODO HISTORIA (progresso) ----------
hist = {"fase": 0, "completa": False}

def carregar_hist():
    try:
        with open(ARQ_HIST) as f:
            d = json.load(f)
        fase = int(d.get("fase", 0))
        if 0 <= fase < 7:
            hist["fase"] = fase
        hist["completa"] = bool(d.get("completa", False))
    except Exception:
        pass

def salvar_hist():
    try:
        with open(ARQ_HIST, "w") as f:
            json.dump(hist, f)
    except Exception:
        pass

carregar_hist()

# ---------- ARVORE DE HABILIDADES ----------
NOMES_HAB = ["SOCO", "CHUTE", "DEFESA", "AGILIDADE"]
CORES_HAB = [(255, 120, 60), (255, 200, 40), (80, 180, 255), (90, 230, 120)]
CUSTOS = [1, 1, 2, 2, 3]
MAX_NIVEL = 5
PONTOS_INICIAIS = 10
PONTOS_POR_VITORIA = 2

hab = {"pontos": PONTOS_INICIAIS, "niveis": [0, 0, 0, 0]}

def carregar_hab():
    try:
        with open(ARQ_HAB) as f:
            d = json.load(f)
        niveis = d["niveis"]
        pontos = int(d["pontos"])
        if (len(niveis) == 4 and pontos >= 0 and
                all(isinstance(n, int) and 0 <= n <= MAX_NIVEL for n in niveis)):
            hab["niveis"] = niveis
            hab["pontos"] = pontos
    except Exception:
        pass

def salvar_hab():
    try:
        with open(ARQ_HAB, "w") as f:
            json.dump(hab, f)
    except Exception:
        pass

carregar_hab()

def nv(i):
    return hab["niveis"][i]

def f_soco(n):
    return 10 + 2 * n

def f_recarga_soco(n):
    return 14 - n

def f_chute(n):
    return 15 + 3 * n

def f_recarga_chute(n):
    return 22 - 2 * n

def f_vida(n):
    return 100 + 10 * n

def f_guarda(n):
    return 60 + 8 * n             # resistencia da guarda (barra azul)

def f_reducao(n):
    return 4 * n

def f_vel(n):
    return int(round(5 + 0.6 * n))

def f_pulo(n):
    return 4 * n

def vida_maxima():
    return f_vida(nv(2))

def guarda_max():
    return f_guarda(nv(2))

def comprar(i):
    n = nv(i)
    if n >= MAX_NIVEL or hab["pontos"] < CUSTOS[n]:
        return False
    hab["pontos"] -= CUSTOS[n]
    hab["niveis"][i] += 1
    salvar_hab()
    return True

def resetar_hab():
    for n in hab["niveis"]:
        hab["pontos"] += sum(CUSTOS[:n])
    hab["niveis"] = [0, 0, 0, 0]
    salvar_hab()

def efeito(i, n):
    p = min(n + 1, MAX_NIVEL)

    def seta(a, b, suf="", sp=" > "):
        return str(a) + suf + ((sp + str(b) + suf) if n < MAX_NIVEL else "")

    if i == 0:
        return ("Dano " + seta(f_soco(n), f_soco(p)),
                "Recarga " + seta(f_recarga_soco(n), f_recarga_soco(p)))
    if i == 1:
        return ("Dano " + seta(f_chute(n), f_chute(p)),
                "Recarga " + seta(f_recarga_chute(n), f_recarga_chute(p)))
    if i == 2:
        return ("Vida " + seta(f_vida(n), f_vida(p), "", ">") + " Guarda " +
                seta(f_guarda(n), f_guarda(p), "", ">"),
                "Menos dano " + seta(f_reducao(n), f_reducao(p), "%"))
    return ("Velocidade " + seta(f_vel(n), f_vel(p)),
            "Pulo +" + seta(f_pulo(n), f_pulo(p), "%"))

# ---------- RANKING ----------
def carregar_ranking():
    try:
        with open(ARQ_RANKING) as f:
            dados = json.load(f)
        lista = []
        for e in dados.get("melhores", []):
            lista.append([int(e[0]), str(e[1])])
        return lista[:5]
    except Exception:
        return []

melhores = carregar_ranking()

def registrar_sequencia(v):
    entrada = [v, time.strftime("%d/%m")]
    melhores.append(entrada)
    melhores.sort(key=lambda e: e[0], reverse=True)
    del melhores[5:]
    try:
        with open(ARQ_RANKING, "w") as f:
            json.dump({"melhores": melhores}, f)
    except Exception:
        pass
    for i, e in enumerate(melhores):
        if e is entrada:
            return i
    return -1

# ---------- OS PERSONAGENS INIMIGOS ----------
PERSONAGENS = [
    {"nome": "ZECA", "camisa": (60, 80, 220), "calca": (30, 30, 30), "faixa": (220, 40, 40),
     "pele": PELE, "visual": "normal", "vida": 1.0, "vel": 0, "dano": 0, "chute": 0.2, "defesa": 0.0},
    {"nome": "NINJA", "camisa": (35, 35, 50), "calca": (25, 25, 35), "faixa": (220, 40, 40),
     "pele": PELE, "visual": "ninja", "vida": 0.8, "vel": 1, "dano": 0, "chute": 0.5, "defesa": 0.1},
    {"nome": "SUMO", "camisa": (235, 200, 140), "calca": (200, 50, 50), "faixa": (30, 30, 30),
     "pele": (235, 190, 150), "visual": "sumo", "vida": 1.2, "vel": -1, "dano": 1, "chute": 0.1,
     "defesa": 0.0, "largura": 74},
    {"nome": "ROBO", "camisa": (140, 150, 165), "calca": (90, 100, 115), "faixa": (255, 60, 60),
     "pele": (175, 185, 200), "visual": "robo", "vida": 1.2, "vel": 0, "dano": 2, "chute": 0.3, "defesa": 0.2},
]

CHEFOES = [
    {"nome": "REI DO RING", "camisa": (210, 165, 30), "calca": (120, 20, 30), "faixa": (255, 255, 255),
     "pele": PELE, "visual": "rei", "vida": 1.2, "vel": 0, "dano": 0, "chute": 0.2, "defesa": 0.05, "escala": 1.2},
    {"nome": "DRAGAO", "camisa": (30, 140, 60), "calca": (20, 60, 35), "faixa": (255, 200, 0),
     "pele": (70, 180, 90), "visual": "dragao", "vida": 1.3, "vel": 0, "dano": 1, "chute": 0.3,
     "defesa": 0.05, "escala": 1.2},
    {"nome": "GIGANTE", "camisa": (150, 30, 30), "calca": (40, 20, 20), "faixa": (255, 255, 255),
     "pele": (230, 170, 130), "visual": "normal", "vida": 1.4, "vel": 0, "dano": 1, "chute": 0.2,
     "defesa": 0.1, "escala": 1.3},
]

MESTRE = {"camisa": (230, 120, 30), "calca": (50, 50, 60), "faixa": (255, 255, 255),
          "pele": (225, 180, 140)}

# Habilidades especiais das escolas (classes de luta).
HABILIDADES_ESCOLAS = {
    "capoeira": "GINGA: esquiva de 25% dos golpes do jogador.",
    "karate": "GOLPE FORTE: ataques especiais causam +6 de dano.",
    "boxe": "COMBINACAO: ataques mais frequentes e +4 de dano.",
    "muaythai": "JOELHADA: chutes especiais causam +7 de dano.",
    "judo": "AGARRAO: defesa alta; prende por 1 segundo e tira 5 de vida.",
    "ninja": "PASSO SOMBRIO: esquiva de 18% dos golpes do jogador.",
    "supremo": "RAJADA: ataques especiais causam +8 de dano.",
}


def montar_inimigo(p, nivel, chefao):
    e = p.get("escala", 1.0)
    w = int(p.get("largura", 50) * e)
    estilo = p.get("estilo", "base")
    # Cada mestre tem um comportamento e atributos próprios.
    ajuste = {
        "capoeira": {"vel": 1.25, "dano": 0.95, "defesa": 0.85, "espera": 0.90, "chute": 0.95, "guarda": 0.90},
        "karate":   {"vel": 1.00, "dano": 1.30, "defesa": 1.05, "espera": 1.05, "chute": 0.75, "guarda": 1.10},
        "boxe":     {"vel": 1.30, "dano": 0.90, "defesa": 0.90, "espera": 0.68, "chute": 0.05, "guarda": 0.90},
        "muaythai": {"vel": 1.05, "dano": 1.20, "defesa": 0.85, "espera": 0.90, "chute": 0.85, "guarda": 0.95},
        "judo":     {"vel": 0.62, "dano": 0.90, "defesa": 1.90, "espera": 1.15, "chute": 0.10, "guarda": 1.85},
        "ninja":    {"vel": 1.65, "dano": 0.95, "defesa": 0.85, "espera": 0.72, "chute": 0.65, "guarda": 0.85},
        "supremo":  {"vel": 1.18, "dano": 1.25, "defesa": 1.35, "espera": 0.78, "chute": 0.55, "guarda": 1.40},
    }.get(estilo, {"vel": 1, "dano": 1, "defesa": 1, "espera": 1, "chute": 1, "guarda": 1})
    return {
        "nome": p["nome"], "estilo": estilo, "chefao": chefao, "visual": p["visual"],
        "camisa": p["camisa"], "calca": p["calca"], "faixa": p["faixa"], "pele": p["pele"],
        "escala": e, "w": w, "h": int(80 * e),
        "vida": int((100 + 20 * (nivel - 1)) * p["vida"]),
        "vel": max(1, min(5, int(round((2 + (nivel - 1) // 2 + p["vel"]) * ajuste["vel"])))),
        "dano": min(24, int((10 + 2 * (nivel - 1) + p["dano"] - (3 if chefao else 0)) * ajuste["dano"])),
        "espera": max(28, int(((70 - 3 * (nivel - 1)) if chefao else (60 - 4 * (nivel - 1))) * ajuste["espera"])),
        "chance_chute": max(0.02, min(0.98, p["chute"] * ajuste["chute"])),
        "chance_defesa": min(0.82, max(0.03, (0.1 + 0.05 * (nivel - 1) + p["defesa"]) * ajuste["defesa"])),
        "guarda": int((30 + 6 * (nivel - 1)) * (1.4 if chefao else 1.0) * ajuste["guarda"]),   # barra de guarda
        "parar": 55 + w // 2,
    }

def stats_inimigo(luta):
    chefao = luta % 5 == 0
    if chefao:
        p = CHEFOES[(luta // 5 - 1) % len(CHEFOES)]
    else:
        p = PERSONAGENS[(luta - luta // 5 - 1) % len(PERSONAGENS)]
    return montar_inimigo(p, luta, chefao)

# ---------- MODO HISTORIA: 7 FASES ----------
INTRO = [
    ("MESTRE", "Ei, voce ai! Chegue mais perto..."),
    ("MESTRE", "Eu sou o MESTRE KAIO, o maior lutador desta cidade."),
    ("MESTRE", "Dizem que voce quer ser o campeao do ring."),
    ("MESTRE", "Antes de comecar... qual e o seu nome, jovem lutador?"),
]
POS_NOME = [
    ("MESTRE", "{nome}... gostei! Um nome forte pra um futuro campeao."),
    ("{nome}", "Obrigado, Mestre! Estou pronto pra treinar!"),
    ("MESTRE", "Entao va ao MODO HISTORIA. Sao 7 fases e eu vou te guiar em cada uma."),
    ("MESTRE", "No MODO INFINITO voce testa quantas vitorias seguidas aguenta. Boa sorte!"),
]

BONUS_HISTORIA = 5

# passos do tutorial da fase 1: (texto, meta)
TUT_PASSOS = [
    ("Use as setas < > pra andar", 150),
    ("Aperte PULO 2 vezes", 2),
    ("Chegue perto do ZECA: 3 SOCOS", 3),
    ("Agora 2 CHUTES (batem mais forte)", 2),
    ("Segure DEFESA por 2 segundos", 90),
]
TUT_BTNS = [("<", ">"), ("PULO",), ("SOCO",), ("CHUTE",), ("DEFESA",)]
tut_ativo = False
tut_etapa = 0
tut_prog = 0
painel_tut = pygame.Surface((470, 62), pygame.SRCALPHA)
painel_tut.fill((0, 0, 30, 190))

# ---------- LUTA DO JHPA: A SIMULACAO DO CRIADOR ----------
# Perfis exclusivos da historia. O modo infinito continua com os inimigos originais.
PERFIS_HISTORIA = [
    {"nome": "MESTRA LU", "estilo": "capoeira", "camisa": (35, 155, 95), "calca": (35, 45, 55), "faixa": (255, 220, 70),
     "pele": (225, 175, 135), "visual": "normal", "vida": 1.0, "vel": 0, "dano": 0, "chute": 0.35, "defesa": 0.05},
    {"nome": "SENSEI KEN", "estilo": "karate", "camisa": (190, 45, 45), "calca": (35, 35, 40), "faixa": (245, 245, 245),
     "pele": (225, 180, 145), "visual": "normal", "vida": 1.05, "vel": 0, "dano": 1, "chute": 0.25, "defesa": 0.12},
    {"nome": "COACH MAX", "estilo": "boxe", "camisa": (45, 95, 190), "calca": (30, 30, 40), "faixa": (230, 210, 70),
     "pele": (190, 135, 100), "visual": "normal", "vida": 1.1, "vel": 1, "dano": 1, "chute": 0.1, "defesa": 0.08},
    {"nome": "KRU THAI", "estilo": "muaythai", "camisa": (180, 100, 35), "calca": (55, 35, 30), "faixa": (245, 220, 170),
     "pele": (160, 105, 75), "visual": "normal", "vida": 1.15, "vel": 1, "dano": 2, "chute": 0.4, "defesa": 0.1},
    {"nome": "PROFESSORA BIA", "estilo": "judo", "camisa": (130, 65, 170), "calca": (35, 35, 55), "faixa": (245, 245, 245),
     "pele": (225, 180, 145), "visual": "normal", "vida": 1.2, "vel": 0, "dano": 1, "chute": 0.2, "defesa": 0.25},
    {"nome": "MESTRE SOMBRA", "estilo": "ninja", "camisa": (35, 35, 55), "calca": (15, 15, 25), "faixa": (190, 40, 55),
     "pele": (190, 155, 130), "visual": "ninja", "vida": 1.25, "vel": 2, "dano": 2, "chute": 0.5, "defesa": 0.18},
    {"nome": "O CRIADOR", "estilo": "supremo", "camisa": (125, 145, 165), "calca": (55, 65, 80), "faixa": (255, 65, 65),
     "pele": (175, 185, 200), "visual": "robo", "vida": 1.65, "vel": 1, "dano": 3, "chute": 0.45, "defesa": 0.3, "escala": 1.45},
]

INTRO = [
    ("MESTRE", "Ei, voce ai! Chegue mais perto..."),
    ("MESTRE", "Eu sou o MESTRE KAIO, o maior lutador desta cidade."),
    ("MESTRE", "Dizem que voce quer ser o campeao do ring."),
    ("MESTRE", "Antes de comecar... qual e o seu nome, jovem lutador?"),
]
POS_NOME = [
    ("MESTRE", "{nome}... gostei! Um nome forte pra um futuro campeao."),
    ("{nome}", "Obrigado, Mestre! Estou pronto pra treinar!"),
    ("MESTRE", "Entao va ao MODO HISTORIA. Sao 7 fases e eu vou te guiar ate o Criador."),
    ("MESTRE", "No MODO INFINITO voce testa quantas vitorias seguidas aguenta. Boa sorte!"),
]

BONUS_HISTORIA = 5

# O tutorial original de controles continua ativo na primeira fase.
TUT_PASSOS = [
    ("Use as setas < > pra andar", 150),
    ("Aperte PULO 2 vezes", 2),
    ("Chegue perto da MESTRA LU: 3 SOCOS", 3),
    ("Agora 2 CHUTES (batem mais forte)", 2),
    ("Segure DEFESA por 2 segundos", 90),
]
TUT_BTNS = [("<", ">"), ("PULO",), ("SOCO",), ("CHUTE",), ("DEFESA",)]
tut_ativo = False
tut_etapa = 0
tut_prog = 0
painel_tut = pygame.Surface((470, 62), pygame.SRCALPHA)
painel_tut.fill((0, 0, 30, 190))

HISTORIA = [
    {"perfil": PERFIS_HISTORIA[0], "nivel": 1, "chefao": False,
     "dica": "Use SOCO e CHUTE. Desvie com PULO.",
     "pre": [("MESTRE", "{nome}, voce chegou. A escola do seu tio, Punho do Amanhecer, esta vazia..."),
             ("MESTRE", "Olha este bilhete: 'SEU TIO ESTA COMIGO. VENCA MINHAS 6 ESCOLAS. - O CRIADOR'."),
             ("{nome}", "O CRIADOR? Quem e esse? Eu vou salvar meu tio!"),
             ("MESTRE", "A primeira escola e a CAPOEIRA. Primeiro vença os capangas, depois a Mestra Lu."),
             ("MESTRE", "Vai la, {nome}. Mostra do que voce e capaz!")],
     "pos": [("MESTRE", "Voce venceu a Capoeira! Aprendeu o CHUTE GIRATORIO."),
             ("MESTRE", "Mas voce viu? A Mestra Lu sumiu no ar quando voce venceu. Estranho...")]},
    {"perfil": PERFIS_HISTORIA[1], "nivel": 2, "chefao": False,
     "dica": "Defenda os golpes e contra-ataque quando o Sensei Ken abrir a guarda.",
     "pre": [("MESTRE", "Segunda escola: KARATE. Derrote os capangas e depois enfrente o Sensei Ken."),
             ("SENSEI KEN", "Voce luta bem... pra alguem que nem existe."),
             ("{nome}", "O que voce quer dizer com isso?"),
             ("SENSEI KEN", "Nada. Venha. Mostre sua forca.")],
     "pos": [("SENSEI KEN", "Voce venceu. Aprendeu o SOCO CERTO."),
             ("{nome}", "O que ele quis dizer com 'nem existe'?")]},
    {"perfil": PERFIS_HISTORIA[2], "nivel": 3, "chefao": False,
     "dica": "Misture socos e chutes para pressionar o adversario.",
     "pre": [("MESTRE", "Terceira escola: BOXE. Passe pelos capangas antes de encarar o Coach Max."),
             ("COACH MAX", "Aqui nao tem chute, garoto. E soco, soco e soco!"),
             ("{nome}", "Entao vou usar chute!")],
     "pos": [("COACH MAX", "Boa! Voce aprendeu o COMBO RAPIDO."),
             ("{nome}", "Mestre, o ringue piscou igual tela de celular..."),
             ("MESTRE", "Eu vi tambem. Tem algo muito errado aqui...")]},
    {"perfil": PERFIS_HISTORIA[3], "nivel": 4, "chefao": False,
     "dica": "Defenda na hora do golpe e aproveite para contra-atacar.",
     "pre": [("MESTRE", "Quarta escola: MUAY THAI. Os capangas protegem a Kru Thai!"),
             ("KRU THAI", "Voce ja percebeu que nunca sente fome aqui?"),
             ("{nome}", "Como assim? Eu... nunca parei pra pensar..."),
             ("KRU THAI", "Lute. Depois voce entende.")],
     "pos": [("KRU THAI", "Voce aprendeu a JOELHADA. Ela quebra a guarda muito rapido."),
             ("{nome}", "Eu nao sinto fome, nao sinto sede... onde eu estou?")]},
    {"perfil": PERFIS_HISTORIA[4], "nivel": 5, "chefao": True,
     "dica": "A Professora Bia e lenta, mas tem defesa alta e pode agarrar voce. Mantenha distancia e ataque depois do golpe dela.",
     "pre": [("MESTRE", "Quinta escola: JUDO. Vença os capangas para chegar ate a Professora Bia."),
             ("PROFESSORA BIA", "Se voce vencer, eu te entrego um segredo."),
             ("{nome}", "Eu vou vencer! Pelo meu tio!")],
     "pos": [("PROFESSORA BIA", "Voce venceu. Aprendeu a DEFESA PERFEITA."),
             ("PROFESSORA BIA", "Toma. O codigo e: 101010. Procure o CRIADOR."),
             ("{nome}", "101010... isso parece codigo de computador!")]},
    {"perfil": PERFIS_HISTORIA[5], "nivel": 6, "chefao": True,
     "dica": "Use tudo que aprendeu. O Mestre Sombra e rapido!",
     "pre": [("MESTRE", "Ultima escola: NINJA. Vença os capangas e encontre o Mestre Sombra."),
             ("MESTRE SOMBRA", "Voce esta perto, {nome}. Muito perto da verdade."),
             ("{nome}", "Me fala onde esta meu tio!"),
             ("MESTRE SOMBRA", "Venca-me primeiro.")],
     "pos": [("MESTRE SOMBRA", "Voce aprendeu o PULO DUPLO."),
             ("MESTRE SOMBRA", "SEU TIO NAO FOI SEQUESTRADO. ELE TE ENTREGOU."),
             ("{nome}", "O QUE? Meu tio... me entregou?")]},
    {"perfil": PERFIS_HISTORIA[6], "nivel": 7, "chefao": True,
     "dica": "O CRIADOR sabe lutar. Use defesa e contra-ataque!",
     "pre": [("O CRIADOR", "Finalmente voce chegou, {nome}."),
             ("{nome}", "Onde esta meu tio? Devolve ele!"),
             ("O CRIADOR", "Seu tio esta bem. Ele esta vendo tudo. Sempre esteve."),
             ("O CRIADOR", "Eu criei este mundo. Criei as escolas. Criei os mestres."),
             ("O CRIADOR", "Tudo para treinar voce. O lutador perfeito."),
             ("{nome}", "Entao... tudo era mentira?"),
             ("O CRIADOR", "Nao era mentira. Era uma SIMULACAO. E voce passou em tudo."),
             ("O CRIADOR", "Agora, me venca. E voce vai acordar.")],
     "pos": [("{nome}", "Eu... eu venci!"),
             ("O CRIADOR", "SIMULACAO ENCERRADA. PARABENS, JHPA. VOCE E O LUTADOR PERFEITO."),
             ("TIO BETO", "{nome}! Meu sobrinho! Me desculpa!"),
             ("{nome}", "TIO! Voce esta vivo!"),
             ("TIO BETO", "Eu pedi pro CRIADOR criar essa simulacao. Eu queria que voce ficasse forte."),
             ("TIO BETO", "Eu sabia que voce so ficaria forte de verdade se lutasse por alguem que ama."),
             ("TIO BETO", "Voce lutou por mim. E venceu. Voce e o maior lutador da Escola Punho do Amanhecer."),
             ("{nome}", "Tio... eu te amo. Vamos pra casa?"),
             ("TIO BETO", "Vamos. E amanha, a gente treina de verdade. Sem simulacao.")]},
]

def stats_historia(f, capanga=False):
    fase = HISTORIA[f]
    perfil = dict(fase["perfil"])
    if capanga:
        perfil["nome"] = "CAPANGA " + perfil["estilo"].upper()
        perfil["vida"] = max(0.65, perfil.get("vida", 1.0) * 0.62)
        perfil["dano"] = max(0, perfil.get("dano", 1) - 1)
        perfil["defesa"] = max(0.0, perfil.get("defesa", 0.0) * 0.55)
        perfil["vel"] = max(0, perfil.get("vel", 0) - 1)
    return montar_inimigo(perfil, fase["nivel"], False if capanga else fase["chefao"])

# ---------- FUNDO ----------
JANELAS = []

def criar_fundo():
    f = pygame.Surface((LARGURA, ALTURA))
    k = LARGURA / 800
    for y in range(CHAO):
        t = y / CHAO
        cor = (int(40 + 215 * t), int(60 + 100 * t), int(140 - 40 * t))
        pygame.draw.line(f, cor, (0, y), (LARGURA, y))
    pygame.draw.circle(f, (255, 230, 120), (int(620 * k), 200), 50)
    pygame.draw.polygon(f, (90, 70, 120), [(0, CHAO), (int(120 * k), 170), (int(260 * k), CHAO)])
    pygame.draw.polygon(f, (70, 55, 100), [(int(180 * k), CHAO), (int(380 * k), 130), (int(560 * k), CHAO)])
    pygame.draw.polygon(f, (90, 70, 120), [(int(480 * k), CHAO), (int(660 * k), 180), (LARGURA, CHAO)])
    predios = [(20, 60, 90), (100, 50, 60), (300, 70, 110),
               (420, 55, 70), (560, 65, 100), (700, 60, 80)]
    for x, w, h in predios:
        x = int(x * k)
        pygame.draw.rect(f, (40, 35, 70), (x, CHAO - h, w, h))
        for wy in range(CHAO - h + 10, CHAO - 10, 20):
            for wx in (x + 10, x + w - 20):
                pygame.draw.rect(f, (255, 220, 100), (wx, wy, 8, 10))
                JANELAS.append((wx, wy))
    pygame.draw.rect(f, (120, 90, 60), (0, CHAO, LARGURA, ALTURA - CHAO))
    pygame.draw.rect(f, (80, 60, 40), (0, CHAO, LARGURA, 6))
    for x in range(0, LARGURA, 80):
        pygame.draw.line(f, (100, 75, 50), (x, CHAO), (x - 20, ALTURA), 2)
    return f

fundo = criar_fundo()
SOL_X = int(620 * LARGURA / 800)

escuro = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)
escuro.fill((0, 0, 0, 170))
escuro_leve = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)
escuro_leve.fill((0, 0, 20, 90))
cortina = pygame.Surface((LARGURA, ALTURA))
cortina.fill((0, 0, 0))
vermelho = pygame.Surface((LARGURA, ALTURA))
vermelho.fill((170, 20, 20))

brilho = pygame.Surface((220, 220), pygame.SRCALPHA)
for _r in range(110, 0, -6):
    pygame.draw.circle(brilho, (255, 220, 120, int(90 * (1 - _r / 110)) + 4), (110, 110), _r)

PASSAROS = [[random.uniform(0, LARGURA), random.uniform(40, 150), random.uniform(0.6, 1.4),
             random.uniform(0, 6)] for _ in range(4)]
FOLHAS = [[random.uniform(0, LARGURA), random.uniform(0, ALTURA), random.uniform(0.4, 1.1),
           random.uniform(0, 6)] for _ in range(16)]

def desenhar_nuvem(x, y):
    pygame.draw.circle(tela, (255, 230, 230), (int(x), y), 18)
    pygame.draw.circle(tela, (255, 230, 230), (int(x) + 20, y - 8), 22)
    pygame.draw.circle(tela, (255, 230, 230), (int(x) + 42, y), 18)

def desenhar_fundo_animado(chefao=False):
    # fundo com sol pulsando, nuvens, passaros, folhas e janelas piscando
    t = pygame.time.get_ticks()
    tela.blit(fundo, (0, 0))
    brilho.set_alpha(int(150 + 90 * math.sin(t * 0.002)))
    tela.blit(brilho, (SOL_X - 110, 200 - 110))
    for i, (vel, yy, off) in enumerate(((0.012, 60, 0), (0.008, 110, 400), (0.016, 30, 700))):
        desenhar_nuvem((t * vel + off) % (LARGURA + 200) - 100, yy)
    for i, (wx, wy) in enumerate(JANELAS):
        if ((t // 1300) + i * 13) % 6 == 0:
            pygame.draw.rect(tela, (40, 35, 70), (wx, wy, 8, 10))
    for b in PASSAROS:
        b[0] += b[2]
        if b[0] > LARGURA + 20:
            b[0] = -20
            b[1] = random.uniform(40, 150)
        asa = math.sin(t * 0.012 + b[3]) * 5
        pygame.draw.lines(tela, (30, 25, 50), False,
                          [(b[0] - 8, b[1] + asa), (b[0], b[1]), (b[0] + 8, b[1] + asa)], 2)
    for fo in FOLHAS:
        fo[1] += fo[2]
        fo[0] += 0.6 + math.sin(t * 0.003 + fo[3]) * 0.5
        if fo[1] > ALTURA:
            fo[1] = -5
            fo[0] = random.uniform(0, LARGURA)
        if fo[0] > LARGURA:
            fo[0] = 0
        pygame.draw.circle(tela, (255, 170, 190), (int(fo[0]), int(fo[1])), 2)
    if chefao:
        vermelho.set_alpha(int(30 + 25 * math.sin(t * 0.004)))
        tela.blit(vermelho, (0, 0))

def texto_centro(txt, fnt, cor, y):
    t = fnt.render(txt, True, cor)
    tela.blit(t, t.get_rect(center=(LARGURA // 2, y)))

def texto_sombra(txt, fnt, cor, y):
    s = fnt.render(txt, True, (0, 0, 0))
    t = fnt.render(txt, True, cor)
    r = t.get_rect(center=(LARGURA // 2, y))
    tela.blit(s, (r.x + 2, r.y + 2))
    tela.blit(t, r)

def desenhar_botao(rect, txt, fnt=None, destaque=False):
    cor = (255, 220, 0) if destaque else (230, 230, 230)
    pygame.draw.rect(tela, (50, 50, 80), rect, border_radius=12)
    pygame.draw.rect(tela, cor, rect, 3, border_radius=12)
    t = (fnt or fonte_pequena).render(txt, True, (255, 255, 255))
    tela.blit(t, t.get_rect(center=rect.center))

def quebrar_texto(txt, fnt, larg):
    linhas = []
    atual = ""
    for p in txt.split():
        teste = (atual + " " + p).strip()
        if fnt.size(teste)[0] <= larg:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas

# ---------- LUTADOR ----------
def clarear(c, k):
    return (int(c[0] + (255 - c[0]) * k), int(c[1] + (255 - c[1]) * k), int(c[2] + (255 - c[2]) * k))

# estado: "normal", "soco", "chute", "defesa" ou "tonto" (guarda quebrada)
# prog = 0..1 progresso do golpe (o braco estica e volta), flash = brilho ao levar dano
def desenhar_lutador(rect, camisa, calca, faixa, pele, visual, direcao, estado, andando, e, alcance,
                     prog=0.5, flash=0.0):
    if flash > 0:
        camisa, calca, faixa, pele = (clarear(c, flash) for c in (camisa, calca, faixa, pele))
    t = pygame.time.get_ticks()
    cx = rect.centerx
    y = rect.y

    def S(v):
        return max(1, int(v * e))

    if estado == "tonto":
        cx += int(math.sin(t * 0.01) * 3 * e)
    swing = int(math.sin(t * 0.02) * 6 * e) if andando else 0
    if andando:
        bob = -int(abs(math.sin(t * 0.02)) * 3 * e)
    elif estado in ("normal", "defesa"):
        bob = int(math.sin(t * 0.005) * 2 * e)     # respirando
    else:
        bob = 0
    yt = y + bob
    ext = math.sin((max(0.0, min(1.0, prog)) ** 0.5) * math.pi)
    alc = int(alcance * (0.3 + 0.7 * ext))
    bw = rect.width // 2 - 2 if visual == "sumo" else S(15)

    # pernas
    if estado == "chute":
        pygame.draw.rect(tela, calca, (cx - S(6), y + S(55), S(12), S(25)))
        ponta = (cx + direcao * S(alc + 20), y + S(60))
        pygame.draw.line(tela, calca, (cx, y + S(58)), ponta, S(12))
        pygame.draw.circle(tela, (240, 240, 240), ponta, S(7))
        pygame.draw.rect(tela, (240, 240, 240), (cx - S(6) + S(2) * direcao, y + S(75), S(14), S(5)))
    else:
        afasta = S(4) if estado == "defesa" else 0
        for lado in (-1, 1):
            px = cx + lado * (S(7) + afasta) - S(6) + (swing * -lado)
            pygame.draw.rect(tela, calca, (px, y + S(55), S(12), S(25)))
            pygame.draw.rect(tela, (240, 240, 240), (px + S(2) * direcao, y + S(75), S(14), S(5)))

    # braco de tras
    pygame.draw.line(tela, pele, (cx, yt + S(36)), (cx - direcao * S(10), yt + S(52)), S(8))

    # corpo e cinto
    pygame.draw.rect(tela, camisa, (cx - bw, yt + S(28), bw * 2, S(30)), border_radius=6)
    if visual == "sumo":
        pygame.draw.rect(tela, calca, (cx - bw, yt + S(46), bw * 2, S(11)))
    else:
        pygame.draw.rect(tela, (20, 20, 20), (cx - bw, yt + S(52), bw * 2, S(5)))

    # cabeca
    hx, hy, hr = cx, yt + S(14), S(14)
    olho = (hx + direcao * S(6), hy)
    if visual == "robo":
        pygame.draw.rect(tela, pele, (hx - hr, hy - hr, hr * 2, hr * 2), border_radius=4)
        pygame.draw.rect(tela, (255, 40, 40), (olho[0] - S(4), hy - S(3), S(8), S(5)))
        pygame.draw.line(tela, (60, 60, 60), (hx, hy - hr), (hx, hy - hr - S(8)), 2)
        pygame.draw.circle(tela, (255, 60, 60), (hx, hy - hr - S(8)), S(3))
    elif visual == "ninja":
        pygame.draw.circle(tela, camisa, (hx, hy), hr)
        pygame.draw.rect(tela, pele, (hx - hr + S(2), hy - S(4), hr * 2 - S(4), S(8)))
        pygame.draw.rect(tela, faixa, (hx - direcao * S(18), hy - S(4), S(12), S(4)))
        pygame.draw.circle(tela, (0, 0, 0), olho, max(2, S(2)))
    elif visual == "mestre":
        pygame.draw.circle(tela, pele, (hx, hy), hr)
        branco = (235, 235, 235)
        pygame.draw.circle(tela, branco, (hx - hr + S(2), hy - S(2)), S(5))
        pygame.draw.circle(tela, branco, (hx + hr - S(2), hy - S(2)), S(5))
        pygame.draw.polygon(tela, branco, [(hx - hr + S(2), hy + S(3)), (hx + hr - S(2), hy + S(3)),
                                           (hx + direcao * S(3), hy + hr + S(12))])
        pygame.draw.line(tela, branco, (olho[0] - S(4), hy - S(5)), (olho[0] + S(4), hy - S(5)), max(1, S(2)))
        pygame.draw.circle(tela, (0, 0, 0), olho, max(2, S(2)))
    else:
        pygame.draw.circle(tela, pele, (hx, hy), hr)
        if visual == "sumo":
            pygame.draw.circle(tela, (30, 30, 30), (hx, hy - hr - S(2)), S(6))
        elif visual == "rei":
            pygame.draw.polygon(tela, (255, 215, 0), [
                (hx - hr, hy - hr + S(3)), (hx - hr, hy - hr - S(8)), (hx - S(7), hy - hr - S(2)),
                (hx, hy - hr - S(10)), (hx + S(7), hy - hr - S(2)), (hx + hr, hy - hr - S(8)),
                (hx + hr, hy - hr + S(3))])
        elif visual == "dragao":
            for lado in (-1, 1):
                pygame.draw.polygon(tela, (240, 230, 200), [
                    (hx + lado * S(10), hy - hr + S(3)), (hx + lado * S(15), hy - hr - S(11)),
                    (hx + lado * S(4), hy - hr)])
            pygame.draw.rect(tela, faixa, (hx - hr, hy - S(8), hr * 2, S(5)))
        else:
            pygame.draw.rect(tela, faixa, (hx - hr, hy - S(8), hr * 2, S(6)))
        pygame.draw.circle(tela, (0, 0, 0), olho, max(2, S(2)))

    # estrelinhas girando quando esta tonto
    if estado == "tonto":
        for k in range(3):
            a = t * 0.008 + k * 2.094
            sx = hx + int(math.cos(a) * S(16))
            sy = hy - hr - S(8) + int(math.sin(a) * S(4))
            pygame.draw.circle(tela, (255, 230, 60), (sx, sy), max(2, S(3)))
            pygame.draw.circle(tela, (255, 255, 255), (sx, sy), max(1, S(1)))

    # braco da frente
    if estado == "soco":
        ponta = (cx + direcao * S(alc), yt + S(30))
        pygame.draw.line(tela, pele, (cx, yt + S(36)), ponta, S(8))
        pygame.draw.circle(tela, (200, 30, 30), ponta, S(8))
    elif estado == "defesa":
        ponta = (cx + direcao * S(16), yt + S(20))
        pygame.draw.line(tela, pele, (cx, yt + S(36)), ponta, S(8))
        pygame.draw.circle(tela, (200, 30, 30), ponta, S(8))
        pygame.draw.ellipse(tela, (120, 200, 255),
                            (cx + direcao * S(16) - S(9), yt + S(4), S(18), S(52)), 3)
    else:
        caido = S(6) if estado == "tonto" else 0
        ponta = (cx + direcao * S(14), yt + S(48) + caido)
        pygame.draw.line(tela, pele, (cx, yt + S(36)), ponta, S(8))
        pygame.draw.circle(tela, (200, 30, 30), ponta, S(7))

def desenhar_meu_lutador(rect, direcao, estado, andando, e, prog=None, flash=0.0):
    if prog is None:
        prog = (pygame.time.get_ticks() % 900) / 900.0
    desenhar_lutador(rect, cor_de(0), cor_de(1), cor_de(2), cor_de(3), cor_de(4)[1],
                     direcao, estado, andando, e, 65, prog, flash)

def pose_de_exibicao():
    return ("normal", "soco", "chute", "defesa")[(pygame.time.get_ticks() // 900) % 4]

# ---------- JOGO ----------
jogador = pygame.Rect(100, CHAO - 80, 50, 80)
vel_y = 0
no_chao = True
direcao = 1
soco_tempo = 0
chute_tempo = 0
soco_total = 14
chute_total = 22
defendendo = False
defesa_tempo = 0              # ha quantos quadros esta defendendo (defesa perfeita)
vida_jogador = vida_maxima()
guarda = float(guarda_max())
guarda_quebrada = 0           # quadros tonto (guarda quebrada)
jog_flash = 0
jog_knock = 0.0

vitorias = 0
luta_atual = 1
modo_historia = False
fase_hist = 0
historia_onda = 0  # 0 = capanga; 1 = mestre da fase
modo_luta_rapida = False
ini = stats_inimigo(luta_atual)
inimigo = pygame.Rect(500, CHAO - 80, 50, 80)

def posicionar_inimigo():
    inimigo.size = (ini["w"], ini["h"])
    inimigo.bottomleft = (500, CHAO)

posicionar_inimigo()
vida_inimigo = ini["vida"]
ini_guarda = float(ini["guarda"])
ini_quebrado = 0
ini_flash = 0
ini_knock = 0.0
ataque_espera = ini["espera"]
ataque_visivel = 0
ataque_total = 15
ataque_tipo = "soco"
ini_defesa_tempo = 0
jog_agarrado = 0
ini_agarrar_cd = 0
area_ataque_ini = pygame.Rect(0, 0, 0, 0)
dir_inimigo = -1

faiscas = []
particulas = []           # [x, y, vx, vy, vida, cor, raio, vida_max]
numeros = []              # [x, y, texto, vida, cor, grande]
aviso_tempo = 120
dica_tempo = 0
hitstop = 0
shake = 0
fade = 0
combo = 0
combo_tempo = 0
combo_pop = 0
lag_jog = float(vida_jogador)
lag_ini = float(vida_inimigo)

pausado = False
resultado_registrado = False
derrota = False
ultima_sequencia = 0
idx_ultimo = -1
fim_contador = 0

modo = "menu"             # menu, mapa, rapida_escolha, personagem, habilidades, jogo, dialogo, nome
volta_modo = "menu"

# dialogo
dial_linhas = []
dial_i = 0
dial_char = 0.0
dial_depois = "menu"
dial_t = 0
dial_jog = True

# nome
nome_digitado = ""
nome_primeira = False

toques = {}
usa_dedos = False

def apertado(rect):
    for p in toques.values():
        if rect.collidepoint(p):
            return True
    return False

# ---------- FUNCOES DE EFEITOS ----------
def ir_para(m):
    global modo, fade
    modo = m
    fade = 255
    toques.clear()

def faisca(pos, cor):
    faiscas.append([pos[0], pos[1], 14, cor])

def poeira(x, y, n=5):
    for _ in range(n):
        particulas.append([x + random.uniform(-10, 10), y, random.uniform(-1.2, 1.2),
                           random.uniform(-1.5, -0.3), 18, (200, 180, 150), 3, 18])

def efeito_impacto(pos, cor, txt, forte):
    global hitstop, shake
    for _ in range(14 if forte else 8):
        a = random.uniform(0, 6.283)
        v = random.uniform(1.5, 5)
        vida = random.randint(12, 24)
        particulas.append([pos[0], pos[1], math.cos(a) * v, math.sin(a) * v - 1, vida, cor,
                           random.randint(2, 4), vida])
    faisca(pos, cor)
    numeros.append([pos[0], pos[1] - 10, txt, 40, cor, 0])
    hitstop = max(hitstop, 4 if forte else 2)
    shake = max(shake, 6 if forte else 3)

def explosao(pos, cor, n=18):
    for _ in range(n):
        a = random.uniform(0, 6.283)
        v = random.uniform(2, 6)
        particulas.append([pos[0], pos[1], math.cos(a) * v, math.sin(a) * v - 1, 28, cor,
                           random.randint(2, 5), 28])

def quebrar_guarda_inimigo():
    global ini_guarda, ini_quebrado, ini_defesa_tempo, ataque_espera, ataque_visivel, hitstop, shake
    ini_guarda = 0.0
    ini_quebrado = 100
    ini_defesa_tempo = 0
    ataque_visivel = 0
    ataque_espera = 45
    hitstop = max(hitstop, 8)
    shake = max(shake, 8)
    numeros.append([inimigo.centerx, inimigo.y - 10, "GUARDA QUEBRADA!", 70, (255, 220, 0), 1])
    explosao(inimigo.center, (120, 200, 255))
    tocar("quebrar")

def quebrar_guarda_jogador():
    global guarda, guarda_quebrada, defendendo, hitstop, shake
    guarda = 0.0
    guarda_quebrada = 70
    defendendo = False
    hitstop = max(hitstop, 8)
    shake = max(shake, 8)
    numeros.append([jogador.centerx, jogador.y - 10, "GUARDA QUEBRADA!", 70, (255, 90, 60), 1])
    explosao(jogador.center, (255, 120, 80))
    tocar("quebrar")

def tut_dummy():
    # True enquanto o ZECA e so um boneco de treino (nao ataca nem anda)
    return tut_ativo and tut_etapa < len(TUT_PASSOS)

def iniciar_luta_do_tutorial():
    global tut_etapa, tut_prog, vida_inimigo, ini_guarda, ini_quebrado, ataque_espera, dica_tempo
    tut_etapa = len(TUT_PASSOS)
    tut_prog = 0
    vida_inimigo = ini["vida"]
    ini_guarda = float(ini["guarda"])
    ini_quebrado = 0
    ataque_espera = 60
    dica_tempo = 300
    numeros.append([LARGURA // 2, 130, "AGORA E PRA VALER!", 80, (255, 220, 0), 1])
    tocar("alerta")

def avancar_tutorial():
    global tut_etapa, tut_prog
    if not tut_dummy():
        return
    if tut_prog >= TUT_PASSOS[tut_etapa][1]:
        tocar("perfeito")
        numeros.append([jogador.centerx, jogador.y - 20, "OK!", 45, (120, 255, 140), 1])
        tut_etapa += 1
        tut_prog = 0
        if tut_etapa >= len(TUT_PASSOS):
            iniciar_luta_do_tutorial()

def contar_combo():
    global combo, combo_tempo, combo_pop
    combo += 1
    combo_tempo = 100
    combo_pop = 10

def golpe_no_inimigo(dano, tipo, pos, dir_golpe):
    global vida_inimigo, ini_defesa_tempo, ini_guarda, ini_flash, ini_knock
    # Capoeira e Ninja usam mobilidade para escapar dos golpes.
    estilo_ini = ini.get("estilo", "")
    chance_esquiva = 0.25 if estilo_ini == "capoeira" else (0.18 if estilo_ini == "ninja" else 0.0)
    if chance_esquiva and random.random() < chance_esquiva:
        efeito_impacto(pos, (120, 230, 170), "ESQUIVA!", False)
        numeros.append([inimigo.centerx, inimigo.y - 15, "ESQUIVA!", 42, (130, 255, 180), 1])
        tocar("whoosh", 0.7)
        return
    if ini_quebrado > 0:
        # guarda quebrada: leva 50% a mais de dano
        d = int(dano * 1.5)
        vida_inimigo -= d
        ini_flash = 6
        ini_knock = (4 if tipo == "soco" else 7) * dir_golpe
        contar_combo()
        efeito_impacto(pos, (255, 220, 0), str(d), True)
        tocar("chute" if tipo == "chute" else "soco")
        return
    defende = ini_defesa_tempo > 0
    if not defende and ataque_visivel == 0 and random.random() < ini["chance_defesa"]:
        defende = True
    if defende:
        d = max(1, dano // 4)
        vida_inimigo -= d
        ini_defesa_tempo = 25
        # o chute quebra a guarda mais rapido que o soco
        ini_guarda -= dano * (2.2 if tipo == "chute" else 1.5)
        efeito_impacto(pos, (120, 200, 255), str(d), False)
        tocar("defesa")
        if ini_guarda <= 0:
            quebrar_guarda_inimigo()
    else:
        vida_inimigo -= dano
        ini_flash = 6
        ini_knock = (5 if tipo == "soco" else 9) * dir_golpe
        contar_combo()
        efeito_impacto(pos, (255, 255, 255), str(dano), tipo == "chute")
        tocar("chute" if tipo == "chute" else "soco")

def atualizar_efeitos():
    global jog_flash, ini_flash
    for fa in faiscas:
        fa[2] -= 1
    faiscas[:] = [fa for fa in faiscas if fa[2] > 0]
    for p in particulas:
        p[0] += p[2]
        p[1] += p[3]
        p[3] += 0.25
        p[4] -= 1
    particulas[:] = [p for p in particulas if p[4] > 0]
    for n in numeros:
        n[1] -= 1
        n[3] -= 1
    numeros[:] = [n for n in numeros if n[3] > 0]
    if jog_flash > 0:
        jog_flash -= 1
    if ini_flash > 0:
        ini_flash -= 1

def preparar_luta():
    global vida_jogador, guarda, guarda_quebrada, jog_flash, jog_knock, vel_y, no_chao
    global soco_tempo, chute_tempo, defendendo, defesa_tempo
    global vida_inimigo, ini_guarda, ini_quebrado, ini_flash, ini_knock
    global ataque_espera, ataque_visivel, ini_defesa_tempo, aviso_tempo, dica_tempo, tut_ativo
    global jog_agarrado, ini_agarrar_cd
    global resultado_registrado, derrota, fim_contador, pausado, hitstop, shake, dir_inimigo
    global combo, combo_tempo, lag_jog, lag_ini
    vida_jogador = vida_maxima()
    guarda = float(guarda_max())
    guarda_quebrada = 0
    jog_flash = 0
    jog_knock = 0.0
    posicionar_inimigo()
    vida_inimigo = ini["vida"]
    ini_guarda = float(ini["guarda"])
    ini_quebrado = 0
    ini_flash = 0
    ini_knock = 0.0
    jogador.topleft = (100, CHAO - 80)
    vel_y = 0
    no_chao = True
    soco_tempo = 0
    chute_tempo = 0
    defendendo = False
    defesa_tempo = 0
    ataque_espera = ini["espera"]
    ataque_visivel = 0
    ini_defesa_tempo = 0
    jog_agarrado = 0
    ini_agarrar_cd = 0
    dir_inimigo = -1
    combo = 0
    combo_tempo = 0
    lag_jog = float(vida_jogador)
    lag_ini = float(vida_inimigo)
    faiscas.clear()
    particulas.clear()
    numeros.clear()
    aviso_tempo = 120
    dica_tempo = 420 if modo_historia else 0
    tut_ativo = modo_historia and fase_hist == 0
    resultado_registrado = False
    derrota = False
    fim_contador = 0
    pausado = False
    hitstop = 0
    shake = 0
    aplicar_volume_musica(1.0)
    if ini["chefao"]:
        tocar("alerta")

def iniciar_infinito():
    global modo_historia, modo_luta_rapida, vitorias, luta_atual, ini
    modo_historia = False
    modo_luta_rapida = False
    vitorias = 0
    luta_atual = 1
    ini = stats_inimigo(1)
    preparar_luta()
    ir_para("jogo")

oponente_rapido = 0

def iniciar_luta_rapida(indice=None):
    global modo_historia, modo_luta_rapida, ini, luta_atual
    if indice is None:
        ir_para("rapida_escolha")
        return
    indice = max(0, min(len(PERFIS_HISTORIA) - 1, int(indice)))
    modo_historia = False
    modo_luta_rapida = True
    luta_atual = indice + 1
    perfil = dict(PERFIS_HISTORIA[indice])
    perfil["nome"] = "DESAFIANTE: " + perfil["nome"]
    ini = montar_inimigo(perfil, luta_atual, luta_atual >= 5)
    preparar_luta()
    ir_para("jogo")

def iniciar_fase_historia():
    global modo_historia, ini, luta_atual, tut_etapa, tut_prog, historia_onda, modo_luta_rapida
    modo_historia = True
    modo_luta_rapida = False
    historia_onda = 0
    tut_etapa = 0
    tut_prog = 0
    ini = stats_historia(fase_hist, capanga=True)
    luta_atual = fase_hist + 1
    preparar_luta()
    ir_para("jogo")

def avancar_inimigo_historia():
    """Depois do capanga, entra o mestre sem reiniciar a vida do jogador."""
    global historia_onda, ini, vida_inimigo, ini_guarda, ini_quebrado
    global ini_flash, ini_knock, ataque_espera, ataque_visivel, ini_defesa_tempo
    global jog_agarrado, ini_agarrar_cd, inimigo, dir_inimigo, lag_ini, aviso_tempo
    if not modo_historia or historia_onda != 0:
        return False
    historia_onda = 1
    ini = stats_historia(fase_hist, capanga=False)
    posicionar_inimigo()
    vida_inimigo = ini["vida"]
    ini_guarda = float(ini["guarda"])
    ini_quebrado = ini_flash = ini_defesa_tempo = 0
    ini_knock = 0.0
    ataque_espera = ini["espera"]
    ataque_visivel = 0
    jog_agarrado = ini_agarrar_cd = 0
    inimigo.x = LARGURA - inimigo.width - 70
    dir_inimigo = -1
    lag_ini = float(vida_inimigo)
    aviso_tempo = 100
    numeros.append([LARGURA // 2, 120, "O MESTRE CHEGOU!", 90, (255, 220, 0), 1])
    tocar("alerta")
    return True

def iniciar_dialogo(linhas, depois, jog=True):
    global dial_linhas, dial_i, dial_char, dial_depois, dial_t, dial_jog
    dial_linhas = linhas
    dial_i = 0
    dial_char = 0.0
    dial_depois = depois
    dial_t = 0
    dial_jog = jog
    ir_para("dialogo")

def finalizar_dialogo():
    global nome_digitado, nome_primeira
    d = dial_depois
    if d == "nome":
        nome_digitado = ""
        nome_primeira = True
        ir_para("nome")
    elif d == "luta":
        iniciar_fase_historia()
    else:
        ir_para("menu")

def comecar_historia(fase=None):
    global fase_hist
    fase_hist = hist["fase"] if fase is None else max(0, min(len(HISTORIA) - 1, int(fase)))
    iniciar_dialogo(HISTORIA[fase_hist]["pre"], "luta")

def concluir_fase():
    # depois de vencer uma fase da historia
    global fase_hist
    f = fase_hist
    ultima = f >= len(HISTORIA) - 1
    if ultima:
        hist["completa"] = True
        hist["fase"] = 0
        salvar_hist()
        hab["pontos"] += BONUS_HISTORIA
        salvar_hab()
        iniciar_dialogo(HISTORIA[f]["pos"], "menu")
    else:
        hist["fase"] = f + 1
        salvar_hist()
        fase_hist = f + 1
        iniciar_dialogo(HISTORIA[f]["pos"] + HISTORIA[f + 1]["pre"], "luta")

def confirmar_nome():
    global nome_jogador, nome_definido
    if not nome_digitado:
        return
    nome_jogador = nome_digitado
    nome_definido = True
    salvar_personagem()
    tocar("perfeito")
    if nome_primeira:
        iniciar_dialogo(POS_NOME, "menu", True)
    else:
        ir_para("personagem")

# ---------- BOTOES ----------
TB = 74
btn_esq = pygame.Rect(20, 304, TB, TB)
btn_dir = pygame.Rect(20 + TB + 10, 304, TB, TB)
btn_pulo = pygame.Rect(LARGURA - 20 - TB, 304, TB, TB)
btn_soco = pygame.Rect(btn_pulo.x - TB - 10, 304, TB, TB)
btn_chute = pygame.Rect(btn_soco.x - TB - 10, 304, TB, TB)
btn_defesa = pygame.Rect(btn_chute.x - TB - 10, 304, TB, TB)
btn_pause = pygame.Rect(LARGURA // 2 - 30, 10, 60, 40)

# pausa
btn_continuar = pygame.Rect(LARGURA // 2 - 110, 112, 220, 42)
btn_hab_pausa = pygame.Rect(LARGURA // 2 - 110, 160, 220, 42)
btn_pers_pausa = pygame.Rect(LARGURA // 2 - 110, 208, 220, 42)
btn_som_pausa = pygame.Rect(LARGURA // 2 - 110, 256, 220, 42)
btn_menu_pausa = pygame.Rect(LARGURA // 2 - 110, 304, 220, 42)

btn_hab_fim = pygame.Rect(LARGURA // 2 - 110, 300, 220, 42)

# menu inicial
btn_hist_menu = pygame.Rect(OX + 440, 105, 260, 34)
btn_rapida_menu = pygame.Rect(OX + 440, 145, 260, 34)
btn_inf_menu = pygame.Rect(OX + 440, 185, 260, 34)
btn_hab_menu = pygame.Rect(OX + 440, 225, 260, 34)
btn_pers_menu = pygame.Rect(OX + 440, 265, 260, 34)
btn_sair_menu = pygame.Rect(OX + 440, 305, 260, 34)
btn_som_menu = pygame.Rect(LARGURA - 70, 10, 60, 34)
btn_voltar_mapa = pygame.Rect(OX + 20, 350, 150, 38)
botoes_mapa = [pygame.Rect(OX + 18 + (i % 4) * 194, 112 + (i // 4) * 112, 178, 98) for i in range(7)]
botoes_oponente = [pygame.Rect(OX + 18 + (i % 4) * 194, 112 + (i // 4) * 104, 178, 88) for i in range(7)]
btn_lutar_rapido = pygame.Rect(OX + 560, 350, 190, 38)
btn_voltar_rapido = pygame.Rect(OX + 20, 350, 150, 38)

# personagem
linhas_pers = []
for i in range(len(OPCOES)):
    y = 78 + i * 52
    linhas_pers.append((pygame.Rect(OX + 440, y, 50, 44),
                        pygame.Rect(OX + 500, y, 110, 44),
                        pygame.Rect(OX + 620, y, 50, 44)))
btn_voltar_pers = pygame.Rect(OX + 300, 342, 220, 44)
btn_nome_pers = pygame.Rect(OX + 30, 312, 200, 34)

# habilidades
linhas_hab = []
for i in range(4):
    linhas_hab.append(pygame.Rect(OX + 630, 92 + i * 58, 140, 48))
btn_voltar_hab = pygame.Rect(OX + 150, 340, 220, 44)
btn_reset_hab = pygame.Rect(OX + 430, 340, 220, 44)

# dialogo
btn_pular = pygame.Rect(LARGURA - 110, 10, 100, 34)
btn_pular_tut = pygame.Rect(LARGURA // 2 - 50, 340, 100, 34)

# tela de nome: teclado na tela
teclas_nome = []
_x0 = OX + 93
_linhas_letras = ("ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ")
for r, letras in enumerate(_linhas_letras):
    for c, ch in enumerate(letras):
        teclas_nome.append((pygame.Rect(_x0 + c * 62, 170 + r * 50, 56, 44), ch))
teclas_nome.append((pygame.Rect(_x0 + 6 * 62, 270, 118, 44), "APAGAR"))
teclas_nome.append((pygame.Rect(_x0 + 8 * 62, 270, 118, 44), "OK"))
sugestoes_nome = []
for i, n in enumerate(("JHPA", "TIGRE", "RAIO", "FENIX")):
    sugestoes_nome.append((pygame.Rect(OX + 85 + i * 160, 118, 150, 34), n))

def barra_vida(x, y, vida, vida_max, cor, nome, g, g_max, quebrado, atras=None):
    pygame.draw.rect(tela, (60, 60, 60), (x, y, 200, 20))
    if atras is not None:
        pygame.draw.rect(tela, (255, 70, 50), (x, y, int(200 * max(0, atras) / vida_max), 20))
    largura = int(200 * max(0, vida) / vida_max)
    pygame.draw.rect(tela, cor, (x, y, largura, 20))
    pygame.draw.rect(tela, (255, 255, 255), (x, y, 200, 20), 2)
    # barra de guarda (azul)
    pygame.draw.rect(tela, (40, 40, 60), (x, y + 23, 200, 8))
    if quebrado:
        piscar = (pygame.time.get_ticks() // 120) % 2 == 0
        pygame.draw.rect(tela, (255, 70, 70) if piscar else (255, 200, 200), (x, y + 23, 200, 8))
    else:
        pygame.draw.rect(tela, (90, 170, 255), (x, y + 23, int(200 * max(0, g) / g_max), 8))
    pygame.draw.rect(tela, (200, 220, 255), (x, y + 23, 200, 8), 1)
    texto = fonte_pequena.render(nome, True, (255, 255, 255))
    tela.blit(texto, (x, y + 34))

fonte_combo = pygame.font.SysFont(None, 70)

def desenhar_faisca(x, y, vida, cor):
    esc = 1.0 if vida > 6 else vida / 6.0
    raio = (10 + 26 * min(1.0, (14 - vida) / 8.0)) * esc
    if raio < 2:
        return
    if cor == (120, 200, 255):
        ext, meio = (70, 160, 255), (200, 235, 255)
    else:
        ext, meio = (255, 130, 20), (255, 235, 80)
    pe, pm = [], []
    for i in range(16):
        a = i * math.pi / 8 + 0.2
        r1 = raio if i % 2 == 0 else raio * 0.45
        r2 = raio * 0.6 if i % 2 == 0 else raio * 0.27
        pe.append((x + math.cos(a) * r1, y + math.sin(a) * r1))
        pm.append((x + math.cos(a) * r2, y + math.sin(a) * r2))
    pygame.draw.polygon(tela, ext, pe)
    pygame.draw.polygon(tela, meio, pm)
    pygame.draw.circle(tela, (255, 255, 255), (int(x), int(y)), max(1, int(raio * 0.22)))

def desenhar_combo():
    num = fonte_combo.render(str(combo), True, (255, 215, 40))
    sombra = fonte_combo.render(str(combo), True, (90, 50, 0))
    z = 1.0 + combo_pop * 0.04
    num = pygame.transform.rotozoom(num, 0, z)
    sombra = pygame.transform.rotozoom(sombra, 0, z)
    pos = (22, 118)
    tela.blit(sombra, (pos[0] + 3, pos[1] + 3))
    tela.blit(num, pos)
    x2 = pos[0] + num.get_width() + 6
    for dx_, dy_ in ((2, 2), (0, 0)):
        t = fonte_media.render("HITS", True, (0, 0, 0) if dx_ else (255, 255, 255))
        tela.blit(t, (x2 + dx_, pos[1] + 26 + dy_))
    if combo >= 3:
        t = fonte_pequena.render("COMBO!", True, (0, 230, 255))
        tela.blit(t, (pos[0], pos[1] + num.get_height() + 2))

def retrato(cx, cy, pele, faixa):
    pygame.draw.circle(tela, (30, 30, 70), (cx, cy), 21)
    pygame.draw.circle(tela, pele, (cx, cy), 14)
    pygame.draw.rect(tela, faixa, (cx - 14, cy - 7, 28, 5))
    pygame.draw.circle(tela, (0, 0, 0), (cx + 5, cy), 2)
    pygame.draw.circle(tela, (255, 255, 255), (cx, cy), 21, 3)

def desenhar_tutorial():
    txt, meta = TUT_PASSOS[tut_etapa]
    x = LARGURA // 2 - 235
    tela.blit(painel_tut, (x, 88))
    pygame.draw.rect(tela, (255, 220, 0), (x, 88, 470, 62), 2, border_radius=6)
    t = fonte_botao.render("TREINO " + str(tut_etapa + 1) + "/" + str(len(TUT_PASSOS)), True, (255, 220, 0))
    tela.blit(t, (x + 10, 93))
    t = fonte_pequena.render(txt, True, (255, 255, 255))
    tela.blit(t, t.get_rect(midtop=(LARGURA // 2, 108)))
    frac = min(1.0, tut_prog / float(meta))
    pygame.draw.rect(tela, (60, 60, 90), (x + 10, 138, 450, 6))
    pygame.draw.rect(tela, (120, 255, 140), (x + 10, 138, int(450 * frac), 6))
    desenhar_botao(btn_pular_tut, "PULAR", fonte_botao)

def desenhar_dialogo():
    t = pygame.time.get_ticks()
    desenhar_fundo_animado(False)
    tela.blit(escuro_leve, (0, 0))
    quem, texto = dial_linhas[dial_i]
    texto = texto.replace("{nome}", nome_jogador)
    quem = quem.replace("{nome}", nome_jogador)
    mestre_fala = (quem == "MESTRE")
    digitando = dial_char < len(texto)

    ent = min(1.0, dial_t / 70.0)
    suave = 1 - (1 - ent) ** 3
    mx0, mx1 = LARGURA + 90, OX + 640
    jx0, jx1 = -90, OX + 160
    mx = int(mx0 + (mx1 - mx0) * suave)
    jx = int(jx0 + (jx1 - jx0) * suave)
    andando = ent < 1.0

    salto_m = salto_j = 0
    if digitando and ent >= 1.0:
        s = -int(abs(math.sin(t * 0.012)) * 5)
        if mestre_fala:
            salto_m = s
        else:
            salto_j = s

    rm = pygame.Rect(0, 0, 80, 128)
    rm.midbottom = (mx, 240 + salto_m)
    desenhar_lutador(rm, MESTRE["camisa"], MESTRE["calca"], MESTRE["faixa"], MESTRE["pele"],
                     "mestre", -1, "normal", andando, 1.6, 65)
    if dial_jog:
        rj = pygame.Rect(0, 0, 80, 128)
        rj.midbottom = (jx, 240 + salto_j)
        desenhar_meu_lutador(rj, 1, "normal", andando, 1.6)

    box = pygame.Rect(OX + 30, 252, 740, 136)
    cor_borda = (255, 220, 0) if mestre_fala else (120, 200, 255)
    pygame.draw.rect(tela, (25, 25, 55), box, border_radius=14)
    pygame.draw.rect(tela, cor_borda, box, 3, border_radius=14)
    tag = pygame.Rect(box.x + 16, box.y - 16, max(110, fonte_pequena.size(quem)[0] + 24), 30)
    pygame.draw.rect(tela, cor_borda, tag, border_radius=8)
    tn = fonte_pequena.render(quem, True, (20, 20, 40))
    tela.blit(tn, tn.get_rect(center=tag.center))

    linhas = quebrar_texto(texto, fonte_pequena, box.width - 40)
    restante = int(dial_char)
    lh = fonte_pequena.get_linesize() + 2
    for i, ln in enumerate(linhas):
        parte = ln[:max(0, restante)]
        restante -= len(ln) + 1
        if parte:
            tela.blit(fonte_pequena.render(parte, True, (255, 255, 255)), (box.x + 20, box.y + 24 + i * lh))

    if not digitando:
        by = box.bottom - 22 + int(math.sin(t * 0.01) * 3)
        pygame.draw.polygon(tela, cor_borda, [(box.right - 36, by - 6), (box.right - 20, by - 6),
                                              (box.right - 28, by + 4)])
    desenhar_botao(btn_pular, "PULAR", fonte_botao)

def desenhar_tela_nome():
    t = pygame.time.get_ticks()
    desenhar_fundo_animado(False)
    tela.blit(escuro, (0, 0))
    texto_centro("QUAL E O SEU NOME?", fonte_media, (255, 220, 0), 30)
    caixa = pygame.Rect(OX + 250, 56, 300, 46)
    pygame.draw.rect(tela, (30, 30, 60), caixa, border_radius=10)
    pygame.draw.rect(tela, (255, 220, 0), caixa, 3, border_radius=10)
    cursor = "_" if (t // 400) % 2 == 0 and len(nome_digitado) < 10 else ""
    tn = fonte_media.render(nome_digitado + cursor, True, (255, 255, 255))
    tela.blit(tn, tn.get_rect(center=caixa.center))
    for r, n in sugestoes_nome:
        desenhar_botao(r, n, fonte_botao, destaque=(nome_digitado == n))
    for r, lab in teclas_nome:
        desenhar_botao(r, lab, fonte_botao if len(lab) > 1 else fonte_pequena, destaque=(lab == "OK"))
    texto_centro("Escolha um nome sugerido ou digite o seu", fonte_botao, (220, 220, 240), 340)

# ---------- COMECO ----------
if not nome_definido:
    iniciar_dialogo(INTRO, "nome", False)

rodando = True
while rodando:
    tela_real = pygame.display.get_surface()
    LR, AR = tela_real.get_size()

    # Celular em pe: pede pra virar na horizontal
    if AR > LR:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                rodando = False
        toques.clear()
        tela_real.fill((0, 0, 0))
        f = pygame.font.SysFont(None, max(24, LR // 10))
        for i, linha in enumerate(("Vire o celular", "na horizontal")):
            t = f.render(linha, True, (255, 255, 255))
            tela_real.blit(t, t.get_rect(center=(LR // 2, AR // 2 + int((i - 0.5) * f.get_height()))))
        pygame.display.flip()
        relogio.tick(30)
        continue

    # musica de acordo com a tela
    if modo == "jogo" or (modo in ("habilidades", "personagem") and volta_modo == "jogo"):
        tocar_musica("chefao" if ini["chefao"] else "luta")
    else:
        tocar_musica("menu")

    if tut_dummy() and vida_inimigo <= 0:
        vida_inimigo = ini["vida"] // 2
    if modo == "jogo" and modo_historia and vida_inimigo <= 0 and historia_onda == 0 and vida_jogador > 0 and not tut_dummy():
        avancar_inimigo_historia()
    fim = vida_jogador <= 0 or vida_inimigo <= 0
    novos_toques = []

    for evento in pygame.event.get():
        if evento.type == pygame.QUIT:
            rodando = False

        elif evento.type == pygame.TEXTINPUT:
            if modo == "nome":
                for ch in evento.text:
                    if ch.isascii() and ch.isalnum() and len(nome_digitado) < 10:
                        nome_digitado += ch.upper()

        elif evento.type == pygame.KEYDOWN:
            if modo == "nome":
                if evento.key == pygame.K_BACKSPACE:
                    nome_digitado = nome_digitado[:-1]
                elif evento.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    confirmar_nome()
                elif evento.key == pygame.K_ESCAPE and not nome_primeira:
                    ir_para("personagem")
            elif modo == "dialogo" and evento.key in (pygame.K_SPACE, pygame.K_RETURN):
                novos_toques.append((LARGURA // 2, 200))
            elif evento.key in (pygame.K_p, pygame.K_ESCAPE):
                if modo == "jogo" and not fim:
                    pausado = not pausado
                elif modo in ("personagem", "habilidades"):
                    modo = volta_modo

        # --- dedos ---
        elif evento.type == pygame.FINGERDOWN:
            usa_dedos = True
            p = (int(evento.x * LARGURA), int(evento.y * ALTURA))
            toques[evento.finger_id] = p
            novos_toques.append(p)
        elif evento.type == pygame.FINGERMOTION:
            toques[evento.finger_id] = (int(evento.x * LARGURA), int(evento.y * ALTURA))
        elif evento.type == pygame.FINGERUP:
            toques.pop(evento.finger_id, None)

        # --- mouse ---
        elif evento.type == pygame.MOUSEBUTTONDOWN:
            if not (usa_dedos and getattr(evento, "touch", False)):
                p = converter(evento.pos)
                toques["mouse"] = p
                novos_toques.append(p)
        elif evento.type == pygame.MOUSEMOTION:
            if "mouse" in toques and not (usa_dedos and getattr(evento, "touch", False)):
                toques["mouse"] = converter(evento.pos)
        elif evento.type == pygame.MOUSEBUTTONUP:
            if not (usa_dedos and getattr(evento, "touch", False)):
                toques.pop("mouse", None)

    # =====================================================
    #                    MENU INICIAL
    # =====================================================
    if modo == "menu":
        for toque in novos_toques:
            if btn_hist_menu.collidepoint(toque):
                tocar("clique")
                fase_hist = hist["fase"]
                ir_para("mapa")
                break
            elif btn_rapida_menu.collidepoint(toque):
                tocar("clique")
                iniciar_luta_rapida()
                break
            elif btn_inf_menu.collidepoint(toque):
                tocar("clique")
                iniciar_infinito()
                break
            elif btn_hab_menu.collidepoint(toque):
                tocar("clique")
                volta_modo = "menu"
                ir_para("habilidades")
                break
            elif btn_pers_menu.collidepoint(toque):
                tocar("clique")
                volta_modo = "menu"
                ir_para("personagem")
                break
            elif btn_som_menu.collidepoint(toque):
                alternar_som()
            elif btn_sair_menu.collidepoint(toque):
                rodando = False

        desenhar_fundo_animado(False)

        r = pygame.Rect(0, 0, 100, 160)
        r.midbottom = (OX + 190, CHAO)
        desenhar_meu_lutador(r, 1, pose_de_exibicao(), False, 2.0)

        texto_centro("LUTA DO " + nome_jogador, fonte, (255, 255, 255), 55)
        recorde = melhores[0][0] if melhores else 0
        texto_centro("RECORDE: " + str(recorde) + " vitorias seguidas", fonte_pequena,
                     (255, 230, 150), 98)
        if hist["completa"]:
            rot_hist = "HISTORIA (REJOGAR)"
        elif hist["fase"] > 0:
            rot_hist = "HISTORIA - FASE " + str(hist["fase"] + 1)
        else:
            rot_hist = "MODO HISTORIA"
        desenhar_botao(btn_hist_menu, rot_hist, fonte_pequena, destaque=not hist["completa"])
        desenhar_botao(btn_rapida_menu, "LUTA RAPIDA", fonte_pequena)
        desenhar_botao(btn_inf_menu, "MODO INFINITO", fonte_pequena)
        desenhar_botao(btn_hab_menu, "HABILIDADES (" + str(hab["pontos"]) + ")", fonte_pequena,
                       destaque=hab["pontos"] > 0)
        desenhar_botao(btn_pers_menu, "MEU PERSONAGEM", fonte_pequena)
        desenhar_botao(btn_sair_menu, "SAIR", fonte_pequena)
        desenhar_botao(btn_som_menu, "SOM" if som_ligado else "MUDO", fonte_botao)

    # =====================================================
    #                  MAPA DO MODO HISTORIA
    # =====================================================
    elif modo == "mapa":
        desenhar_fundo_animado(False)
        tela.blit(escuro_leve, (0, 0))
        texto_centro("MAPA DAS ESCOLAS", fonte, (255, 255, 255), 39)
        texto_centro("Cada escola tem seu proprio dojo. Toque em uma escola liberada.",
                     fonte_botao, (255, 230, 150), 75)
        nomes_escolas = ["CAPOEIRA", "KARATE", "BOXE", "MUAY THAI", "JUDO", "NINJA", "CRIADOR"]
        locais = ["Praca do Amanhecer", "Dojo da Montanha", "Academia do Porto",
                  "Templo das Cordas", "Centro de Judo", "Bosque Sombrio", "Nucleo da Simulacao"]
        cores_escolas = [(35,150,95),(185,45,45),(45,95,190),(185,105,35),
                         (130,65,170),(35,35,55),(115,135,160)]
        for i, r_mapa in enumerate(botoes_mapa):
            liberada = i <= hist["fase"] or hist["completa"]
            cor = cores_escolas[i]
            fundo_card = tuple(int(c * (1 if liberada else 0.38)) for c in cor)
            pygame.draw.rect(tela, (25, 28, 42), r_mapa, border_radius=10)
            pygame.draw.rect(tela, fundo_card, r_mapa, border_radius=10)
            pygame.draw.rect(tela, (255,220,80) if i == hist["fase"] else (220,220,230),
                             r_mapa, 3, border_radius=10)
            cx, top = r_mapa.centerx, r_mapa.y + 8
            pygame.draw.polygon(tela, (35,25,25), [(cx-34,top+22),(cx,top),(cx+34,top+22)])
            pygame.draw.rect(tela, (225,205,165), (cx-28,top+21,56,30))
            pygame.draw.rect(tela, (75,45,35), (cx-8,top+34,16,17))
            pygame.draw.rect(tela, (120,205,230), (cx-23,top+26,10,9))
            pygame.draw.rect(tela, (120,205,230), (cx+13,top+26,10,9))
            if i == 0:
                pygame.draw.circle(tela, (255,220,70), (cx,top+18), 8, 2)
                pygame.draw.line(tela, (255,220,70), (cx-7,top+18),(cx+7,top+18),2)
            elif i == 1:
                pygame.draw.line(tela, (255,255,255), (cx-17,top+18),(cx+17,top+18),5)
                pygame.draw.circle(tela, (190,30,30), (cx,top+18), 4)
            elif i == 2:
                pygame.draw.circle(tela, (190,25,35), (cx-8,top+17), 7)
                pygame.draw.circle(tela, (190,25,35), (cx+8,top+17), 7)
            elif i == 3:
                pygame.draw.polygon(tela, (255,205,50), [(cx,top+7),(cx-10,top+23),(cx,top+20),(cx+8,top+26)])
            elif i == 4:
                pygame.draw.line(tela, (255,255,255), (cx-18,top+18),(cx+18,top+18),5)
            elif i == 5:
                pygame.draw.line(tela, (220,220,235), (cx-12,top+8),(cx+12,top+28),3)
                pygame.draw.line(tela, (220,220,235), (cx+12,top+8),(cx-12,top+28),3)
            else:
                pygame.draw.circle(tela, (90,235,255), (cx,top+18), 10, 2)
                pygame.draw.circle(tela, (90,235,255), (cx,top+18), 3)
            nome = fonte_botao.render(nomes_escolas[i], True, (255,255,255))
            tela.blit(nome, nome.get_rect(center=(cx, r_mapa.bottom-23)))
            status = "ABERTA" if liberada else "BLOQUEADA"
            st = fonte_botao.render(status, True, (255,235,130) if liberada else (190,190,195))
            tela.blit(st, st.get_rect(center=(cx, r_mapa.bottom-8)))
        desenhar_botao(btn_voltar_mapa, "VOLTAR", fonte_botao)
        for toque in novos_toques:
            if btn_voltar_mapa.collidepoint(toque):
                ir_para("menu")
                break
            for i, r_mapa in enumerate(botoes_mapa):
                if r_mapa.collidepoint(toque):
                    if i <= hist["fase"] or hist["completa"]:
                        tocar("clique")
                        comecar_historia(i)
                    else:
                        tocar("defesa")
                    break

    elif modo == "rapida_escolha":
        desenhar_fundo_animado(False)
        tela.blit(escuro_leve, (0, 0))
        texto_centro("ESCOLHA SEU OPONENTE", fonte, (255,255,255), 42)
        texto_centro("Toque em um lutador para seleciona-lo.", fonte_botao, (255,230,150), 78)
        for i, r_op in enumerate(botoes_oponente):
            perfil = PERFIS_HISTORIA[i]
            selecionado = i == oponente_rapido
            pygame.draw.rect(tela, (35,40,60), r_op, border_radius=10)
            pygame.draw.rect(tela, perfil["camisa"], r_op, border_radius=10)
            pygame.draw.rect(tela, (255,220,60) if selecionado else (220,220,230),
                             r_op, 4 if selecionado else 2, border_radius=10)
            px, py = r_op.x + 32, r_op.y + 37
            pygame.draw.circle(tela, perfil["pele"], (px, py-18), 10)
            pygame.draw.rect(tela, perfil["camisa"], (px-10,py-9,20,23), border_radius=4)
            pygame.draw.rect(tela, perfil["calca"], (px-9,py+12,8,15))
            pygame.draw.rect(tela, perfil["calca"], (px+1,py+12,8,15))
            pygame.draw.line(tela, perfil["faixa"], (px-9,py+1),(px+9,py+1),3)
            nome = fonte_botao.render(perfil["nome"], True, (255,255,255))
            tela.blit(nome, nome.get_rect(midleft=(r_op.x+58,r_op.y+26)))
            estilo = fonte_botao.render(perfil["estilo"].upper(), True, (255,235,150))
            tela.blit(estilo, estilo.get_rect(midleft=(r_op.x+58,r_op.y+51)))
            if selecionado:
                marca = fonte_botao.render("SELECIONADO", True, (255,245,120))
                tela.blit(marca, marca.get_rect(midleft=(r_op.x+58,r_op.y+72)))
        perfil = PERFIS_HISTORIA[oponente_rapido]
        resumo = fonte_botao.render("VIDA " + str(perfil["vida"]) +
                   "   VELOCIDADE " + str(perfil["vel"]) +
                   "   DEFESA " + str(perfil["defesa"]), True, (255,255,255))
        tela.blit(resumo, resumo.get_rect(center=(LARGURA//2, 310)))
        habilidade = HABILIDADES_ESCOLAS.get(perfil["estilo"], "Estilo especial")
        texto_hab = fonte_botao.render(habilidade, True, (255, 225, 145))
        tela.blit(texto_hab, texto_hab.get_rect(center=(LARGURA//2, 337)))
        desenhar_botao(btn_voltar_rapido, "VOLTAR", fonte_botao)
        desenhar_botao(btn_lutar_rapido, "COMEÇAR LUTA", fonte_botao, destaque=True)
        for toque in novos_toques:
            if btn_voltar_rapido.collidepoint(toque):
                ir_para("menu")
                break
            if btn_lutar_rapido.collidepoint(toque):
                tocar("clique")
                iniciar_luta_rapida(oponente_rapido)
                break
            for i, r_op in enumerate(botoes_oponente):
                if r_op.collidepoint(toque):
                    oponente_rapido = i
                    tocar("clique")
                    break

    # =====================================================
    #                      DIALOGO
    # =====================================================
    elif modo == "dialogo":
        dial_t += 1
        texto_atual = dial_linhas[dial_i][1].replace("{nome}", nome_jogador)
        if dial_char < len(texto_atual):
            antes = int(dial_char)
            dial_char += 0.7
            if int(dial_char) != antes and int(dial_char) % 3 == 0 and dial_t > 40:
                tocar("voz", 0.6)
        for toque in novos_toques:
            if btn_pular.collidepoint(toque):
                finalizar_dialogo()
                break
            if dial_char < len(texto_atual):
                dial_char = float(len(texto_atual))
            else:
                dial_i += 1
                tocar("clique", 0.5)
                if dial_i >= len(dial_linhas):
                    finalizar_dialogo()
                    break
                dial_char = 0.0
                break
        if modo == "dialogo":
            desenhar_dialogo()

    # =====================================================
    #                   ESCOLHER O NOME
    # =====================================================
    elif modo == "nome":
        pronto = False
        for toque in novos_toques:
            for r, lab in teclas_nome:
                if r.collidepoint(toque):
                    tocar("clique")
                    if lab == "APAGAR":
                        nome_digitado = nome_digitado[:-1]
                    elif lab == "OK":
                        if nome_digitado:
                            pronto = True
                    elif len(nome_digitado) < 10:
                        nome_digitado += lab
            for r, n in sugestoes_nome:
                if r.collidepoint(toque):
                    tocar("clique")
                    nome_digitado = n
            if pronto:
                break
        if pronto:
            confirmar_nome()
        if modo == "nome":
            desenhar_tela_nome()

    # =====================================================
    #                 TELA DO PERSONAGEM
    # =====================================================
    elif modo == "personagem":
        for toque in novos_toques:
            for i, (b_esq, caixa, b_dir) in enumerate(linhas_pers):
                n = len(OPCOES[i][1])
                if b_esq.collidepoint(toque):
                    escolha[i] = (escolha[i] - 1) % n
                    salvar_personagem()
                    tocar("clique")
                elif b_dir.collidepoint(toque):
                    escolha[i] = (escolha[i] + 1) % n
                    salvar_personagem()
                    tocar("clique")
            if btn_nome_pers.collidepoint(toque):
                tocar("clique")
                nome_digitado = nome_jogador
                nome_primeira = False
                ir_para("nome")
                break
            if btn_voltar_pers.collidepoint(toque):
                tocar("clique")
                ir_para(volta_modo)
                break

        if modo == "personagem":
            desenhar_fundo_animado(False)
            tela.blit(escuro, (0, 0))
            texto_centro("MEU PERSONAGEM", fonte_media, (255, 220, 0), 40)

            r = pygame.Rect(0, 0, 80, 128)
            r.midbottom = (OX + 130, 300)
            desenhar_meu_lutador(r, 1, pose_de_exibicao(), False, 1.6)

            for i, (b_esq, caixa, b_dir) in enumerate(linhas_pers):
                nome, lista = OPCOES[i]
                t = fonte_pequena.render(nome, True, (255, 255, 255))
                tela.blit(t, t.get_rect(midleft=(OX + 300, caixa.centery)))
                desenhar_botao(b_esq, "<")
                desenhar_botao(b_dir, ">")
                if nome == "ESTILO":
                    pygame.draw.rect(tela, (50, 50, 80), caixa, border_radius=10)
                    pygame.draw.rect(tela, (230, 230, 230), caixa, 3, border_radius=10)
                    t = fonte_botao.render(lista[escolha[i]][0], True, (255, 255, 255))
                    tela.blit(t, t.get_rect(center=caixa.center))
                else:
                    pygame.draw.rect(tela, lista[escolha[i]], caixa, border_radius=10)
                    pygame.draw.rect(tela, (230, 230, 230), caixa, 3, border_radius=10)
            desenhar_botao(btn_nome_pers, "NOME: " + nome_jogador, fonte_botao)
            desenhar_botao(btn_voltar_pers, "VOLTAR", fonte_pequena)

    # =====================================================
    #               ARVORE DE HABILIDADES
    # =====================================================
    elif modo == "habilidades":
        for toque in novos_toques:
            for i, b in enumerate(linhas_hab):
                if b.collidepoint(toque):
                    if comprar(i):
                        tocar("perfeito")
                        if i == 2:
                            vida_jogador += 10
                            guarda = min(guarda + 8, guarda_max())
            if btn_reset_hab.collidepoint(toque):
                tocar("clique")
                resetar_hab()
                vida_jogador = min(vida_jogador, vida_maxima())
                guarda = min(guarda, guarda_max())
            if btn_voltar_hab.collidepoint(toque):
                tocar("clique")
                ir_para(volta_modo)
                break

        if modo == "habilidades":
            desenhar_fundo_animado(False)
            tela.blit(escuro, (0, 0))
            texto_centro("ARVORE DE HABILIDADES", fonte_media, (255, 220, 0), 28)
            texto_centro("Pontos: " + str(hab["pontos"]) + "   (+" + str(PONTOS_POR_VITORIA) + " a cada vitoria)",
                         fonte_pequena, (120, 255, 140), 62)

            for i, b in enumerate(linhas_hab):
                n = nv(i)
                cor_i = CORES_HAB[i]
                cy = b.centery
                t = fonte_pequena.render(NOMES_HAB[i], True, cor_i)
                tela.blit(t, t.get_rect(midleft=(OX + 30, cy)))
                for k in range(MAX_NIVEL):
                    px = OX + 200 + k * 34
                    if k > 0:
                        pygame.draw.line(tela, cor_i if k <= n else (90, 90, 110),
                                         (px - 34 + 11, cy), (px - 11, cy), 4)
                    quad = pygame.Rect(0, 0, 22, 22)
                    quad.center = (px, cy)
                    pygame.draw.rect(tela, cor_i if k < n else (50, 50, 70), quad, border_radius=5)
                    pygame.draw.rect(tela, (230, 230, 230), quad, 2, border_radius=5)
                l1, l2 = efeito(i, n)
                t = fonte_botao.render(l1, True, (255, 255, 255))
                tela.blit(t, t.get_rect(midleft=(OX + 365, cy - 11)))
                t = fonte_botao.render(l2, True, (200, 200, 220))
                tela.blit(t, t.get_rect(midleft=(OX + 365, cy + 11)))
                if n >= MAX_NIVEL:
                    desenhar_botao(b, "MAXIMO", fonte_botao)
                else:
                    pode = hab["pontos"] >= CUSTOS[n]
                    desenhar_botao(b, "COMPRAR (" + str(CUSTOS[n]) + ")", fonte_botao, destaque=pode)

            desenhar_botao(btn_voltar_hab, "VOLTAR", fonte_pequena)
            desenhar_botao(btn_reset_hab, "REFAZER TUDO", fonte_pequena)

    # =====================================================
    #                        JOGO
    # =====================================================
    else:
        # Registra o resultado da luta (uma vez so)
        if fim and not resultado_registrado:
            resultado_registrado = True
            aplicar_volume_musica(0.35)
            if vida_jogador <= 0:
                derrota = True
                tocar("derrota")
                if not modo_historia:
                    ultima_sequencia = vitorias
                    idx_ultimo = registrar_sequencia(vitorias) if vitorias > 0 else -1
                    vitorias = 0
            else:
                derrota = False
                tocar("vitoria")
                if not modo_historia:
                    vitorias += 1
                hab["pontos"] += PONTOS_POR_VITORIA
                salvar_hab()

        fim_contador = fim_contador + 1 if fim else 0
        andando_jogador = False
        andando_inimigo = False

        # Toques rapidos (pause, menus, recomecar)
        for toque in novos_toques:
            if fim:
                if fim_contador > 40:
                    if (not derrota) and btn_hab_fim.collidepoint(toque):
                        volta_modo = "jogo"
                        ir_para("habilidades")
                        break
                    tocar("clique")
                    if modo_historia:
                        if derrota:
                            if modo_historia:
                                historia_onda = 0
                                ini = stats_historia(fase_hist, capanga=True)
                            preparar_luta()
                            fim = False
                        else:
                            concluir_fase()
                        break
                    if modo_luta_rapida:
                        ir_para("menu")
                        fim = False
                        break
                    luta_atual = vitorias + 1
                    ini = stats_inimigo(luta_atual)
                    preparar_luta()
                    fim = False
                    break
            elif tut_dummy() and not pausado and btn_pular_tut.collidepoint(toque):
                tocar("clique")
                iniciar_luta_do_tutorial()
            elif btn_pause.collidepoint(toque):
                tocar("clique")
                pausado = not pausado
            elif pausado and btn_continuar.collidepoint(toque):
                tocar("clique")
                pausado = False
            elif pausado and btn_hab_pausa.collidepoint(toque):
                tocar("clique")
                volta_modo = "jogo"
                ir_para("habilidades")
                break
            elif pausado and btn_pers_pausa.collidepoint(toque):
                tocar("clique")
                volta_modo = "jogo"
                ir_para("personagem")
                break
            elif pausado and btn_som_pausa.collidepoint(toque):
                alternar_som()
            elif pausado and btn_menu_pausa.collidepoint(toque):
                tocar("clique")
                if not modo_historia and vitorias > 0:
                    registrar_sequencia(vitorias)
                vitorias = 0
                pausado = False
                ir_para("menu")
                break

        if modo == "jogo" and not fim and not pausado:
            if hitstop > 0:
                hitstop -= 1          # congela um instante quando o golpe acerta
            else:
                teclas = pygame.key.get_pressed()

                esq = teclas[pygame.K_LEFT] or apertado(btn_esq)
                dir = teclas[pygame.K_RIGHT] or apertado(btn_dir)
                pular = teclas[pygame.K_UP] or apertado(btn_pulo)
                socar = teclas[pygame.K_SPACE] or apertado(btn_soco)
                chutar = teclas[pygame.K_c] or apertado(btn_chute)
                if jog_agarrado > 0:
                    jog_agarrado -= 1
                    esq = dir = pular = socar = chutar = False
                    defendendo = False
                    if jog_agarrado == 0:
                        numeros.append([jogador.centerx, jogador.y - 12, "SE SOLTOU!", 45, (255, 220, 100), 1])

                # Guarda quebrada: fica tonto e nao faz nada
                if guarda_quebrada > 0:
                    guarda_quebrada -= 1
                    if guarda_quebrada == 0:
                        guarda = guarda_max() * 0.35
                    esq = dir = pular = socar = chutar = False
                    defendendo = False
                else:
                    defendendo = (teclas[pygame.K_DOWN] or apertado(btn_defesa)) and no_chao

                if defendendo:
                    direcao = 1 if inimigo.centerx > jogador.centerx else -1
                    esq = dir = pular = socar = chutar = False
                    defesa_tempo += 1
                    if tut_dummy() and tut_etapa == 4:
                        tut_prog += 1
                else:
                    defesa_tempo = 0
                    if guarda_quebrada == 0 and guarda < guarda_max():
                        guarda = min(guarda_max(), guarda + 0.25)     # guarda se recupera

                # Andar
                vel_andar = f_vel(nv(3))
                x_antigo = jogador.x
                if esq:
                    jogador.x -= vel_andar
                    direcao = -1
                if dir:
                    jogador.x += vel_andar
                    direcao = 1
                jogador.x = max(0, min(LARGURA - jogador.width, jogador.x))
                if jogador.colliderect(inimigo):
                    jogador.x = x_antigo
                andando_jogador = (esq or dir) and no_chao
                if tut_dummy() and tut_etapa == 0 and (esq or dir):
                    tut_prog += abs(jogador.x - x_antigo)
                if andando_jogador and random.random() < 0.08:
                    poeira(jogador.centerx, CHAO - 2, 1)

                # empurrao ao levar golpe
                if abs(jog_knock) > 0.5:
                    x_k = jogador.x
                    jogador.x += int(jog_knock)
                    jogador.x = max(0, min(LARGURA - jogador.width, jogador.x))
                    if jogador.colliderect(inimigo):
                        jogador.x = x_k
                    jog_knock *= 0.7
                else:
                    jog_knock = 0.0

                # Pular
                if pular and no_chao:
                    vel_y = -15 * (1 + f_pulo(nv(3)) / 100)
                    no_chao = False
                    poeira(jogador.centerx, CHAO - 2, 4)
                    tocar("pulo", 0.6)
                    if tut_dummy() and tut_etapa == 1:
                        tut_prog += 1

                # Gravidade
                estava_no_ar = not no_chao
                jogador.y += vel_y
                vel_y += 0.8
                if jogador.bottom >= CHAO:
                    jogador.bottom = CHAO
                    vel_y = 0
                    no_chao = True
                if jogador.colliderect(inimigo) and vel_y > 0:
                    jogador.bottom = inimigo.top
                    vel_y = 0
                    no_chao = True
                if estava_no_ar and no_chao:
                    poeira(jogador.centerx, CHAO - 2, 5)
                    tocar("pouso", 0.6)

                # Soco
                if socar and soco_tempo == 0 and chute_tempo == 0:
                    soco_tempo = f_recarga_soco(nv(0))
                    soco_total = soco_tempo
                    tocar("whoosh", 0.7)
                    if direcao == 1:
                        area_soco = pygame.Rect(jogador.right, jogador.y + 20, 40, 20)
                    else:
                        area_soco = pygame.Rect(jogador.left - 40, jogador.y + 20, 40, 20)
                    if area_soco.colliderect(inimigo):
                        golpe_no_inimigo(f_soco(nv(0)), "soco", area_soco.center, direcao)
                        if tut_dummy() and tut_etapa == 2:
                            tut_prog += 1

                # Chute
                if chutar and chute_tempo == 0 and soco_tempo == 0:
                    chute_tempo = f_recarga_chute(nv(1))
                    chute_total = chute_tempo
                    tocar("whoosh", 0.9)
                    if direcao == 1:
                        area_chute = pygame.Rect(jogador.right, jogador.y + 48, 60, 24)
                    else:
                        area_chute = pygame.Rect(jogador.left - 60, jogador.y + 48, 60, 24)
                    if area_chute.colliderect(inimigo):
                        golpe_no_inimigo(f_chute(nv(1)), "chute", area_chute.center, direcao)
                        if tut_dummy() and tut_etapa == 3:
                            tut_prog += 1

                if soco_tempo > 0:
                    soco_tempo -= 1
                if chute_tempo > 0:
                    chute_tempo -= 1

                # ---------- INIMIGO ----------
                distancia = inimigo.centerx - jogador.centerx

                if abs(ini_knock) > 0.5:
                    x_ki = inimigo.x
                    inimigo.x += int(ini_knock)
                    inimigo.x = max(0, min(LARGURA - inimigo.width, inimigo.x))
                    if inimigo.colliderect(jogador):
                        inimigo.x = x_ki
                    ini_knock *= 0.7
                else:
                    ini_knock = 0.0

                if ini_quebrado > 0:
                    # tonto: nao anda, nao ataca, nao defende
                    ini_quebrado -= 1
                    if ini_quebrado == 0:
                        ini_guarda = ini["guarda"] * 0.4
                else:
                    if ini_defesa_tempo == 0 and ini_guarda < ini["guarda"]:
                        ini_guarda = min(ini["guarda"], ini_guarda + 0.12)

                    dir_inimigo = -1 if distancia > 0 else 1
                    if abs(distancia) > ini["parar"] and not tut_dummy():
                        x_ant_ini = inimigo.x
                        inimigo.x += ini["vel"] * dir_inimigo
                        if inimigo.colliderect(jogador):
                            inimigo.x = x_ant_ini
                        else:
                            andando_inimigo = True

                    # Especial do JUDO: agarrar, causar 5 de dano e prender por 1 segundo.
                    if ini.get("estilo") == "judo" and ini_agarrar_cd > 0:
                        ini_agarrar_cd -= 1
                    if (ini.get("estilo") == "judo" and ini_agarrar_cd == 0 and jog_agarrado == 0
                            and abs(distancia) <= 88 and ini_defesa_tempo == 0 and not tut_dummy()
                            and random.random() < 0.035):
                        jog_agarrado = 60
                        ini_agarrar_cd = 210
                        vida_jogador -= 5
                        jog_flash = 8
                        combo = 0
                        combo_tempo = 0
                        jogador.bottom = CHAO
                        vel_y = 0
                        no_chao = True
                        numeros.append([jogador.centerx, jogador.y - 12, "AGARRAO -5", 65, (255, 100, 80), 1])
                        efeito_impacto(jogador.center, (255, 150, 80), "5", True)
                        tocar("quebrar")
                        ataque_espera = max(ataque_espera, 35)
                    # Inimigo ataca (soco ou chute)
                    if jog_agarrado == 0 and ataque_espera > 0:
                        ataque_espera -= 1
                    elif jog_agarrado == 0 and abs(distancia) <= ini["parar"] + 10 and ini_defesa_tempo == 0 and not tut_dummy():
                        ataque_espera = ini["espera"]
                        e = ini["escala"]
                        tocar("whoosh", 0.6)
                        if random.random() < ini["chance_chute"]:
                            ataque_tipo = "chute"
                            ataque_visivel = ataque_total = 14
                            larg, alt_y, dano_golpe = int(60 * e), int(50 * e), int(ini["dano"] * 1.3)
                        else:
                            ataque_tipo = "soco"
                            ataque_visivel = ataque_total = 10
                            larg, alt_y, dano_golpe = int(45 * e), int(20 * e), ini["dano"]

                        # Golpe caracteristico de cada escola.
                        estilo_especial = ini.get("estilo", "")
                        if estilo_especial == "karate":
                            dano_golpe += 6
                            numeros.append([inimigo.centerx, inimigo.y - 18, "GOLPE FORTE!", 38, (255, 210, 100), 1])
                        elif estilo_especial == "boxe":
                            dano_golpe += 4
                            numeros.append([inimigo.centerx, inimigo.y - 18, "COMBINACAO!", 38, (255, 210, 100), 1])
                        elif estilo_especial == "muaythai" and ataque_tipo == "chute":
                            dano_golpe += 7
                            numeros.append([inimigo.centerx, inimigo.y - 18, "JOELHADA!", 38, (255, 170, 90), 1])
                        elif estilo_especial == "supremo":
                            dano_golpe += 8
                            numeros.append([inimigo.centerx, inimigo.y - 18, "RAJADA!", 38, (120, 220, 255), 1])
                        if dir_inimigo == 1:
                            area_ataque_ini = pygame.Rect(inimigo.right, inimigo.y + alt_y, larg, int(20 * e))
                        else:
                            area_ataque_ini = pygame.Rect(inimigo.left - larg, inimigo.y + alt_y, larg, int(20 * e))
                        if area_ataque_ini.colliderect(jogador):
                            bruto = dano_golpe
                            dano_golpe = max(1, int(dano_golpe * (100 - f_reducao(nv(2))) / 100))
                            if defendendo:
                                if defesa_tempo <= 8:
                                    # DEFESA PERFEITA: sem dano, sem gastar guarda
                                    dano_golpe = 0
                                    ini_guarda -= 25
                                    faisca(area_ataque_ini.center, (255, 230, 80))
                                    numeros.append([jogador.centerx, jogador.y - 10, "PERFEITO!", 50,
                                                    (255, 230, 80), 1])
                                    explosao(area_ataque_ini.center, (255, 230, 80), 10)
                                    tocar("perfeito")
                                    if ini_guarda <= 0:
                                        quebrar_guarda_inimigo()
                                else:
                                    dano_golpe = max(1, dano_golpe // 4)
                                    guarda -= bruto * (1.6 if ataque_tipo == "soco" else 2.2)
                                    efeito_impacto(area_ataque_ini.center, (120, 200, 255),
                                                   str(dano_golpe), False)
                                    tocar("defesa")
                                    if guarda <= 0:
                                        quebrar_guarda_jogador()
                            else:
                                jog_flash = 6
                                jog_knock = 7 * dir_inimigo
                                combo = 0
                                combo_tempo = 0
                                efeito_impacto(area_ataque_ini.center, (255, 90, 60),
                                               str(dano_golpe), ataque_tipo == "chute")
                                tocar("chute" if ataque_tipo == "chute" else "soco")
                            vida_jogador -= dano_golpe

                    if ataque_visivel > 0:
                        ataque_visivel -= 1

                if ini_defesa_tempo > 0:
                    ini_defesa_tempo -= 1
                if aviso_tempo > 0:
                    aviso_tempo -= 1
                if dica_tempo > 0:
                    dica_tempo -= 1
                if tut_dummy():
                    vida_inimigo = max(vida_inimigo, ini["vida"] // 2)
                    avancar_tutorial()
                if combo_tempo > 0:
                    combo_tempo -= 1
                    if combo_tempo == 0:
                        combo = 0
                if combo_pop > 0:
                    combo_pop -= 1
                lag_jog = max(vida_jogador, lag_jog - 0.7)
                lag_ini = max(vida_inimigo, lag_ini - 0.7)

        if modo == "jogo" and not pausado:
            atualizar_efeitos()

        # ---------- DESENHAR O JOGO ----------
        if modo == "jogo":
            desenhar_fundo_animado(ini["chefao"])

            if guarda_quebrada > 0 or jog_agarrado > 0:
                est_jogador, prog_j = "tonto", 0.5
            elif defendendo:
                est_jogador, prog_j = "defesa", 0.5
            elif chute_tempo > 0 and chute_tempo > chute_total - 11:
                est_jogador, prog_j = "chute", (chute_total - chute_tempo) / 11.0
            elif soco_tempo > 0 and soco_tempo > soco_total - 7:
                est_jogador, prog_j = "soco", (soco_total - soco_tempo) / 7.0
            else:
                est_jogador, prog_j = "normal", 0.5
            desenhar_meu_lutador(jogador, direcao, est_jogador, andando_jogador, 1.0, prog_j,
                                 0.6 if jog_flash > 0 else 0.0)

            if vida_inimigo > 0:
                prog_i = 0.5
                if ini_quebrado > 0:
                    est_ini = "tonto"
                elif ini_defesa_tempo > 0:
                    est_ini = "defesa"
                elif ataque_visivel > 0:
                    est_ini = ataque_tipo
                    prog_i = 1 - ataque_visivel / float(ataque_total)
                else:
                    est_ini = "normal"
                desenhar_lutador(inimigo, ini["camisa"], ini["calca"], ini["faixa"], ini["pele"], ini["visual"],
                                 dir_inimigo, est_ini, andando_inimigo, ini["escala"], 70, prog_i,
                                 0.6 if ini_flash > 0 else 0.0)

            for fa in faiscas:
                desenhar_faisca(fa[0], fa[1], fa[2], fa[3])
            for p in particulas:
                pygame.draw.circle(tela, p[5], (int(p[0]), int(p[1])), max(1, int(p[6] * p[4] / p[7])))
            for n in numeros:
                fnt = fonte_media if n[5] else fonte_pequena
                s1 = fnt.render(n[2], True, n[4])
                s0 = fnt.render(n[2], True, (0, 0, 0))
                rr = s1.get_rect(center=(int(n[0]), int(n[1])))
                rr.clamp_ip(tela.get_rect())
                tela.blit(s0, (rr.x + 2, rr.y + 2))
                tela.blit(s1, rr)

            retrato(32, 34, cor_de(3), cor_de(2))
            barra_vida(58, 20, vida_jogador, vida_maxima(), (80, 220, 80), nome_jogador,
                       guarda, guarda_max(), guarda_quebrada > 0, lag_jog)
            retrato(LARGURA - 32, 34, ini["pele"], ini["faixa"])
            barra_vida(LARGURA - 258, 20, vida_inimigo, ini["vida"], (220, 60, 60), ini["nome"],
                       ini_guarda, ini["guarda"], ini_quebrado > 0, lag_ini)
            if combo >= 2 and combo_tempo > 0:
                desenhar_combo()
            if tut_dummy() and aviso_tempo <= 0 and not fim:
                desenhar_tutorial()

            # Botao de pause
            pygame.draw.rect(tela, (230, 230, 230), btn_pause, 3, border_radius=10)
            pygame.draw.rect(tela, (230, 230, 230), (btn_pause.centerx - 10, btn_pause.y + 10, 6, 20))
            pygame.draw.rect(tela, (230, 230, 230), (btn_pause.centerx + 4, btn_pause.y + 10, 6, 20))

            if modo_historia:
                texto_centro("HISTORIA   FASE " + str(fase_hist + 1) + "/" + str(len(HISTORIA)) +
                             (" - CAPANGA" if historia_onda == 0 else " - MESTRE"),
                             fonte_pequena, (255, 255, 255), 70)
            else:
                recorde = max(vitorias, melhores[0][0] if melhores else 0)
                texto_centro("LUTA " + str(luta_atual) + "    RECORDE " + str(recorde),
                             fonte_pequena, (255, 255, 255), 70)

            if aviso_tempo > 0 and not fim:
                if ini["chefao"]:
                    texto_centro("CHEFAO!  " + ini["nome"], fonte, (255, 70, 70), 120)
                else:
                    texto_centro("vs  " + ini["nome"], fonte_media, (255, 255, 255), 115)

            if modo_historia and dica_tempo > 0 and aviso_tempo <= 0 and not fim and not tut_dummy():
                texto_sombra("Mestre: " + HISTORIA[fase_hist]["dica"], fonte_botao, (255, 230, 120), 100)

            # Botoes de controle
            nomes = {"<": btn_esq, ">": btn_dir, "DEFESA": btn_defesa, "CHUTE": btn_chute,
                     "SOCO": btn_soco, "PULO": btn_pulo}
            for nome, b in nomes.items():
                cor_borda = (255, 220, 0) if apertado(b) else (230, 230, 230)
                esp = 3
                if tut_dummy() and nome in TUT_BTNS[tut_etapa] and (pygame.time.get_ticks() // 250) % 2 == 0:
                    cor_borda = (120, 255, 140)
                    esp = 6
                pygame.draw.rect(tela, cor_borda, b, esp, border_radius=12)
                fnt = fonte_pequena if len(nome) == 1 else fonte_botao
                t = fnt.render(nome, True, (255, 255, 255))
                tela.blit(t, t.get_rect(center=b.center))

            # Fim da luta
            if fim:
                if not derrota:
                    if modo_historia:
                        texto_centro("FASE " + str(fase_hist + 1) + " COMPLETA!", fonte, (255, 220, 0), 110)
                        texto_centro(ini["nome"] + " derrotado!", fonte_media, (255, 255, 255), 155)
                        if fase_hist >= len(HISTORIA) - 1:
                            texto_centro("Voce terminou o modo historia!", fonte_pequena, (255, 200, 200), 188)
                        else:
                            texto_centro("O Mestre quer falar com voce...", fonte_pequena, (255, 200, 200), 188)
                    else:
                        if modo_luta_rapida:
                            texto_centro("LUTA RAPIDA CONCLUIDA!", fonte, (255, 220, 0), 110)
                        elif luta_atual % 5 == 0:
                            texto_centro("CHEFAO DERROTADO!", fonte, (255, 220, 0), 110)
                        else:
                            texto_centro("VENCEU!", fonte, (255, 220, 0), 110)
                        texto_centro("Vitorias seguidas: " + str(vitorias), fonte_media, (255, 255, 255), 155)
                        if (luta_atual + 1) % 5 == 0:
                            texto_centro("Cuidado... vem um CHEFAO!", fonte_pequena, (255, 120, 120), 188)
                        else:
                            texto_centro("O proximo inimigo vai ser mais forte!", fonte_pequena, (255, 200, 200), 188)
                    texto_centro("Sua vida vai ser recuperada!", fonte_pequena, (120, 255, 140), 215)
                    texto_centro("+" + str(PONTOS_POR_VITORIA) + " pontos de habilidade!  (total: "
                                 + str(hab["pontos"]) + ")", fonte_pequena, (255, 220, 0), 243)
                    if fim_contador > 40:
                        texto_centro("Toque na tela pra continuar", fonte_pequena, (255, 255, 255), 275)
                        desenhar_botao(btn_hab_fim, "HABILIDADES", fonte_pequena, destaque=hab["pontos"] > 0)
                else:
                    tela.blit(escuro, (0, 0))
                    texto_centro("PERDEU!", fonte, (255, 80, 80), 45)
                    if modo_historia:
                        texto_centro("Fase " + str(fase_hist + 1) + " - " + ini["nome"],
                                     fonte_media, (255, 255, 255), 110)
                        texto_centro("Dica do Mestre:", fonte_pequena, (255, 220, 0), 170)
                        for i, ln in enumerate(quebrar_texto(HISTORIA[fase_hist]["dica"], fonte_pequena, 600)):
                            texto_centro(ln, fonte_pequena, (255, 255, 255), 205 + i * 28)
                        if fim_contador > 40:
                            texto_centro("Toque na tela pra tentar de novo", fonte_pequena, (255, 255, 255), 335)
                    else:
                        texto_centro("Sua sequencia: " + str(ultima_sequencia) + " vitorias", fonte_pequena,
                                     (255, 255, 255), 88)
                        texto_centro("RANKING DE VITORIAS", fonte_media, (255, 220, 0), 125)
                        if not melhores:
                            texto_centro("Ainda vazio. Ganhe uma luta!", fonte_pequena, (200, 200, 200), 170)
                        for i, (v, data) in enumerate(melhores):
                            cor = (255, 220, 0) if i == idx_ultimo else (255, 255, 255)
                            linha = str(i + 1) + ".   " + str(v) + " vitorias   " + data
                            texto_centro(linha, fonte_pequena, cor, 160 + i * 28)
                        if fim_contador > 40:
                            texto_centro("Toque na tela pra jogar de novo", fonte_pequena, (255, 255, 255), 335)

            # Pausado
            if pausado and not fim:
                tela.blit(escuro, (0, 0))
                texto_centro("PAUSADO", fonte, (255, 255, 255), 58)
                desenhar_botao(btn_continuar, "CONTINUAR")
                desenhar_botao(btn_hab_pausa, "HABILIDADES (" + str(hab["pontos"]) + ")")
                desenhar_botao(btn_pers_pausa, "MEU PERSONAGEM")
                desenhar_botao(btn_som_pausa, "SOM: " + ("LIGADO" if som_ligado else "DESLIGADO"))
                desenhar_botao(btn_menu_pausa, "MENU PRINCIPAL")

    # ---------- FADE ENTRE TELAS E TREMIDA ----------
    if fade > 0:
        cortina.set_alpha(fade)
        tela.blit(cortina, (0, 0))
        fade = max(0, fade - 14)

    img = pygame.transform.scale(tela, (LR, AR))
    if shake > 0 and modo == "jogo":
        sx = int(random.uniform(-1, 1) * shake * LR / LARGURA)
        sy = int(random.uniform(-1, 1) * shake * AR / ALTURA)
        tela_real.fill((0, 0, 0))
        tela_real.blit(img, (sx, sy))
    else:
        tela_real.blit(img, (0, 0))
    shake = max(0, shake - 1)
    pygame.display.flip()
    relogio.tick(60)

# Saiu no meio de uma sequencia? Guarda no ranking
if vitorias > 0 and not modo_historia:
    registrar_sequencia(vitorias)

pygame.quit()
