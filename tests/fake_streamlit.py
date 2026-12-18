"""Streamlit simulado para testar o fluxo das telas sem navegador.

Não é o Streamlit de verdade: ele guarda o estado (session_state), devolve o valor de cada campo (o que a
pessoa 'digitou' fica em session_state[key]), simula cliques e executa os callbacks antes de devolver o clique.
"""
import contextlib
import types


class Rerun(Exception):
    pass


class Stop(Exception):
    pass


class SessionState(dict):
    def __getattr__(self, nome):
        try:
            return self[nome]
        except KeyError:
            raise AttributeError(nome)

    def __setattr__(self, nome, valor):
        self[nome] = valor


class FakeSt:
    def __init__(self):
        self.session_state = SessionState()
        self.secrets = {}
        self.mensagens = []     # (tipo, texto)
        self.cliques = set()    # botões que a pessoa vai apertar antes da próxima execução
        self._apertados = set()
        self._registro = {}     # callbacks registrados na execução anterior (como o Streamlit real)
        self.entradas = {}      # valor "digitado" em campos sem chave, por rótulo
        self._rend = set()      # chaves de widgets desenhados na execução atual
        self._conhecidos = set()

    # ---- ciclo de execução ----
    def nova_execucao(self):
        """Como no Streamlit real: os callbacks dos botões apertados rodam ANTES de reexecutar a tela."""
        self.mensagens = []
        self._apertados = set(self.cliques)
        self.cliques.clear()
        for chave in self._apertados:
            if chave in self._registro:
                on_click, args, kwargs = self._registro[chave]
                if on_click:
                    on_click(*args, **(kwargs or {}))

    def rerun(self):
        raise Rerun()

    def stop(self):
        raise Stop()

    # ---- campos ----
    def fechar_execucao(self):
        """Como o Streamlit real: o estado de widgets que NÃO foram desenhados nesta execução é descartado."""
        for chave in self._conhecidos - self._rend:
            self.session_state.pop(chave, None)
        self._conhecidos = set(self._rend)
        self._rend = set()

    def _campo(self, key, padrao, rotulo=None):
        if key is None:
            return self.entradas.get(rotulo, padrao)
        self._rend.add(key)
        if key not in self.session_state:
            self.session_state[key] = padrao
        return self.session_state[key]

    def number_input(self, label, min_value=None, max_value=None, value=None, step=None, key=None, **kw):
        padrao = value if value is not None else (min_value if min_value is not None else 0)
        if isinstance(step, float) or isinstance(min_value, float):
            padrao = float(padrao)
        return self._campo(key, padrao)

    def text_input(self, label, value="", key=None, **kw):
        return self._campo(key, value, label)

    def date_input(self, label, value=None, key=None, **kw):
        return self._campo(key, value)

    def checkbox(self, label, value=False, key=None, **kw):
        return self._campo(key, value, label)

    def selectbox(self, label, options, index=0, key=None, format_func=None, **kw):
        options = list(options)
        if key is not None and key in self.session_state and self.session_state[key] not in options:
            raise AssertionError(f"selectbox '{key}': valor {self.session_state[key]!r} fora das opções {options}")
        return self._campo(key, options[index] if options else None)

    def multiselect(self, label, options, default=None, key=None, **kw):
        return self._campo(key, list(default or []))

    def radio(self, label, options, index=0, key=None, **kw):
        return self._campo(key, list(options)[index])

    def button(self, label, key=None, on_click=None, args=(), kwargs=None, **kw):
        chave = key if key is not None else label
        self._registro[chave] = (on_click, args, kwargs)
        return chave in self._apertados

    form_submit_button = button

    def download_button(self, *a, **k):
        return False

    # ---- exibição ----
    def _msg(tipo):
        def f(self, texto="", *a, **k):
            self.mensagens.append((tipo, str(texto)))
        return f

    error = _msg("error")
    warning = _msg("warning")
    success = _msg("success")
    info = _msg("info")
    caption = _msg("caption")
    markdown = _msg("markdown")
    write = _msg("write")
    subheader = _msg("subheader")
    title = _msg("title")

    def dataframe(self, *a, **k):
        pass

    def divider(self):
        pass

    def metric(self, label, value="", *a, **k):
        self.mensagens.append(("metric", f"{label}: {value}"))

    # ---- layout ----
    def columns(self, spec, **kw):
        n = spec if isinstance(spec, int) else len(spec)
        return [self for _ in range(n)]

    def tabs(self, rotulos):
        return [self._ctx() for _ in rotulos]

    @contextlib.contextmanager
    def _ctx(self, *a, **k):
        yield self

    def expander(self, *a, **k):
        return self._ctx()

    def container(self, *a, **k):
        return self._ctx()

    def spinner(self, *a, **k):
        return self._ctx()

    def form(self, *a, **k):
        return self._ctx()

    def popover(self, *a, **k):
        return self._ctx()

    def status(self, *a, **k):
        return self._ctx()

    def empty(self):
        return self

    def set_page_config(self, *a, **k):
        pass

    def code(self, *a, **k):
        pass

    def link_button(self, *a, **k):
        return False

    def audio_input(self, *a, **k):
        return None

    def text_area(self, label, value="", key=None, **kw):
        return self._campo(key, value)

    def slider(self, label, min_value=0, max_value=100, value=None, key=None, **kw):
        return self._campo(key, value if value is not None else min_value)

    def toggle(self, label, value=False, key=None, **kw):
        return self._campo(key, value)

    def image(self, *a, **k):
        pass

    def progress(self, *a, **k):
        pass

    def json(self, *a, **k):
        pass

    def table(self, *a, **k):
        pass

    def line_chart(self, *a, **k):
        pass

    def bar_chart(self, *a, **k):
        pass

    def toast(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def instalar():
    """Coloca um FakeSt no lugar do módulo `streamlit`. Retorna (fake, remover)."""
    import sys
    fake = FakeSt()
    modulo = types.ModuleType("streamlit")
    for nome in dir(fake):
        if not nome.startswith("_") or nome == "_ctx":
            setattr(modulo, nome, getattr(fake, nome))
    modulo.session_state = fake.session_state
    modulo.secrets = fake.secrets
    modulo.sidebar = fake
    modulo.__getattr__ = lambda nome: (lambda *a, **k: None)      # recursos que o teste não precisa simular
    antigos = {n: sys.modules.get(n) for n in ("streamlit", "pandas", "supabase", "streamlit_js_eval", "streamlit_searchbox")}
    sys.modules["streamlit"] = modulo

    def remover():
        for n, m in antigos.items():
            if m is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = m
        for nome in [n for n in sys.modules if n.startswith(("ui_", "aba_", "servicos_externos", "auth_manager"))]:
            sys.modules.pop(nome, None)
    return fake, remover
