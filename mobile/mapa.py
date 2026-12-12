import json
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image
from kivy.uix.scatter import Scatter
from kivy.uix.widget import Widget
from kivy.metrics import dp

class Hotspot(ButtonBehavior, Widget):
    alvo = StringProperty("")
    nivel = NumericProperty(1)

    def __init__(self, dado, **kw):
        super().__init__(**kw)
        self.alvo = dado["id"]
        self.nome = dado.get("nome", "")
        self.nivel = dado.get("nivel", 1)
        self.size_hint = (None, None)
        self.size = (dp(dado.get("r", 46)), dp(dado.get("r", 46)))
        self.pos_hint = {"x": dado["x"], "y": dado["y"]}
        self._segurar = None
        self._arrastando = False
        with self.canvas.before:
            self.c = Color(0.894, 0.341, 0.180, 0.5)
            self.anel = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._desenha, size=self._desenha)

    def _desenha(self, *a):
        self.anel.pos = self.pos
        self.anel.size = self.size

    def on_touch_down(self, t):
        if not self.collide_point(*t.pos):
            return False
        self._segurar = Clock.schedule_once(self._pegar, 0.35)
        return True

    def _pegar(self, dt):
        self._arrastando = True
        self.c.opacity = 1

    def on_touch_move(self, t):
        if not self._arrastando:
            return False
        self.pos = (t.x - self.width / 2, t.y - self.height / 2)
        return True

    def on_touch_up(self, t):
        if self._segurar:
            self._segurar.cancel()
        if self._arrastando:
            self._arrastando = False
            self.c.opacity = 0.5
            if self.parent:
                self.parent.salvar_posicoes()
            return True
        return super().on_touch_up(t)

class Mapa(Scatter):
    def __init__(self, ao_tocar, ao_navegar, **kw):
        super().__init__(**kw)
        self.do_rotation = False
        self.scale_min = 0.6
        self.scale_max = 3.5
        self.ao_tocar = ao_tocar
        self.ao_navegar = ao_navegar
        self.modo_mover = False
        self.vazio = False
        self.salvavel = True
        self.caminho = "data/mapa.json"
        self.hots = []
        self.imagem = Image(source="data/mapa.png", size_hint=(None, None))
        self.add_widget(self.imagem)
        self.bind(scale=self._lod)

    def carregar(self, caminho="data/mapa.json"):
        self.caminho = caminho
        self.vazio = False
        for h in self.hots:
            self.remove_widget(h)
        self.hots = []
        try:
            dados = json.load(open(caminho, encoding="utf-8"))
            if not isinstance(dados, list) or not dados:
                raise ValueError("vazio")
        except Exception:
            self.vazio = True
            dados = [{"id": "fila", "nome": "Campo", "nivel": 1, "x": .5, "y": .46},
                     {"id": "apr", "nome": "Rotunda", "nivel": 1, "x": .40, "y": .24},
                     {"id": "custo", "nome": "Galpao", "nivel": 1, "x": .60, "y": .22}]
        for d in dados:
            h = Hotspot(d)
            h.bind(on_release=lambda x: self.ao_tocar(x.alvo))
            self.add_widget(h)
            self.hots.append(h)
        self._lod()
        return not self.vazio

    def _lod(self, *a):
        z = self.scale
        for h in self.hots:
            visivel = (h.nivel == 1 and z >= 0.9) or (h.nivel == 2 and z >= 1.5) \
                      or (h.nivel == 3 and z >= 2.6)
            h.opacity = 1 if visivel else 0
            h.disabled = not visivel
        self.ao_navegar(z)

    def on_touch_down(self, t):
        if self.modo_mover:
            self.do_translation = False
            for h in self.hots:
                if h.on_touch_down(t):
                    self._ativo = h
                    return True
            return True
        self.do_translation = True
        return super().on_touch_down(t)

    def on_touch_move(self, t):
        if self.modo_mover and getattr(self, "_ativo", None):
            return self._ativo.on_touch_move(t)
        return super().on_touch_move(t)

    def on_touch_up(self, t):
        if self.modo_mover and getattr(self, "_ativo", None):
            r = self._ativo.on_touch_up(t)
            self._ativo = None
            return r
        return super().on_touch_up(t)

    def salvar_posicoes(self):
        if not self.salvavel:
            return
        dados = [{"id": h.alvo, "nome": h.nome, "nivel": h.nivel,
                  "x": round(h.center_x / self.width, 3),
                  "y": round(h.center_y / self.height, 3)} for h in self.hots]
        try:
            json.dump(dados, open(self.caminho, "w"), indent=1, ensure_ascii=False)
        except Exception:
            pass
