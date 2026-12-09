"""Banco simulado em memória (genérico, por tabela) para os testes de tela."""
import copy
import uuid
from datetime import datetime, timezone


class Res:
    def __init__(self, data):
        self.data = data


class Tabela:
    def __init__(self, sb, nome):
        self.sb, self.nome, self.op, self.payload, self.filtros = sb, nome, None, None, []

    def select(self, cols="*"):
        self.op = "select"
        self.colunas = None if str(cols).strip() == "*" else [c.strip() for c in str(cols).split(",")]
        return self

    def insert(self, row):
        self.op, self.payload = "insert", row
        return self

    def update(self, vals):
        self.op, self.payload = "update", vals
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, c, v):
        self.filtros.append((c, "eq", v))
        return self

    def is_(self, c, v):
        self.filtros.append((c, "is", v))
        return self

    def _casa(self, r):
        for c, t, v in self.filtros:
            if t == "eq" and r.get(c) != v:
                return False
            if t == "is" and v == "null" and r.get(c) is not None:
                return False
        return True

    def execute(self):
        sb = self.sb
        if sb.falhar:
            raise RuntimeError("falha de rede")
        linhas = sb.tabelas.setdefault(self.nome, [])
        if self.op == "insert":
            nova = {"id": str(uuid.uuid4()), "criado_em": datetime.now(timezone.utc).isoformat()}
            nova.update(copy.deepcopy(self.payload))
            linhas.append(nova)
            return Res([copy.deepcopy(nova)])
        alvo = [r for r in linhas if self._casa(r)]
        if self.op == "select" and getattr(self, "colunas", None):
            return Res([{c: r.get(c) for c in self.colunas} for r in copy.deepcopy(alvo)])   # como o banco: só as colunas pedidas
        if self.op == "update":
            for r in alvo:
                r.update(self.payload)
        elif self.op == "delete":
            for r in alvo:
                linhas.remove(r)
        return Res(copy.deepcopy(alvo))


class FakeSB:
    def __init__(self):
        self.tabelas = {}
        self.falhar = False

    def table(self, nome):
        return Tabela(self, nome)

    def rpc(self, nome, params):
        raise NotImplementedError(nome)
