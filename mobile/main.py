import json
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.network.urlrequest import UrlRequest
from kivy.storage.jsonstore import JsonStore
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import ScreenManager, Screen

import clima
import tema as t
from boot import garantir_dados, gravavel
from cidade import Cidade

class Cartao(BoxLayout):
    pass

class Acao(Button):
    primario = False

class Aba(Button):
    pass

class Base(Screen):
    store = JsonStore("cfg.json")

    @property
    def api(self):
        return self.store.get("cfg")["api"] if self.store.exists("cfg") else ""

    @property
    def key(self):
        return self.store.get("cfg")["key"] if self.store.exists("cfg") else ""

    def call(self, path, ok=None, body=None, method="GET"):
        UrlRequest(f"{self.api}{path}",
                   req_body=json.dumps(body) if body else None,
                   req_headers={"X-Api-Key": self.key, "Content-Type": "application/json"},
                   method=method, timeout=25,
                   on_success=ok or (lambda *a: None),
                   on_error=lambda *a: None, on_failure=lambda *a: None)

class CidadeScreen(Base):
    def on_kv_post(self, *a):
        self.cidade = Cidade(self.app)
        self.add_widget(self.cidade)
        self.cidade.carregar_mapa(self.app.mapa_path)

    def on_pre_enter(self, *a):
        Clock.schedule_interval(self.cidade.atualizar, 6)
        self.cidade.atualizar()

    def on_leave(self, *a):
        Clock.unschedule(self.cidade.atualizar)

class Fila(Base):
    def on_pre_enter(self, *a):
        self.puxar()

    def puxar(self):
        self.call("/logs", self._ok)
        self.call("/ritmo", self._ritmo)

    def _ritmo(self, req, r):
        self.ids.topo.text = (f"pausa: {r['restante_min']} min" if r["restante_min"] > 0
                              else f"{r['desde_pausa']}/{r['cada']} ate a pausa")

    def _ok(self, req, res):
        self.ids.txt.text = "\n".join(f"[{l['job_id'][:5]}] {l['msg']}" for l in res[:80])

class Aprovacoes(Base):
    def on_pre_enter(self, *a):
        self.carregar()

    def carregar(self):
        self.call("/approvals", self._pinta)

    def _pinta(self, req, res):
        box = self.ids.lista
        box.clear_widgets()
        if not res:
            box.add_widget(Label(text="nada pendente.", size_hint_y=None, height=36))
        for a in res:
            w = BoxLayout(orientation="vertical", size_hint_y=None, height=104, padding=8)
            w.add_widget(Label(text=a["kind"].upper(), bold=True))
            linha = BoxLayout(size_hint_y=None, height=40, spacing=8)
            for txt, ok in (("APROVAR", True), ("REPROVAR", False)):
                b = Button(text=txt)
                b.bind(on_release=lambda *_, i=a["id"], o=ok: self.call(
                    f"/approvals/{i}/decision?approve={str(o).lower()}",
                    lambda *x: self.carregar(), method="POST"))
                linha.add_widget(b)
            w.add_widget(linha)
            box.add_widget(w)

class Custos(Base):
    def on_pre_enter(self, *a):
        self.pausado = False
        self.puxar()
        Clock.schedule_interval(self.puxar, 8)

    def on_leave(self, *a):
        Clock.unschedule(self.puxar)

    def puxar(self, dt=None):
        self.call("/custos", self._pinta)

    def _pinta(self, req, d):
        q = d["quota"]
        nivel, motivos = clima.pegar(d)
        self.ids.titulo.text = f"HOJE US$ {d['total_usd']:.2f} de {d['teto_usd']:.2f}"
        self.ids.clima_det.text = ("clima: " + "; ".join(motivos)) if motivos \
                                  else "clima: sol, tudo livre"
        self.ids.clima_det.color = clima.COR[nivel]
        box = self.ids.lista
        box.clear_widgets()
        box.add_widget(Label(
            text=f"cota {q['usado']}/{q['limite']} · cabem completo {q['cabem']['completo']}"
                 f" · minimo {q['cabem']['minimo']}",
            size_hint_y=None, height=30, font_size="10sp",
            halign="left", text_size=(self.width, None)))
        for a in d["por_andar"]:
            box.add_widget(Label(
                text=f"{a['agent']} · {a['chamadas']} chamadas · US$ {a['usd']:.3f}",
                size_hint_y=None, height=26, font_size="10sp",
                halign="left", text_size=(self.width, None)))

    def alternar(self):
        self.pausado = not self.pausado
        self.ids.bt.text = "RETOMAR" if self.pausado else "PAUSAR"
        self.call(f"/budget/pause?on={str(self.pausado).lower()}", lambda *a: None, "POST")

class Config(Base):
    def on_pre_enter(self, *a):
        self.ids.api.text = self.api
        self.ids.key.text = self.key

    def salvar(self):
        self.store.put("cfg", api=self.ids.api.text.rstrip("/"), key=self.ids.key.text)
        self.ids.msg.text = "salvo."

class Root(ScreenManager):
    pass

class Fabrica(App):
    def build(self):
        self.t = t
        Window.clearcolor = t.BG
        Builder.load_file("layout.kv")
        sm = Root()
        for nome, cls in (("cidade", CidadeScreen), ("fila", Fila),
                          ("aprovacoes", Aprovacoes), ("custos", Custos),
                          ("config", Config)):
            sm.add_widget(cls(name=nome))
        sm.current = "config"
        return sm

    def on_start(self):
        try:
            self.mapa_path = garantir_dados(self.user_data_dir)
        except Exception:
            self.mapa_path = "data/mapa.json"
        self.mapa_gravavel = gravavel(self.mapa_path)

    def ir(self, tela, canal=None):
        self.root.current = tela
        if canal and tela == "aprovacoes":
            pass

Fabrica().run()
