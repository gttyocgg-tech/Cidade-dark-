from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.metrics import dp

import clima
from mapa import Mapa

class Cidade(FloatLayout):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.noite = False
        self.canal = None
        self.mapa = Mapa(ao_tocar=self.abrir, ao_navegar=self._zoom)
        self.mapa.size = (768, 768)
        self.add_widget(self.mapa)
        self.add_widget(self._overlay_noite())
        self.clima = Label(text="☀", font_size="20sp",
                           pos_hint={"right": 0.96, "top": 0.97},
                           size_hint=(None, None), size=(34, 44))
        self.add_widget(self.clima)
        self.aviso = Label(text="", font_size="10sp", color=app.t.ALERTA,
                           pos_hint={"x": .04, "y": .58}, size_hint=(None, None),
                           size=(260, 40), halign="left")
        self.add_widget(self.aviso)
        self.caminhao = None

    def _overlay_noite(self):
        w = Widget()
        with w.canvas:
            self.cor_noite = Color(0.02, 0.03, 0.06, 0)
            self.rect_noite = Rectangle(pos=(0, 0), size=(2000, 2000))
        w.size_hint = (None, None)
        w.size = (2000, 2000)
        return w

    def carregar_mapa(self, caminho):
        ok = self.mapa.carregar(caminho)
        self.mapa.salvavel = getattr(self.app, "mapa_gravavel", True)
        if not ok:
            self.aviso.text = "mapa vazio: rode tools/gerar_mapa.py"
        elif not self.mapa.salvavel:
            self.aviso.text = "mapa somente leitura"
        else:
            self.aviso.text = ""

    def abrir(self, alvo):
        if alvo in ("fila", "apr", "custo"):
            return self.app.ir({"fila": "fila", "apr": "aprovacoes",
                                "custo": "custos"}[alvo])
        self.canal = alvo
        nome = next((h.nome for h in self.mapa.hots if h.alvo == alvo), alvo)
        self.ids.p_nome.text = nome
        self.ids.p_info.text = "carregando..."
        self.app.call("/channels", self._dados_canal)
        Animation(height=dp(150), d=0.25).start(self.ids.painel)

    def _dados_canal(self, req, lista):
        c = next((x for x in lista if x["id"] == self.canal), None)
        if c:
            self.ids.p_info.text = f"{c['niche']} · voz {c['voice']} · {c['minutes']}min"

    def produzir(self):
        if self.canal:
            self.app.call("/jobs", lambda *a: None, {"channel_id": self.canal}, "POST")

    def fatos(self):
        if self.canal:
            self.app.ir("afirmacoes", canal=self.canal)

    def fecha_painel(self):
        Animation(height=0, d=0.2).start(self.ids.painel)

    def alterna_mover(self):
        self.mapa.modo_mover = not self.mapa.modo_mover
        self.ids.contador.text = "MOVER: arraste os predios" if self.mapa.modo_mover else ""

    def _zoom(self, z):
        self.ids.contador.opacity = 1 if z < 1.5 else 0

    def atualizar(self, dt=None):
        self.app.call("/office", self._pinta)
        self.app.call("/custos", self._clima)
        self.app.call("/ritmo", self._noite)

    def _pinta(self, req, d):
        rodando = d.get("running", 0)
        if not self.mapa.modo_mover:
            self.ids.contador.text = f"ativos {rodando} · esperando {d.get('waiting', 0)}"
        self._caminhao(rodando)

    def _clima(self, req, d):
        nivel, _ = clima.pegar(d)
        self.clima.text = clima.ICONE[nivel]
        self.clima.color = clima.COR[nivel]

    def _noite(self, req, d):
        quer = d["estado"] in ("pausado", "pausou")
        if quer != self.noite:
            self.noite = quer
            Animation(a=0.55 if quer else 0, d=0.5).start(self.cor_noite)
            for h in self.mapa.hots:
                Animation(opacity=0.25 if quer else 1, d=0.5).start(h)

    def _caminhao(self, rodando):
        if rodando and not self.caminhao:
            self.caminhao = Widget(size_hint=(None, None), size=(14, 14))
            with self.caminhao.canvas:
                Color(0.910, 0.925, 0.941, 1)
            self.mapa.add_widget(self.caminhao)
            self._rota()
        elif not rodando and self.caminhao:
            self.mapa.remove_widget(self.caminhao)
            self.caminhao = None

    def _rota(self):
        if not self.caminhao or not self.mapa.hots:
            return
        a = self.mapa.hots[0]
        b = next((h for h in self.mapa.hots if h.alvo == "fila"), a)
        self.caminhao.pos = a.center
        Animation(pos=b.center, d=6).start(self.caminhao)
        Clock.schedule_once(lambda dt: self._rota(), 6.4)
