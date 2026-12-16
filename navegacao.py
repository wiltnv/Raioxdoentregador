"""Navegação por telas: quais telas cada perfil tem e como ir de uma a outra (sem Streamlit)."""

TELAS = {
    "hoje": ("🏠", "Hoje"),
    "lancar": ("➕", "Lançar"),
    "orcar": ("🧮", "Orçar"),
    "paineis": ("📊", "Painéis"),
    "moto": ("🏍️", "Moto"),
}
SUBS_LANCAR = {
    "turno": ("🏁", "Turno"),
    "abastecimento": ("⛽", "Abastecer"),
    "manutencao": ("🔧", "Oficina"),
    "voz": ("🎙️", "Voz"),
}


def telas_do_papel(papel):
    """O piloto não tem painéis (não vê valores)."""
    return [t for t in TELAS if not (papel == "piloto" and t == "paineis")]


def rotulo_tela(tela, papel):
    icone, nome = TELAS[tela]
    if tela == "moto" and papel == "gestor":
        nome = "Frota"
    return f"{icone} {nome}"


def normalizar_tela(tela, papel):
    return tela if tela in telas_do_papel(papel) else "hoje"


def normalizar_sub(sub):
    return sub if sub in SUBS_LANCAR else "turno"


def rotulo_sub(sub):
    icone, nome = SUBS_LANCAR[sub]
    return f"{icone} {nome}"


def ir_para(estado, tela, sub=None):
    """Atalho entre telas. `estado` é o session_state (ou qualquer dict)."""
    estado["tela_atual"] = tela
    if sub:
        estado["lancar_sub"] = sub
