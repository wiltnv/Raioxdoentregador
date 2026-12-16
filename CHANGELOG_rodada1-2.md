# Rodada 1-2 (v3.0-beta2) — o que mudou

## Segurança e proteção de dados
- Removido o "Acesso Rápido": não é mais possível abrir a conta de outra pessoa digitando a chave dela.
- Se a leitura da nuvem falhar, o app para com aviso e NÃO grava nada (antes podia sobrescrever
  o histórico com dados padrão). `load_state` agora devolve `(None, False)` na falha.
- `save_state` só grava com a nuvem confirmada e mostra o aviso na tela mesmo após o `st.rerun()`.
- Sem `state_key` na conta, o app não cai mais na conta compartilhada "beta_teste".

## Gravação segura entre sessões
- Novo `sincronizacao.py` (sem Streamlit): gravação com `version` (função SQL `salvar_state`) e
  mesclagem de 3 vias quando outra sessão gravou antes. Registros dos dois lados são preservados.
- Tabela de preços do gestor agora fica em `empresas.config_precos` (lida a cada execução).
  Autônomo continua usando `config_empresa` no próprio JSON.
- Moto ativa de gestor e piloto vale só para a sessão (não é mais gravada no JSON compartilhado).

## Correções
- Excluir turno: `int(sel_ex.split(" | ")[0])` (antes travava).
- Piloto sem moto atribuída vê aviso (antes via a primeira moto da empresa).
- ID de moto nova com uuid (antes podia colidir no mesmo dia).

## Novidades
- Backup em JSON na lateral (autônomo e gestor). Versão e ambiente no rodapé.
- 26 testes em `tests/` (cálculos, migração e sincronização):
  `python -m unittest discover -s tests -v`

## Ajuste 1 (após teste do piloto)
- Piloto não vê mais ganhos brutos (métrica e coluna do histórico), código de convite nem valores da oficina.
- Abastecimento e oficina do piloto não alteram preço da gasolina nem custo-base da peça.
- Turnos novos guardam piloto_email (registros antigos continuam filtrados pelo nome).

## Ainda NÃO incluído (próximas rodadas)
- Convites com validade/revogação e bloqueio de tentativas de PIN (as colunas e tabelas já existem no banco).
- Piloto ainda vê o valor_total da oficina na aba Garagem e o abastecimento do piloto ainda
  atualiza o preço da gasolina da moto.

## Rodada 4: Iniciar / Encerrar turno
- Rode ANTES do deploy: `sql/rodada4_turnos.sql` (2 colunas em `turnos_abertos`).
- Cartão "🏁 Turno" na aba Meu Turno: ▶️ Iniciar (grava hora e hodômetro no banco, sobrevive a fechar o app)
  e ⏹️ Encerrar (Km final, ganhos, extras) que gera o turno normal com início, fim e duração.
- Km entre o fim de um turno e o início do próximo = "fora de turno" (uso particular), calculado sozinho.
- Autônomo e gestor veem Líquido por hora, duração no histórico e km fora de turno. Piloto não vê valores.
- Gestor vê "🟢 Em turno agora" (quem, qual moto, desde que horas).
- Proteções: um turno aberto por pessoa, encerrar só vale uma vez (duplo clique/duas telas),
  falha ao salvar reabre o turno e recarrega da nuvem, alerta após 12 h aberto, cancelar turno.
- Novos: `turnos.py` (regras e banco, testável), `ui_turno.py` (tela), `tests/test_turnos.py`.
- Formulário manual de turno continua disponível (recolhido).

## Rodada 3: convites e login
- Convites com validade (1/7/30 dias), número de usos (1/5/10) e revogação, gerenciados pelo gestor
  em "👥 Convites para pilotos". Código aleatório de 8 caracteres (ex.: K7QM-4XPD), sem 0/O/1/I.
- O código antigo de `empresas.codigo_convite` NÃO entra mais. O gestor precisa gerar convites novos.
- Uso do convite é atômico (duas pessoas não usam o mesmo convite de uso único) e é devolvido se o cadastro falhar.
- PIN com PBKDF2 e sal aleatório por usuário. PINs antigos continuam valendo e são atualizados no primeiro login.
- Opcional: segredo `PIN_PEPPER` nos Secrets (defina uma vez e nunca troque).
- Bloqueio progressivo por conta: 5 erros seguidos = 15 min; a partir do 10º = 1 h; a partir do 15º = 24 h.
- Mensagem de login única ("E-mail ou PIN incorretos"), sem revelar se o e-mail existe.
- Cadastro exige PIN numérico de 4 a 6 dígitos com confirmação e valida o e-mail.
- Login não carrega mais o hash do PIN para a sessão.
- Novos: `seguranca.py`, `convites.py`, `ui_convites.py`, `tests/test_seguranca.py`, `tests/test_convites.py`.

## Rodada 5: origens do ganho, observação e indicadores
- Fechamento (manual e Encerrar turno) com Apps + várias origens, cada uma com seu valor, somadas em um turno só.
- Locais/clientes por conta (`db["locais"]`), editáveis em "📍 Meus locais / Clientes" (autônomo e gestor):
  adicionar na hora, renomear, arquivar. Nome parecido com um existente gera aviso; igual reaproveita.
- Piloto só escolhe da lista do gestor (mais "Particular" e "Outro"). Não digita nome livre: relatório por cliente fica limpo.
- Cada origem guarda `local_id` (para relatório por cliente) e o nome da época (renomear não altera o histórico).
- A lista fixa de estabelecimentos pessoal saiu do código (`ESTABELECIMENTOS_LISTA`). Contas começam com lista vazia.
- Campo Observação no turno e na tabela.
- Indicadores da planilha para autônomo/gestor: Ganho por km, % de despesa, Lucro médio/dia.
- Histórico com colunas Gastos e Custo/km; Líq./h só para turnos de 10 min ou mais ("-" nos demais).
- Formulários de fechamento deixaram de usar `st.form` (precisam de botões de adicionar origem).
- Novos: `origens.py`, `ui_origens.py`, `tests/test_origens.py`.

## Rodada 6: visão gerencial (aba "📈 4. Fechamento Gestão", só gestor)
- Filtros: período (este mês, 7 dias, mês passado, ciclo, todos, personalizado) e, em "🔎 Filtrar", motos, pilotos e clientes.
- Resumo: bruto, despesa, líquido, turnos, km, ganho por km, % de despesa e líquido por hora.
- Quadros por moto, por piloto, por cliente e detalhe dos turnos.
- Destaques automáticos: moto mais cara por km, melhor líquido por hora e clientes com líquido negativo.
- Por cliente: km e despesa do turno são divididos entre as origens pelo valor de cada uma (exato com uma origem; estimativa com várias).
- Exportação em CSV (separador ";" e vírgula decimal, abre direto no Excel em português).
- Pilotos antigos (só com nome) e novos (com e-mail) aparecem separados; turnos antigos entram por cliente pelo nome gravado.
- O autônomo continua vendo o Termômetro CLT nessa aba.
- Novos: `relatorio.py` (regras), `ui_relatorio.py` (tela), `tests/test_relatorio.py`.

## Rodada 7: remover piloto da empresa
- Gestor: "🧑‍🤝‍🧑 Equipe" lista os pilotos (moto atribuída, "em turno agora") com "Remover da empresa" + confirmação.
- Regra: a conta do piloto é EXCLUÍDA (sem conta ativa e sem acesso). O e-mail fica livre: para voltar, ele cria uma
  conta nova (como piloto, com convite novo). Os turnos que ele lançou ficam no histórico da empresa com o nome e o
  e-mail da época; as motos dele ficam sem responsável; turno aberto é descartado.
- Quem está com a página aberta perde o acesso na próxima ação (o app confere o vínculo a cada atualização).
- A remoção só atua em pilotos da própria empresa do gestor e nunca em gestor.
- Novos: `equipe.py`, `ui_equipe.py`, `tests/test_equipe.py`.

## Ajuste da visão gerencial (após teste no staging)
- Piloto repetido: turnos antigos (só nome) agora se unem ao piloto de mesmo nome que tem e-mail (um nome em dois e-mails não é unido).
- "Moto mais cara por km" comparava a despesa com os gastos extras do dia (ex.: R$ 15 num turno de 30 km). Agora compara só o custo da moto
  (combustível, peças e fixos), exige 50 km por moto e 5% de diferença. Tabelas com colunas Gastos e Custo/km moto.
- "Melhor líquido por hora" só aparece com 2 ou mais pilotos com dados.

## Base limpa para contas novas
- Conta nova começa com uma moto genérica do catálogo (Honda CG 160, "Minha Moto", 0 km), sem turnos, manutenções, abastecimentos ou locais.
  Antes herdava a Bros pessoal do autor (seguro, licenciamento, km das peças e histórico de oficina).
- Removido do código o histórico pessoal de manutenção (`MANUTENCOES_RETROATIVAS`); modelos do catálogo não carregam mais quilometragem de ninguém.
- `.devcontainer/devcontainer.json` aponta para `raiox_app.py` (antes `Teste1_App_Moto.py`).
- Novos: `tests/test_base_limpa.py`.

## Onda A (preparação da primeira versão da main)
- Custos congelados: cada turno guarda a gasolina/km, a reserva/km (peças e fixos) e o total da época do lançamento.
  Mudar preço da gasolina, custo de peça, seguro ou km anual NÃO altera turnos já lançados (histórico, Caixinha,
  Termômetro CLT e relatório do gestor leem o valor gravado). Turnos antigos sem o registro são fixados uma vez
  na primeira abertura; os que já tinham `custo_km` mantêm esse valor e ganham a divisão gasolina/reserva.
- `ultima_troca` unificado: catálogo, criação de moto e migração usam o mesmo campo da tela da Garagem
  (o formato antigo `ultima_km` é convertido). Moto criada com km alto não aparece mais com todas as peças vencidas.
- Manutenção (Garagem e voz) atualiza a última troca da peça sem nunca voltar atrás; o custo-base só muda se for a troca
  mais recente e não for piloto. A voz agora também atualiza a peça (antes só gravava o registro).
- Sem data fixa de ciclo: seletor de período (Este mês, Últimos 7 dias, Mês passado, Todos, Personalizado) no
  "Meu Turno" e na visão gerencial.
- Orçamento: o autônomo agora grava os últimos preços (km e taxa mínima). Na empresa só o gestor altera.
- Padrões pessoais antigos removidos do formato muito antigo ("moto" no singular).
- Novos: `manutencao.py`, `ui_periodo.py`, `tests/test_custos_congelados.py`, `tests/test_manutencao.py`.
- Script da produção separado: `producao_parte5_seus_dados.sql` (seus dados, já com o custo da época).

## Onda B
- Editar e excluir lançamentos (autônomo e gestor; piloto não): turnos no "Meu Dia", abastecimentos e manutenções na Garagem.
  O custo da época do turno NÃO muda ao editar (há uma caixa opcional para recalcular). Hodômetro da moto só sobe.
  Editar/excluir abastecimento acompanha o preço da gasolina da moto só se for o mais recente. Editar/excluir manutenção
  recalcula a última troca da peça só se o registro era a origem dela. Excluir pede confirmação; cada edição guarda
  `editado_em` e `editado_por`.
- Todo lançamento ganha um `id` estável (derivado do conteúdo nos registros antigos), sem duplicar na mesclagem entre sessões.
- Sessão persistente ("Manter conectado neste aparelho"): código aleatório no aparelho, só o hash no banco (tabela `sessoes`,
  30 dias, renovada a cada uso, apagada ao sair ou quando a conta é excluída). DESLIGADA por padrão: ligue com o Secret
  `SESSAO_PERSISTENTE = "1"` depois de rodar `sql/ondaB_sessoes.sql`. Qualquer falha cai no login normal.
- Relatório do autônomo ("📊 4. Relatório & CLT"): período, resumo, clientes, destaques, comparação de motos (se houver 2 ou mais) e CSV.
- Voz de turno usa a lista de locais: casa o nome falado com o cliente cadastrado (tolera erro de transcrição) e exige conferir a origem.
- "Meu Dia" abre em "Últimos 7 dias".
- Testes de tela com Streamlit e banco simulados (tests/fake_streamlit.py, tests/fake_sb.py): edição ponta a ponta, sessão
  persistente (login, atualizar a página, sair, conta excluída) e o app inteiro por perfil.
- Novos: `ids.py`, `edicao.py`, `sessoes.py`, `ui_edicao.py`, `ui_sessao.py`, `sql/ondaB_sessoes.sql`.

## Relatório: gastos reais, caixa real e saldo da Caixinha
- ⛽ Combustível: gasto real, litros, preço médio do litro, km/L real (entre abastecimentos, supõe tanque cheio; descarta pares impossíveis),
  comparação com o estimado nos turnos e tabela por moto.
- 🔧 Oficina: total do período, peças × mão de obra, por componente (vezes, média, último km), por oficina e por moto.
- 💰 Caixa real × lucro estimado: o que entrou menos o que foi pago de verdade (abastecimentos, oficina, extras) ao lado do lucro
  estimado pelo custo por km gravado, com a tabela item a item. O lucro estimado daqui é o mesmo "Lucro Líquido" do topo.
- 🪙 Saldo da Caixinha: reserva acumulada (peças e fixos) menos a oficina, desde o primeiro turno registrado, com a variação do período.
- Gastos anteriores ao primeiro turno registrado ficam fora do caixa real e do saldo (não há entradas para compará-los).
- Com filtro de piloto ou de cliente, o caixa real e o saldo ficam ocultos (combustível e oficina pertencem à moto).
- Com período sem turnos, os gastos reais continuam aparecendo. CSV de abastecimentos e de manutenções do período.
- Disponível para autônomo e gestor. Novos: `gastos_reais.py`, `ui_gastos_reais.py`, `tests/test_gastos_reais.py`, `tests/test_ui_relatorio.py`.

## Navegação por telas
- Seletor no topo (🏠 Hoje · ➕ Lançar · 🧮 Orçar · 📊 Painéis · 🏍️ Moto/Frota). Só a tela escolhida é executada e os atalhos trocam de tela.
- 🏠 Hoje: cartão Iniciar/Encerrar turno no topo, atalhos (⛽ Abastecer, 🔧 Oficina, 🎙️ Voz, 🧮 Orçar), alerta de peças em atenção
  (85% ou mais do intervalo, com botão para a moto) e os números do período (padrão "Últimos 7 dias").
- ➕ Lançar: Turno | Abastecer | Oficina | Voz. Cada tipo reúne formulário, histórico e edição/exclusão.
- 🧮 Orçar: a ferramenta de orçamento, em tela própria.
- 📊 Painéis (autônomo e gestor): Meus números | Termômetro CLT (autônomo) ou o fechamento do gestor. O piloto não tem Painéis.
- 🏍️ Moto (gestor: Frota): saúde das peças e configurar moto; convites e equipe do gestor ficam aqui.
- Meus locais / Clientes passou para a barra lateral.
- Correção: o editor de turnos aparecia só se houvesse turnos no período do histórico; agora é independente do período.
- Sair de uma tela e voltar: o formulário de edição e a voz são preenchidos de novo, e o tipo de lançamento escolhido é lembrado.
- Limitação conhecida: campos digitados e ainda não salvos (endereços do orçamento, ganhos de um turno a encerrar) são reiniciados ao trocar de tela.
- `aba_garagem.render_aba_garagem(..., partes=[...])` escolhe o que mostrar. Novos: `navegacao.py`, `ui_nav.py`, `manutencao.pecas_em_atencao`,
  `tests/test_navegacao.py`, `tests/test_ui_navegacao.py`. O simulador de teste passou a descartar o estado de campos não desenhados, como o Streamlit real.
